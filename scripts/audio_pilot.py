"""Evaluate open, consented role-play recordings locally. Downloads stay in memory."""
import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from time import perf_counter

import httpx

from emergency.audio import transcribe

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--language", choices=("auto", "es", "fr", "en"), default="auto")
    parser.add_argument("--all-spanish", action="store_true", help="Usa los 17 casos con testigo en castellano.")
    args = parser.parse_args()
    source = "SoumiaDermouche/multilingual-emergency-calls"
    results = []
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        catalog = client.get("https://datasets-server.huggingface.co/first-rows",
                             params={"dataset": source, "config": "default", "split": "test"})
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
            reference = tokens(re.sub(r"(?im)^\s*(?:Operator|Caller):", "", row["transcription"]))
            hypothesis = tokens(" ".join(segment.text for segment in segments))
            errors = edit_distance(reference, hypothesis)
            results.append({"id":name,"sha256":audio_hash,"segments":len(segments),"elapsed_seconds":round(elapsed,2),
                            "errors":errors,"reference_words":len(reference),
                            "wer":round(errors/len(reference),4)})
            print(results[-1], flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    main()
