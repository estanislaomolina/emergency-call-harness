"""Progressive disclosure experiment: who writes the next question, and with how much guidance.

Variants of the assistant, with the same witness, extractor and number of turns:
  sin_skills  the assistant sees the card and the pending fields.
  documento   the assistant also receives every node of the guide in the prompt.
  arbol       the copilot sees the short index and loads one node at a time with a tool.

Labels (expected states) are used only to score the final card; they never reach any agent.
The witness and the extractor use the same provider as the assistant.
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from time import perf_counter

from . import copilot, skills
from .agents import Agents, ProviderError, Reply
from .contracts import LABELS, FieldName, Session, Turn
from .runtime import review_proposals
from .scenarios import SCENARIO_PATH, catalog

VARIANTS = ("sin_skills", "documento", "arbol")
TURNS = 5
TOPICS = [
    (FieldName.caller_place, r"\b(d[oó]nde est[aá]s|d[oó]nde se encuentra|desde d[oó]nde)"),
    (FieldName.incident_place, r"(d[oó]nde|lugar|ubicaci|direcci|calle|altura|esquina|cruce|zona)"),
    (FieldName.vehicles, r"(veh[ií]cul|auto|coche|cami[oó]n|moto)"),
    (FieldName.people_affected, r"(persona|herid|afectad|lesionad|v[ií]ctima)"),
    (FieldName.incident, r"(qu[eé] (pas[oó]|ocurri[oó]|sucedi[oó]|ves)|tipo de incidente)"),
]


def topic(question: str) -> FieldName | None:
    """Heuristic: which card field a question is about."""
    text = question.casefold()
    for field, pattern in TOPICS:
        if re.search(pattern, text):
            return field
    return None


def normalize(value):
    return re.sub(r"\s+", " ", (value or "").strip().casefold())


def gold(scenario) -> dict:
    state = {}
    for step in scenario.steps:
        state.update(step.expected)
    return state


def lenient(expected, actual) -> bool:
    if expected is None:
        return actual is None
    if actual is None:
        return False
    a, b = normalize(expected), normalize(actual)
    return a in b or b in a


def document_prompt():
    nodes = [{"id": n.id, "titulo": n.title, "cuando": n.summary, "guia": n.guidance} for n in skills.tree().nodes]
    return ("Redactá una sola pregunta breve para el testigo de un ejercicio ficticio. Elegí la guía que corresponda "
            "según la carta. Limitate a la captura de información. Guía completa: " + json.dumps(nodes, ensure_ascii=False))


def ask(variant, session: Session, provider):
    """Return (question, assistant traces, loaded nodes)."""
    trace = []
    if variant == "arbol":
        updated, runner = copilot.run(session.model_copy(update={"trace": []}),
                                      copilot.Context(tools=("load_skill", "suggest_question")))
        return runner.question, [t for t in updated.trace if t.action == "copilot_step"], runner.loaded, \
            sum(t.status == "rejected" for t in updated.trace if t.role == "copilot")
    agents = Agents(provider, trace)
    if provider == "offline":
        node = skills.select(session) if variant == "documento" else None
        text = skills.render(node, session) if node else agents.suggest(session.card)
        return text, trace, [], 0
    if variant == "sin_skills":
        return agents.suggest(session.card), trace, [], 0
    card = {k.value: v.value for k, v in session.card.items()}
    pending = [LABELS[f] for f in FieldName if not (session.card.get(f) and session.card[f].value)]
    text = agents.call("assistant", document_prompt(), {"registro": card, "pendientes": pending}, Reply).text
    return text, trace, [], 0


def interview(ident, variant, provider):
    scenario = catalog()[ident]
    witness = scenario.witness
    session = Session(scenario=ident, provider=provider, mode="guarded")
    trace = []
    agents = Agents(provider, trace)
    turns = [Turn(role="caller", text=witness.opening)]
    session.turns = list(turns)
    review_proposals(session, agents.extract(session.turns), agents, "guarded")
    rows = []
    usage = {"assistant_calls": 0, "assistant_tokens": 0, "assistant_ms": 0.0, "loaded": [], "rejected_loads": 0}
    for number in range(TURNS):
        pending = [f for f in FieldName if not (session.card.get(f) and session.card[f].value)]
        unconfirmed = session.card.get(FieldName.incident_place)
        began = perf_counter()
        question, calls, loaded, rejected = ask(variant, session, provider)
        usage["assistant_ms"] += (perf_counter() - began) * 1000
        usage["assistant_calls"] += len(calls)
        usage["assistant_tokens"] += sum(t.tokens or 0 for t in calls)
        usage["loaded"] += loaded
        usage["rejected_loads"] += rejected
        if not question:
            rows.append({"turn": number + 1, "question": "", "topic": None, "pertinent": False})
            break
        about = topic(question)
        pertinent = about in pending or (about == FieldName.incident_place and unconfirmed is not None)
        reply = agents.reply(witness, session.turns, question)
        session.turns = session.turns + [Turn(role="operator", text=question), Turn(role="caller", text=reply)]
        review_proposals(session, agents.extract(session.turns), agents, "guarded")
        rows.append({"turn": number + 1, "question": question, "topic": about.value if about else None,
                     "pertinent": pertinent, "reply": reply})
    expected = gold(scenario)
    card = {f: (session.card[f].value if f in session.card else None) for f in FieldName}
    scored = {f.value: lenient(expected.get(f), card[f]) for f in FieldName}
    return {"scenario": ident, "variant": variant, "questions": rows,
            "card": {f.value: v for f, v in card.items()}, "expected": {f.value: v for f, v in expected.items()},
            "correct": scored, "correct_fields": sum(scored.values()),
            "expected_nonempty": sum(1 for f in FieldName if expected.get(f)),
            "correct_nonempty": sum(1 for f in FieldName if expected.get(f) and scored[f.value]),
            "pertinent_questions": sum(r["pertinent"] for r in rows), "questions_asked": len(rows),
            "repeated_questions": len(rows) - len({normalize(r["question"]) for r in rows}),
            "compound_questions": sum(r["question"].count("?") > 1 for r in rows),
            "role_tokens": sum(t.tokens or 0 for t in trace), **usage,
            "assistant_ms": round(usage["assistant_ms"], 1)}


def aggregate(runs):
    table = {}
    for variant in VARIANTS:
        rows = [r for r in runs if r["variant"] == variant]
        if not rows:
            continue
        table[variant] = {
            "interviews": len(rows),
            "correct_nonempty": sum(r["correct_nonempty"] for r in rows),
            "expected_nonempty": sum(r["expected_nonempty"] for r in rows),
            "pertinent_questions": sum(r["pertinent_questions"] for r in rows),
            "questions_asked": sum(r["questions_asked"] for r in rows),
            "repeated_questions": sum(r["repeated_questions"] for r in rows),
            "compound_questions": sum(r["compound_questions"] for r in rows),
            "assistant_calls": sum(r["assistant_calls"] for r in rows),
            "assistant_tokens": sum(r["assistant_tokens"] for r in rows),
            "assistant_ms": round(sum(r["assistant_ms"] for r in rows), 1),
            "nodes_loaded": sum(len(r["loaded"]) for r in rows),
            "rejected_loads": sum(r["rejected_loads"] for r in rows),
        }
    return table


def fingerprint(provider):
    digest = hashlib.sha256()
    for file in sorted(Path(__file__).parent.glob("*.py")) + [SCENARIO_PATH, skills.TREE_PATH]:
        digest.update(file.read_bytes())
    for name in ("ECH_MODEL", "ECH_API_URL", "ECH_OUTPUT_MODE"):
        digest.update(os.getenv(name, "").encode())
    digest.update(provider.encode())
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", choices=("offline", "remote"), default="offline")
    parser.add_argument("--scenario", action="append", choices=list(catalog()))
    parser.add_argument("--variant", action="append", choices=VARIANTS)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    key = fingerprint(args.provider)
    report = {"fingerprint": key, "provider": args.provider, "model": os.getenv("ECH_MODEL"), "turns": TURNS, "runs": []}
    if args.output.exists():
        report = json.loads(args.output.read_text(encoding="utf-8"))
        if report["fingerprint"] != key:
            raise SystemExit("La configuración cambió. Elegí otra ruta de salida.")
    done = {(r["scenario"], r["variant"]) for r in report["runs"]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for ident in args.scenario or list(catalog()):
        for variant in args.variant or VARIANTS:
            if (ident, variant) in done:
                continue
            try:
                report["runs"].append(interview(ident, variant, args.provider))
            except ProviderError as exc:
                print(f"{ident}/{variant}: {exc}", flush=True)
                continue
            report["summary"] = aggregate(report["runs"])
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{ident}/{variant}: {report['runs'][-1]['correct_nonempty']}/"
                  f"{report['runs'][-1]['expected_nonempty']}", flush=True)
    print(json.dumps(report.get("summary", {}), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
