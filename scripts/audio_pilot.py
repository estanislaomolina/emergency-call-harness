"""Evaluate open, consented role-play recordings locally. Downloads stay in memory.

WER is reported twice: over the whole reference (both speakers) and over the witness
words only. The witness figure aligns the full hypothesis to the full reference and
charges each edit to the speaker of the reference word it touches; an insertion is
charged to the speaker of the preceding reference word.
"""
import argparse
import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path
from time import perf_counter

import httpx

from emergency.audio import transcribe

SOURCE = "SoumiaDermouche/multilingual-emergency-calls"
IDS = {
    "espagnol_1.1": "1f75207448de4b7632a0973fc895b5bbb367c5526f21f32cae8f72f71b26be94",
    "espagnol_1.2": "8f8d39a01954a836e59096211ee90f1868e8074e51a3940084546e0bc85037f6",
    "espagnol_1.3": "49578725dddb9d73ff5193224ae52cc01d8fc0b4090d43784c3fa3321e1c4eb4",
}


def tokens(text):
    normalized = unicodedata.normalize("NFC", text.casefold())
    return re.findall(r"[^\W_]+", normalized)


def edit_distance(reference, hypothesis):
    previous = list(range(len(hypothesis) + 1))
    for i, expected in enumerate(reference, 1):
        row = [i]
        for j, actual in enumerate(hypothesis, 1):
            row.append(min(row[-1] + 1, previous[j] + 1, previous[j - 1] + (actual != expected)))
        previous = row
    return previous[-1]


def speaker_words(transcription):
    """Reference tokens paired with the speaker label of their line."""
    labelled = []
    for line in transcription.splitlines():
        match = re.match(r"\s*(Operator|Caller)\s*:(.*)", line, re.I)
        if match:
            role = "caller" if match[1].casefold() == "caller" else "operator"
            labelled.extend((word, role) for word in tokens(match[2]))
    return labelled


def errors_by_speaker(labelled, hypothesis):
    """Levenshtein alignment with backtrace; returns edits charged to each speaker."""
    reference = [word for word, _ in labelled]
    n, m = len(reference), len(hypothesis)
    table = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        table[i][0] = i
    for j in range(m + 1):
        table[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            table[i][j] = min(table[i - 1][j] + 1, table[i][j - 1] + 1,
                              table[i - 1][j - 1] + (reference[i - 1] != hypothesis[j - 1]))
    charged = {"caller": 0, "operator": 0}
    i, j = n, m
    while i or j:
        if i and j and table[i][j] == table[i - 1][j - 1] + (reference[i - 1] != hypothesis[j - 1]):
            charged[labelled[i - 1][1]] += reference[i - 1] != hypothesis[j - 1]
            i, j = i - 1, j - 1
        elif i and table[i][j] == table[i - 1][j] + 1:
            charged[labelled[i - 1][1]] += 1
            i -= 1
        else:
            owner = labelled[i - 1][1] if i else (labelled[0][1] if labelled else "caller")
            charged[owner] += 1
            j -= 1
    return charged


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--language", choices=("auto", "es", "fr", "en"), default="auto")
    parser.add_argument("--all-spanish", action="store_true", help="Usa los 17 casos con testigo en castellano.")
    parser.add_argument("--model", type=Path, help="GGML de whisper.cpp. Reemplaza ECH_WHISPER_MODEL.")
    parser.add_argument("--segments-dir", type=Path,
                        help="Carpeta local para guardar los segmentos por grabación (no versionar).")
    args = parser.parse_args()
    if args.model:
        os.environ["ECH_WHISPER_MODEL"] = str(args.model.resolve())
    model_path = os.environ.get("ECH_WHISPER_MODEL")
    if not model_path:
        raise SystemExit("Indicá --model o ECH_WHISPER_MODEL.")
    results = []
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        catalog = client.get("https://datasets-server.huggingface.co/first-rows",
                             params={"dataset": SOURCE, "config": "default", "split": "test"})
        rows = {item["row"]["call_id"]: item["row"] for item in catalog.raise_for_status().json()["rows"]}
        selected = [name for name, row in rows.items() if row["language"] == "es"] if args.all_spanish else list(IDS)
        if args.all_spanish and len(selected) != 17:
            raise SystemExit("La lista remota ya no coincide con los 17 casos documentados.")
        for name in selected:
            expected_hash = IDS.get(name)
            row = rows[name]
            audio = client.get(row["audio"][0]["src"]).raise_for_status().content
            audio_hash = hashlib.sha256(audio).hexdigest()
            if expected_hash and audio_hash != expected_hash:
                raise SystemExit(f"El archivo {name} cambió.")
            started = perf_counter()
            segments = transcribe(audio, language=args.language)
            elapsed = perf_counter() - started
            labelled = speaker_words(row["transcription"])
            reference = [word for word, _ in labelled]
            hypothesis = tokens(" ".join(segment.text for segment in segments))
            errors = edit_distance(reference, hypothesis)
            charged = errors_by_speaker(labelled, hypothesis)
            caller_words = sum(role == "caller" for _, role in labelled)
            results.append({
                "id": name, "sha256": audio_hash, "segments": len(segments),
                "elapsed_seconds": round(elapsed, 2),
                "errors": errors, "reference_words": len(reference), "wer": round(errors / len(reference), 4),
                "caller_errors": charged["caller"], "caller_words": caller_words,
                "caller_wer": round(charged["caller"] / caller_words, 4) if caller_words else None,
            })
            if args.segments_dir:
                args.segments_dir.mkdir(parents=True, exist_ok=True)
                (args.segments_dir / f"{name}.json").write_text(
                    json.dumps([segment.model_dump() for segment in segments], ensure_ascii=False, indent=2),
                    encoding="utf-8")
            print(results[-1], flush=True)
    total = lambda key: sum(item[key] for item in results)
    summary = {
        "model": Path(model_path).name, "model_sha256": sha256_file(model_path), "language": args.language,
        "recordings": len(results),
        "errors": total("errors"), "reference_words": total("reference_words"),
        "wer": round(total("errors") / total("reference_words"), 4),
        "caller_errors": total("caller_errors"), "caller_words": total("caller_words"),
        "caller_wer": round(total("caller_errors") / total("caller_words"), 4),
        "median_elapsed_seconds": sorted(item["elapsed_seconds"] for item in results)[len(results) // 2],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"summary": summary, "recordings": results}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
