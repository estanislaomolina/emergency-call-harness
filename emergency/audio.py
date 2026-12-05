"""Local, bounded transcription and reconstruction of audio-derived evidence."""

import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import wave

from .agents import Agents
from .contracts import Segment, Session, Trace, Turn
from .runtime import review_proposals

MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_DURATION_MS = 120_000
from .skills import use_next


class AudioError(RuntimeError):
    pass


def audio_enabled():
    return all(os.getenv(key) for key in ("ECH_FFMPEG", "ECH_WHISPER_CLI", "ECH_WHISPER_MODEL"))


def run_tool(args, timeout):
    try:
        subprocess.run(args, capture_output=True, check=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AudioError("No se pudo procesar el audio con las herramientas locales.") from exc


def model_for(purpose="recording"):
    """Live turns may use a smaller model (ECH_WHISPER_MODEL_LIVE) to cut latency."""
    if purpose == "live" and os.getenv("ECH_WHISPER_MODEL_LIVE"):
        return os.environ["ECH_WHISPER_MODEL_LIVE"]
    return os.environ["ECH_WHISPER_MODEL"]


def transcribe(data, language="auto", purpose="recording"):
    if not audio_enabled():
        raise AudioError("Configurá FFmpeg, whisper.cpp y el modelo en el servidor.")
    if not data or len(data) > MAX_AUDIO_BYTES:
        raise AudioError("El archivo debe ocupar entre 1 byte y 8 MiB.")
    with TemporaryDirectory(prefix="ech-stt-") as folder:
        root = Path(folder)
        source = root / "upload"
        wav = root / "mono.wav"
        result = root / "transcript"
        source.write_bytes(data)
        run_tool([os.environ["ECH_FFMPEG"], "-nostdin", "-v", "error",
                  "-protocol_whitelist", "file", "-i", str(source), "-t", "121",
                  "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)], 25)
        try:
            with wave.open(str(wav)) as normalized:
                duration = round(normalized.getnframes() * 1000 / normalized.getframerate())
        except (wave.Error, OSError, EOFError) as exc:
            raise AudioError("El archivo no contiene audio compatible.") from exc
        if not 0 < duration <= MAX_DURATION_MS:
            raise AudioError("El audio debe durar como máximo 120 segundos.")
        run_tool([os.environ["ECH_WHISPER_CLI"], "-m", model_for(purpose),
                  "-f", str(wav), "-l", language, "-t", "4", "-ng", "-oj", "-of", str(result)], 240)
        try:
            raw = json.loads(result.with_suffix(".json").read_text(encoding="utf-8"))
            segments = [
                Segment(id=i, start_ms=item["offsets"]["from"],
                        end_ms=min(item["offsets"]["to"], duration), text=item["text"].strip())
                for i, item in enumerate(raw["transcription"], 1)
                if item["text"].strip() and item["offsets"]["from"] < duration
            ]
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise AudioError("La salida de transcripción tiene un formato inválido.") from exc
    if not segments or len(segments) > 120:
        raise AudioError("La transcripción debe contener entre 1 y 120 segmentos.")
    return segments


def invalidated_by_revision(previous: Session, segments) -> list[tuple]:
    """Extractor entries whose source segment changed revision since they were proposed."""
    current = {segment.id: segment.revision for segment in segments}
    stale = []
    for field, entry in previous.card.items():
        if entry.source != "extractor" or entry.segment_id is None:
            continue
        revision = current.get(entry.segment_id)
        if revision != entry.segment_revision:
            stale.append((field, entry, revision))
    return stale


def rebuild(session: Session, previous: Session | None = None) -> Session:
    """Replay finished segments through the extractor.

    Each extractor entry keeps the segment ID and revision it came from. When a segment
    revision changes, the entries that depended on it are recorded as invalidated and
    re-evaluated with the updated evidence. Operator entries are never replaced.
    """
    updated = session.model_copy(deep=True)
    stale = invalidated_by_revision(previous, updated.audio_segments) if previous else []
    for field, entry, revision in stale:
        updated.trace.append(Trace(role="runtime", action="invalidate", status="ok", field=field,
                                   detail=f"segment {entry.segment_id} rev {entry.segment_revision}->{revision}"))
    updated.card = {key: entry for key, entry in updated.card.items() if entry.source == "operator"}
    updated.turns = []
    agents = Agents(updated.provider, updated.trace)
    for segment in updated.audio_segments:
        role = segment.speaker
        updated.turns.append(Turn(role=role, text=segment.text))
        if role == "caller":
            review_proposals(updated, agents.extract(updated.turns), agents, updated.mode)
    for entry in updated.card.values():
        if entry.source == "extractor" and entry.turn:
            segment = updated.audio_segments[entry.turn - 1]
            entry.segment_id, entry.segment_revision = segment.id, segment.revision
    for field, entry, _ in stale:
        after = updated.card.get(field)
        if after is None or after.source == "operator":
            outcome = "removed" if after is None else "kept_human"
        elif after.value == entry.value and after.segment_id == entry.segment_id:
            outcome = "confirmed"
        else:
            outcome = "changed"
        updated.trace.append(Trace(role="runtime", action="reevaluate", status=outcome, field=field,
                                   detail=f"{entry.value!r} -> {after.value if after else None!r}"))
    updated.question = use_next(updated, agents)
    updated.trace.append(Trace(role="runtime", action="audio_replay", status="ok"))
    return updated
