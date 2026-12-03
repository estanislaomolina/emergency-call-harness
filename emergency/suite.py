"""Run bounded, resumable model evaluations on synthetic scenarios."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from .agents import ProviderError
from .evaluate import run
from .scenarios import SCENARIO_PATH, catalog


def fingerprint():
    digest = hashlib.sha256()
    for file in sorted(Path(__file__).parent.glob("*.py")) + [SCENARIO_PATH]:
        digest.update(file.read_bytes())
    for name in ("ECH_MODEL", "ECH_API_URL", "ECH_OUTPUT_MODE", "ECH_INPUT_USD_PER_M", "ECH_OUTPUT_USD_PER_M"):
        digest.update(os.getenv(name, "").encode())
    return digest.hexdigest()


def save(path, payload):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scenario", action="append", choices=list(catalog()))
    args = parser.parse_args()
    scenarios = args.scenario or list(catalog())
    key = fingerprint()
    if args.output.exists():
        report = json.loads(args.output.read_text(encoding="utf-8"))
        if report["fingerprint"] != key or scenarios != report["requested"]:
            raise SystemExit("La configuración cambió. Elegí otra ruta de salida.")
    else:
        report = {"fingerprint":key,"model":os.environ.get("ECH_MODEL"),"format":os.getenv("ECH_OUTPUT_MODE","tools"),
                  "requested":scenarios,"runs":{},"errors":{}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for ident in scenarios:
        if ident in report["runs"]:
            continue
        try:
            report["runs"][ident] = run("remote", [ident])
            report["errors"].pop(ident, None)
            print(f"{ident}: completado", flush=True)
        except ProviderError as exc:
            report["errors"][ident] = str(exc)
            print(f"{ident}: {exc}", flush=True)
        save(args.output, report)
        if len(report["errors"]) >= 3:
            break
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
