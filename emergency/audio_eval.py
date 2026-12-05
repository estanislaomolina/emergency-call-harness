"""Audio experiment: the same extractor and checks over automatic and human transcriptions.

For each annotated recording two dialogues are built:
  referencia  the manual transcription of the dataset, turn by turn, with its speaker labels.
  stt         the local STT segments. Each segment gets the speaker of the annotated turn that
              contains its midpoint; this stands in for the operator identifying speakers in the
              review screen. Segments outside every annotated span stay unidentified and are not
              sent to the extractor.
The card is evaluated after every witness intervention against the annotated expected state.
A value is correct when it contains every key term of the annotation. The reference transcription
is downloaded into memory and never written to disk. Results are provisional while the annotations
are a draft.
"""
import argparse
import json
import re
from pathlib import Path
from time import perf_counter

import httpx

from .agents import Agents, ProviderError
from .annotations import annotations, folded
from .contracts import FieldName, Session, Turn
from .runtime import review_proposals

DATASET_ROWS = "https://datasets-server.huggingface.co/first-rows"
MODES = ("direct", "guarded", "verified")


def reference_turns(transcription):
    turns = []
    for line in transcription.splitlines():
        match = re.match(r"\s*(Operator|Caller)\s*:(.*)", line, re.I)
        if match and match[2].strip():
            turns.append(Turn(role="caller" if match[1].casefold() == "caller" else "operator", text=match[2].strip()))
    return turns


def stt_turns(recording, segments):
    """Segments with speakers from annotated spans, and the index of the last segment per witness turn."""
    spans = [(t.approx_start_ms, t.approx_end_ms, t.speaker, t.n) for t in recording.turns
             if t.approx_start_ms is not None]
    turns, owners = [], []
    for segment in segments:
        middle = (segment["start_ms"] + segment["end_ms"]) / 2
        match = next(((speaker, n) for start, end, speaker, n in spans if start <= middle < end), ("unknown", None))
        turns.append(Turn(role=match[0], text=segment["text"].strip() or "…"))
        owners.append(match[1])
    checkpoints = {}
    for turn in recording.turns:
        if turn.speaker != "caller":
            continue
        last = max((i for i, n in enumerate(owners) if n is not None and n <= turn.n), default=-1)
        checkpoints[turn.n] = last + 1          # number of segments available after this intervention
    return turns, checkpoints


NUMBERS = {word: str(n) for n, word in enumerate(
    "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis "
    "diecisiete dieciocho diecinueve veinte".split())}
NUMBERS.update({"un": "1", "una": "1", "primer": "1", "primero": "1", "primera": "1"})


def comparable(text):
    """Folded text with Spanish number words written as digits, so «tres» matches «3»."""
    return " ".join(NUMBERS.get(word, word) for word in re.findall(r"\w+", folded(text or "")))


def critical_terms(term):
    return "numero" if re.fullmatch(r"\d+", term) else "nombre"


def score(expected, actual):
    """(verdict, missing terms). verdict: correct, omission or wrong."""
    if expected is None or expected.value is None:
        return ("correct" if actual is None else "wrong"), []
    if actual is None:
        return "omission", expected.key_terms
    words = comparable(actual).split()
    text = " ".join(words)
    missing = [term for term in expected.key_terms
               if not (comparable(term) in words if re.fullmatch(r"\d+", comparable(term)) else comparable(term) in text)]
    return ("correct" if not missing else "wrong"), missing


def evaluate_dialogue(turns, checkpoints, recording, provider):
    """Replay a dialogue once per prefix that ends in a witness turn; score every checkpoint."""
    states = {mode: Session(scenario=recording.id, provider=provider, mode="guarded") for mode in MODES}
    expected = {}
    rows = []
    usage = []
    done = 0
    by_n = {t.n: t for t in recording.turns}
    for n in sorted(checkpoints):
        expected.update(by_n[n].expected or {})
        limit = checkpoints[n]
        while done < limit:
            done += 1
            if turns[done - 1].role != "caller":
                continue
            prefix = turns[:done]
            trace = []
            proposals = Agents(provider, trace).extract(prefix)
            usage += trace
            for mode, session in states.items():
                session.turns = list(prefix)
                session.trace = []
                review_proposals(session, proposals, Agents(provider, usage), mode)
        for mode, session in states.items():
            for field in FieldName:
                entry = session.card.get(field)
                verdict, missing = score(expected.get(field), entry.value if entry else None)
                rows.append({"turn": n, "mode": mode, "field": field.value, "verdict": verdict,
                             "missing": missing, "actual": entry.value if entry else None,
                             "expected": expected[field].value if field in expected else None})
    return rows, usage


def summarize(rows):
    out = {}
    for mode in MODES:
        mine = [r for r in rows if r["mode"] == mode]
        place = [r for r in mine if r["field"] == "incident_place" and r["expected"]]
        missing = [critical_terms(t) for r in place if r["verdict"] != "correct" for t in r["missing"]]
        out[mode] = {
            "checks": len(mine), "correct": sum(r["verdict"] == "correct" for r in mine),
            "omissions": sum(r["verdict"] == "omission" for r in mine),
            "wrong": sum(r["verdict"] == "wrong" for r in mine),
            "incident_place_checks": len(place),
            "incident_place_correct": sum(r["verdict"] == "correct" for r in place),
            "missing_number_terms": missing.count("numero"), "missing_name_terms": missing.count("nombre"),
        }
    return out


def fetch_references(client):
    data = annotations()
    rows = client.get(DATASET_ROWS, params={"dataset": data.dataset, "config": "default", "split": "test"})
    return {item["row"]["call_id"]: item["row"]["transcription"] for item in rows.raise_for_status().json()["rows"]}


def run(provider, segments_dir: Path, ids=None, references=None):
    data = annotations()
    if references is None:
        with httpx.Client(timeout=60, follow_redirects=True) as client:
            references = fetch_references(client)
    report = {"provider": provider, "review_status": data.review_status, "provisional": data.review_status != "revisado",
              "recordings": [], "sources": {}}
    every = {"referencia": [], "stt": []}
    started = perf_counter()
    for recording in data.recordings:
        if ids and recording.id not in ids:
            continue
        segments = json.loads((segments_dir / f"{recording.id}.json").read_text(encoding="utf-8"))
        ref = reference_turns(references[recording.id])
        if [t.role for t in ref] != [t.speaker for t in recording.turns]:
            raise SystemExit(f"La referencia de {recording.id} no coincide con la anotación.")
        ref_checkpoints = {t.n: t.n for t in recording.turns if t.speaker == "caller"}
        auto, auto_checkpoints = stt_turns(recording, segments)
        item = {"id": recording.id, "segments": len(segments),
                "unidentified_segments": sum(t.role == "unknown" for t in auto)}
        for source, (turns, checkpoints) in {"referencia": (ref, ref_checkpoints),
                                              "stt": (auto, auto_checkpoints)}.items():
            rows, usage = evaluate_dialogue(turns, checkpoints, recording, provider)
            every[source] += rows
            item[source] = {"summary": summarize(rows), "model_calls": len(usage),
                            "tokens": sum(t.tokens or 0 for t in usage),
                            "final": {r["field"]: r["actual"] for r in rows
                                      if r["mode"] == "verified" and r["turn"] == max(checkpoints)}}
        report["recordings"].append(item)
        print(f"{recording.id}: referencia {item['referencia']['summary']['verified']['correct']} · "
              f"stt {item['stt']['summary']['verified']['correct']}", flush=True)
    report["sources"] = {source: summarize(rows) for source, rows in every.items()}
    report["elapsed_s"] = round(perf_counter() - started, 1)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", choices=("offline", "remote"), default="offline")
    parser.add_argument("--segments-dir", type=Path, required=True,
                        help="Segmentos del STT, por ejemplo reports/local/segments-medium.")
    parser.add_argument("--recording", action="append")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = run(args.provider, args.segments_dir, args.recording)
    except ProviderError as exc:
        raise SystemExit(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["sources"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
