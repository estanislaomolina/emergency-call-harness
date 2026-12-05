"""Live voice latency: run a series of spoken questions, or summarize a session recorded by a person.

Automatic mode (macOS, needs `say`, FFmpeg and Playwright): questions are synthesized with a Spanish
system voice and fed to the browser as a fake microphone, with silences in between. Browser speech
synthesis is not available under automation, so the witness voice is simulated: it "speaks" for
60 ms per character. Times to first audio therefore include STT, model and streaming but not the
real synthesis start.

    python -m scripts.voice_latency --api http://localhost:8000 --provider remote --turns 20 \\
        --output reports/local/voice-latency.json

Session mode: a person holds a call in a normal browser on the voice page; the page records its own
timings in the trace, including the real synthesis start. Then:

    python -m scripts.voice_latency --api http://localhost:8000 --workspace <clave> --session <id> \\
        --output reports/local/voice-session.json
"""
import argparse
import json
import secrets
import shutil
import statistics
import subprocess
import tempfile
import urllib.request
from pathlib import Path

QUESTIONS = ["¿Qué pasó?", "¿Dónde ocurrió el incidente?", "¿Dónde estás vos?", "¿Cuántos vehículos ves?",
             "¿Hay personas afectadas?", "¿Podés confirmar la dirección?"]
SIMULATED_VOICE = """Object.defineProperty(window, 'speechSynthesis', {value:{
    getVoices: () => [{localService:true, lang:'es-AR'}], speaking:false, timer:null,
    cancel() { clearTimeout(this.timer); this.speaking=false; },
    speak(u) { this.speaking=true; setTimeout(() => u.onstart && u.onstart(), 30);
               this.timer = setTimeout(() => { this.speaking=false; u.onend && u.onend(); }, 30 + 60 * u.text.length); }
}}); window.SpeechSynthesisUtterance = class { constructor(t){ this.text=t; } };"""


def call(api, path, workspace, payload=None):
    request = urllib.request.Request(api + path, data=json.dumps(payload).encode() if payload is not None else None,
                                     headers={"X-Workspace": workspace, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(request, timeout=60))


def questions_wav(count, gap, folder):
    voice = next((line.split()[0] for line in subprocess.run(["say", "-v", "?"], capture_output=True, text=True,
                                                             check=True).stdout.splitlines() if " es_" in line), None)
    if voice is None:
        raise SystemExit("No hay una voz del sistema en castellano para sintetizar las preguntas.")
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    silence = folder / "silence.wav"
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", str(gap),
                    str(silence)], check=True)
    parts = [silence]
    for i in range(count):
        raw, wav = folder / f"q{i}.aiff", folder / f"q{i}.wav"
        subprocess.run(["say", "-v", voice, "-o", str(raw), QUESTIONS[i % len(QUESTIONS)]], check=True)
        subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(raw), "-ar", "16000", "-ac", "1", str(wav)], check=True)
        parts += [wav, silence]
    listing = folder / "list.txt"
    listing.write_text("".join(f"file '{p}'\n" for p in parts))
    out = folder / "questions.wav"
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy",
                    str(out)], check=True)
    return out


def summarize(trace):
    metrics = {}
    for event in trace:
        if event["action"] == "voice_timing" and event["elapsed_ms"] is not None:
            metrics.setdefault(event["detail"].split()[-1], []).append(event["elapsed_ms"])
    def stats(values):
        values = sorted(values)
        p90 = values[min(len(values) - 1, int(round(0.9 * (len(values) - 1))))]
        return {"n": len(values), "median_ms": round(statistics.median(values), 1), "p90_ms": round(p90, 1),
                "max_ms": round(values[-1], 1)}
    counts = {name: sum(e["action"] == name for e in trace)
              for name in ("voice_turn", "voice_interrupted", "voice_cancelled", "vad_false_trigger")}
    counts["late_events_discarded"] = sum(e["status"] == "discarded_late" for e in trace)
    model = [e for e in trace if e["action"] == "stream_caller"]
    first_token = [float(e["detail"].split("=")[1]) for e in model if e["detail"].startswith("first_token_ms=")]
    result = {"metrics": {name: stats(values) for name, values in sorted(metrics.items())}, "events": counts}
    if first_token:
        result["metrics"]["model_first_token_ms"] = stats(first_token)
    return result


def automatic(args):
    from playwright.sync_api import sync_playwright
    workspace = secrets.token_urlsafe(32)
    sid = call(args.api, "/sessions", workspace, {"scenario": args.scenario, "provider": args.provider})["id"]
    with tempfile.TemporaryDirectory(prefix="ech-voice-") as folder:
        audio = questions_wav(args.turns, args.gap, Path(folder))
        with sync_playwright() as runner:
            browser = runner.chromium.launch(channel=args.channel, headless=True, args=[
                "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                f"--use-file-for-fake-audio-capture={audio}%noloop"])
            page = browser.new_page(permissions=["microphone"])
            page.add_init_script(SIMULATED_VOICE)
            page.goto(f"{args.api}/voice#ws={workspace}&sid={sid}")
            page.get_by_role("button", name="Activar micrófono").click()
            deadline = (args.gap + 4) * (args.turns + 1) * 1000 + 60000
            waited = 0
            while waited < deadline:
                trace = call(args.api, f"/sessions/{sid}", workspace)["trace"]
                if sum(e["action"] == "voice_turn" for e in trace) >= args.turns:
                    break
                page.wait_for_timeout(2000)
                waited += 2000
            page.wait_for_timeout(3000)
            log = page.locator("#log").inner_text()
            browser.close()
    state = call(args.api, f"/sessions/{sid}", workspace)
    report = {"mode": "automatico", "provider": args.provider, "scenario": args.scenario, "turns_requested": args.turns,
              "gap_s": args.gap, "voice": "simulada (60 ms por carácter)", **summarize(state["trace"]),
              "dialogue": [{"role": t["role"], "text": t["text"]} for t in state["turns"]], "page_log": log}
    return report


def session_mode(args):
    state = call(args.api, f"/sessions/{args.session}", args.workspace)
    return {"mode": "sesion", "provider": state["provider"], "scenario": state["scenario"],
            "voice": "voz del navegador", **summarize(state["trace"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--provider", choices=("offline", "remote"), default="offline")
    parser.add_argument("--scenario", default="kiosco")
    parser.add_argument("--turns", type=int, default=20)
    parser.add_argument("--gap", type=float, default=9.0, help="Silencio entre preguntas, en segundos.")
    parser.add_argument("--channel", default="chromium")
    parser.add_argument("--workspace")
    parser.add_argument("--session")
    args = parser.parse_args()
    args.api = args.api.rstrip("/")
    report = session_mode(args) if args.session else automatic(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("metrics", "events")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
