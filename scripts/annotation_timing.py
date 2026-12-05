"""Recompute approximate turn timings and durations in the audio annotations.

Expected states and flags are kept. Audio is downloaded into memory and decoded with ffprobe in a
temporary file. Segments come from a local STT run, for example:

    python -m scripts.audio_pilot --all-spanish --language es --model ggml-medium.bin \\
        --segments-dir reports/local/segments-medium --output reports/local/stt-medium.json
    python -m scripts.annotation_timing --segments-dir reports/local/segments-medium
"""
import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

import httpx

from emergency.annotations import ANNOTATIONS_PATH, Annotations
from scripts.audio_pilot import SOURCE, tokens


def turns_of(transcription):
    out = []
    for line in transcription.splitlines():
        match = re.match(r"\s*(Operator|Caller)\s*:(.*)", line, re.I)
        if match:
            out.append(("caller" if match[1].casefold() == "caller" else "operator", match[2]))
    return out


def spans(turns, segments):
    """Map each reference turn to the range of STT segments holding words aligned to it."""
    ref = [(word, n) for n, (_, text) in enumerate(turns, 1) for word in tokens(text)]
    hyp = [(word, i) for i, segment in enumerate(segments) for word in tokens(segment["text"])]
    rows, cols = len(ref), len(hyp)
    table = [[0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows + 1):
        table[i][0] = i
    for j in range(cols + 1):
        table[0][j] = j
    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            table[i][j] = min(table[i - 1][j] + 1, table[i][j - 1] + 1,
                              table[i - 1][j - 1] + (ref[i - 1][0] != hyp[j - 1][0]))
    hits = {}
    i, j = rows, cols
    while i and j:
        if table[i][j] == table[i - 1][j - 1] + (ref[i - 1][0] != hyp[j - 1][0]):
            if ref[i - 1][0] == hyp[j - 1][0]:
                hits.setdefault(ref[i - 1][1], set()).add(hyp[j - 1][1])
            i, j = i - 1, j - 1
        elif table[i][j] == table[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return {n: (min(segments[k]["start_ms"] for k in found), max(segments[k]["end_ms"] for k in found))
            for n, found in hits.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--segments-dir", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(ANNOTATIONS_PATH.read_text(encoding="utf-8"))
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        catalog = client.get("https://datasets-server.huggingface.co/first-rows",
                             params={"dataset": SOURCE, "config": "default", "split": "test"})
        rows = {item["row"]["call_id"]: item["row"] for item in catalog.raise_for_status().json()["rows"]}
        for recording in data["recordings"]:
            row = rows[recording["id"]]
            audio = client.get(row["audio"][0]["src"]).raise_for_status().content
            if hashlib.sha256(audio).hexdigest() != recording["sha256"]:
                raise SystemExit(f"El archivo {recording['id']} cambió.")
            with tempfile.NamedTemporaryFile(suffix=".mp3") as handle:
                handle.write(audio)
                handle.flush()
                probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                        "-of", "csv=p=0", handle.name], capture_output=True, text=True, check=True)
            recording["duration_ms"] = round(float(probe.stdout.strip()) * 1000)
            turns = turns_of(row["transcription"])
            if [who for who, _ in turns] != [turn["speaker"] for turn in recording["turns"]]:
                raise SystemExit(f"Los hablantes de {recording['id']} no coinciden con la referencia.")
            segments = json.loads((args.segments_dir / f"{recording['id']}.json").read_text(encoding="utf-8"))
            found = spans(turns, segments)
            for turn in recording["turns"]:
                turn["approx_start_ms"], turn["approx_end_ms"] = found.get(turn["n"], (None, None))
    Annotations.model_validate(data)
    ANNOTATIONS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(data['recordings'])} grabaciones actualizadas.")


if __name__ == "__main__":
    main()
