"""Live voice turns: streamed witness replies, barge-in bookkeeping and timing events.

A voice turn is committed only after the client has consumed the whole reply. If the client
aborts the request (barge-in while the reply is still being generated), the generator is closed,
the provider stream is closed with it and nothing is saved. Interruptions during playback and
timings are recorded afterwards as separate events tied to a generation ID; events for any
generation other than the last committed one are stored as late and change nothing else.
"""

import json
from pathlib import Path
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import Field

from .agents import Agents, ProviderError
from .contracts import Model, Session, Trace
from .runtime import advance
from .scenarios import catalog
from .storage import Conflict

STATIC = Path(__file__).parent / "static"
TIMING_KEYS = {"stt_ms", "speech_end_to_first_sentence_ms", "speech_end_to_first_audio_ms",
               "request_to_first_sentence_ms", "request_to_first_audio_ms", "playback_ms"}


class VoiceTurn(Model):
    version: int = Field(ge=1)
    generation: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=1000, pattern=r"\S")


class VoiceEvent(Model):
    version: int = Field(ge=1)
    generation: int = Field(ge=1)
    outcome: str = Field(pattern=r"^(completed|interrupted|cancelled_before_commit|false_trigger)$")
    heard_sentences: int = Field(0, ge=0, le=50)
    total_sentences: int = Field(0, ge=0, le=50)
    timings: dict[str, float] = Field(default_factory=dict)


def last_generation(session: Session) -> int | None:
    for event in reversed(session.trace):
        if event.action == "voice_turn":
            return int(event.detail.split()[0].split("=")[1])
    return None


def line(payload: dict) -> bytes:
    return (json.dumps(payload, ensure_ascii=False) + "\n").encode()


def stream_turn(store, key, sid, session: Session, body: VoiceTurn):
    """NDJSON events: sentence*, then state or error. Saving happens only after the last sentence."""
    started = perf_counter()
    first_ms = None
    parts = []
    agents = Agents(session.provider, session.trace)
    try:
        for sentence in agents.reply_stream(catalog()[session.scenario].witness, session.turns, body.text):
            if first_ms is None:
                first_ms = round((perf_counter() - started) * 1000, 2)
            parts.append(sentence)
            yield line({"type": "sentence", "generation": body.generation, "index": len(parts) - 1,
                        "text": sentence, "elapsed_ms": round((perf_counter() - started) * 1000, 2)})
    except ProviderError as exc:
        yield line({"type": "error", "generation": body.generation, "detail": str(exc)})
        return
    if not parts:
        yield line({"type": "error", "generation": body.generation, "detail": "El testigo no respondió."})
        return
    updated = advance(session, " ".join(parts), body.text)
    updated.trace.append(Trace(role="runtime", action="voice_turn", status="ok", elapsed_ms=first_ms,
                               detail=f"generation={body.generation} sentences={len(parts)}"))
    try:
        saved = store().save(key, sid, body.version, updated)
    except Conflict:
        yield line({"type": "error", "generation": body.generation,
                    "detail": "Hay una revisión posterior. Actualizá antes de continuar."})
        return
    yield line({"type": "state", "generation": body.generation, "version": saved.version,
                "question": saved.question, "sentences": len(parts)})


def routes(workspace, store, checked):
    router = APIRouter()

    @router.get("/voice", include_in_schema=False)
    def page():
        return FileResponse(STATIC / "voice.html", media_type="text/html")

    @router.post("/sessions/{sid}/voice-turn")
    def voice_turn(sid: str, body: VoiceTurn, key=Depends(workspace)):
        session = checked(key, sid, body.version)
        if session.audio_segments:
            raise HTTPException(422, "Esta sesión se edita por segmentos de audio.")
        if len(session.turns) >= 59:
            raise HTTPException(422, "La sesión alcanzó el límite de turnos.")
        previous = last_generation(session)
        if previous is not None and body.generation <= previous:
            raise HTTPException(409, "La generación ya fue usada.")
        return StreamingResponse(stream_turn(store, key, sid, session, body), media_type="application/x-ndjson")

    @router.post("/sessions/{sid}/voice-events")
    def voice_event(sid: str, body: VoiceEvent, key=Depends(workspace)):
        session = checked(key, sid, body.version)
        unknown = set(body.timings) - TIMING_KEYS
        if unknown:
            raise HTTPException(422, f"Medición desconocida: {sorted(unknown)}")
        updated = session.model_copy(deep=True)
        committed = last_generation(updated)
        detail = f"generation={body.generation}"
        if body.outcome == "false_trigger":
            updated.trace.append(Trace(role="operator", action="vad_false_trigger", status="ok", detail=detail))
            return store().save(key, sid, body.version, updated)
        if body.outcome == "cancelled_before_commit":
            late = committed is not None and body.generation <= committed
            updated.trace.append(Trace(role="operator", action="voice_cancelled",
                                       status="discarded_late" if late else "ok", detail=detail))
        elif body.generation != committed:
            updated.trace.append(Trace(role="operator", action="voice_event", status="discarded_late", detail=detail))
            return store().save(key, sid, body.version, updated)
        elif body.outcome == "interrupted":
            updated.trace.append(Trace(role="operator", action="voice_interrupted", status="ok",
                                       detail=f"{detail} heard={body.heard_sentences}/{body.total_sentences}"))
        for name, value in sorted(body.timings.items()):
            updated.trace.append(Trace(role="operator", action="voice_timing", status="ok",
                                       detail=f"{detail} {name}", elapsed_ms=round(value, 2)))
        return store().save(key, sid, body.version, updated)

    return router
