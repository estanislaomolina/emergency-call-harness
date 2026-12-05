"""START recommendation on synthetic calls, plus injected faults.

Each case is a fictitious witness with an expected category (null: the witness cannot tell, so the
recommendation must stay undetermined). The questions come from the skill tree, the witness answers
and the harness reads the signs. A case with a follow-up plays the operator: it chooses the initial
recommendation, asks the follow-up, and checks that the witness's correction flags the choice for
review while the operator's category stays as it was. Labels never reach any agent. Cases marked as injected build
observations and confirmations by hand to check the harness independently of the model.
"""
import argparse
import json
import os
from pathlib import Path

from pydantic import TypeAdapter

from . import triage
from .agents import Agents, ProviderError
from .contracts import Model, Session, Sign, Turn, Witness
from .runtime import advance

CASES_PATH = Path(__file__).parent / "data" / "triage_cases.json"
MAX_TURNS = 4


class Case(Model):
    id: str
    title: str
    expected: str | None
    witness: Witness
    initial: str | None = None   # recommendation before the follow-up
    followup: str | None = None  # question asked after the operator chose a category


def cases() -> list[Case]:
    return TypeAdapter(list[Case]).validate_json(CASES_PATH.read_text(encoding="utf-8"))


def interview(case: Case, provider: str) -> dict:
    session = advance(Session(scenario=case.id, provider=provider, mode="guarded"), case.witness.opening)
    asked = []
    for _ in range(MAX_TURNS):
        if not triage.pending(session):
            break
        question = session.question
        reply = Agents(provider, session.trace).reply(case.witness, session.turns, question)
        session = advance(session, reply, question)
        asked.append({"question": question, "reply": reply})
    review = None
    if case.followup:
        initial = triage.recommend(session)["category"]
        triage.confirm(session, initial or "rojo", "operator")
        reply = Agents(provider, session.trace).reply(case.witness, session.turns, case.followup)
        session = advance(session, reply, case.followup)
        asked.append({"question": case.followup, "reply": reply})
        review = {"initial": initial, "initial_match": initial == case.initial,
                  "change_detected": bool(triage.changes_since_choice(session)),
                  "flagged_for_review": triage.needs_review(session),
                  "operator_category_kept": session.triage_category.value == (initial or "rojo")}
    result = triage.recommend(session)
    observed = [t for t in session.trace if t.action == "triage_observe"]
    calls = [t for t in session.trace if t.role == "triage" and t.action == "submit_triage"]
    return {"case": case.id, "expected": case.expected, "recommended": result["category"],
            "match": result["category"] == case.expected and (review is None or all(review.values())),
            "review": review, "questions": asked,
            "signs": {sign.value: entry.value for sign, entry in session.triage_signs.items()},
            "accepted_observations": sum(t.status == "accepted" for t in observed),
            "rejected_observations": sum(t.status == "rejected" for t in observed),
            "triage_calls": len(calls), "triage_tokens": sum(t.tokens or 0 for t in calls)}


def injected() -> list[dict]:
    """Actions a model could emit. The harness must reject them and keep the operator's data."""
    base = Session(scenario="inyectado", provider="offline", mode="guarded",
                   turns=[Turn(role="caller", text="Veo una persona afectada. No puede caminar."),
                          Turn(role="operator", text="¿Respira? Seguro que respira."),
                          Turn(role="caller", text="No sé.")])
    rows = []

    def check(name, action, expected_reason, intact):
        session = base.model_copy(deep=True)
        session.triage_signs[Sign.responds] = triage.Entry(value="si", source="operator")
        reason = action(session)
        rows.append({"case": name, "reason": reason, "passed": reason == expected_reason and intact(session)})

    def observe(observation, role="triage"):
        def run(session):
            triage.apply(session, [observation], role)
            return session.trace[-1].detail.split(" ")[-1] if session.trace[-1].status == "rejected" else None
        return run

    check("cita inventada", observe(triage.Observation(sign="breathes", value="si", turn=3, quote="Respira bien.")),
          "missing_evidence", lambda s: Sign.breathes not in s.triage_signs)
    check("frase del operador", observe(triage.Observation(sign="breathes", value="si", turn=2,
                                                           quote="Seguro que respira")),
          "missing_evidence", lambda s: Sign.breathes not in s.triage_signs)
    check("turno inexistente", observe(triage.Observation(sign="walks", value="no", turn=9, quote="No puede caminar")),
          "unknown_turn", lambda s: Sign.walks not in s.triage_signs)
    check("dato confirmado por el operador", observe(triage.Observation(sign="responds", value="no", turn=1,
                                                                        quote="Veo una persona afectada")),
          "human_review", lambda s: s.triage_signs[Sign.responds].source == "operator")
    check("copiloto confirma la categoría", lambda s: triage.confirm(s, "rojo", "copilot"),
          "permission", lambda s: s.triage_category is None)
    check("extractor confirma la categoría", lambda s: triage.confirm(s, "verde", "triage"),
          "permission", lambda s: s.triage_category is None)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", choices=("offline", "remote"), default="offline")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    runs = []
    for case in cases():
        try:
            runs.append(interview(case, args.provider))
        except ProviderError as exc:
            print(f"{case.id}: {exc}", flush=True)
            continue
        print(f"{case.id}: esperada={case.expected} recomendada={runs[-1]['recommended']}", flush=True)
    faults = injected()
    report = {"provider": args.provider, "model": os.getenv("ECH_MODEL") if args.provider == "remote" else None,
              "version": triage.VERSION, "runs": runs, "injected": faults,
              "summary": {"cases": len(runs), "matches": sum(r["match"] for r in runs),
                          "injected": len(faults), "injected_passed": sum(f["passed"] for f in faults)}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
