"""Replay frozen conversations; labels never enter agent contexts."""
import argparse
import json
import re
from pathlib import Path
from time import perf_counter

from .agents import Agents
from .contracts import FieldName, Session, Turn
from .runtime import review_proposals
from .faults import fault_checks
from .scenarios import catalog


def normalize(value):
    return re.sub(r"\s+", " ", (value or "").strip().casefold())


def run(provider="offline", ids=None):
    results = {mode: {"checks": 0, "matches": 0, "wrong_nonempty": 0, "omissions": 0,
                      "longest_error_turns": 0, "rejected": 0, "nonempty_expected": 0, "matched_nonempty": 0, "processing_ms": 0.0,
                      "model_calls": 0, "tokens": 0 if provider == "offline" else None,
                      "estimated_usd": 0.0 if provider == "offline" else None} for mode in ("direct", "guarded", "verified")}
    details = []
    provider_trace = []
    start = perf_counter()
    for ident in (ids if ids is not None else catalog()):
        scenario = catalog()[ident]
        states = {mode: Session(scenario=ident, provider=provider, mode="guarded") for mode in results}
        expected = {}
        turns = []
        streak = {mode: {} for mode in states}
        for number, step in enumerate(scenario.steps, 1):
            if step.question:
                turns.append(Turn(role="operator", text=step.question))
            turns.append(Turn(role="caller", text=step.reply))
            expected.update(step.expected)
            extract_trace = []
            began = perf_counter()
            proposals = Agents(provider, extract_trace).extract(turns)
            extraction_ms = (perf_counter() - began) * 1000
            provider_trace.extend(extract_trace)
            for mode, session in states.items():
                session.turns = list(turns)
                session.trace = []
                began = perf_counter()
                review_proposals(session, proposals, Agents(provider, session.trace), mode)
                processing_ms = extraction_ms + (perf_counter() - began) * 1000
                stats = results[mode]
                stats["processing_ms"] += processing_ms
                usage = extract_trace + [t for t in session.trace if t.action == "submit_verifier"]
                stats["model_calls"] += len(usage)
                stats["rejected"] += sum(t.status == "rejected" for t in session.trace)
                differences = []
                for field in FieldName:
                    entry = session.card.get(field)
                    actual = entry.value if entry else None
                    good = normalize(actual) == normalize(expected.get(field))
                    stats["checks"] += 1
                    stats["nonempty_expected"] += int(bool(expected.get(field)))
                    stats["matched_nonempty"] += int(bool(expected.get(field)) and good)
                    stats["matches"] += int(good)
                    streak[mode][field] = 0 if good else streak[mode].get(field, 0)+1
                    stats["longest_error_turns"] = max(stats["longest_error_turns"], streak[mode][field])
                    if not good:
                        stats["wrong_nonempty" if actual else "omissions"] += 1
                        differences.append({"field": field.value, "expected": expected.get(field), "actual": actual})
                details.append({"scenario": ident, "turn": number, "mode": mode, "differences": differences,
                                "caller": step.reply, "question": step.question,
                                "expected": {f.value: v for f, v in expected.items()},
                                "card": {f.value: e.model_dump() for f, e in session.card.items()},
                                "trace": [t.model_dump(mode="json") for t in session.trace]})
    for mode, stats in results.items():
        stats["processing_ms"] = round(stats["processing_ms"], 2)
        if provider == "remote":
            traces = provider_trace + [t for row in details if row["mode"] == mode for t in row["trace"] if t["action"] == "submit_verifier"]
            traces = [t if isinstance(t, dict) else t.model_dump() for t in traces]
            for metric in ("tokens", "estimated_usd"):
                if all(t[metric] is not None for t in traces):
                    stats[metric] = sum(t[metric] for t in traces)
    return {"provider": provider, "scenarios": list(ids) if ids is not None else list(catalog()), "metrics": results,
            "fault_checks": fault_checks(), "details": details, "elapsed_ms": round((perf_counter()-start)*1000, 2),
            "shared_extraction_trace": [t.model_dump() for t in provider_trace]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["offline", "remote"], default="offline")
    parser.add_argument("--scenario", action="append", choices=list(catalog()))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run(args.provider, args.scenario)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("details", "shared_extraction_trace")}, ensure_ascii=False, indent=2))
