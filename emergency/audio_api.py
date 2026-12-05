import os
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, model_validator
from starlette.concurrency import run_in_threadpool

from .audio import AudioError, MAX_AUDIO_BYTES, audio_enabled, rebuild, transcribe
from .contracts import Model, Segment, Session


class ImportTranscript(Model):
    segments: list[Segment] = Field(min_length=1, max_length=120)
    provider: Literal["offline", "remote"] = "offline"
    mode: Literal["guarded", "verified"] = "guarded"

    @model_validator(mode="after")
    def chronological(self):
        ids = [segment.id for segment in self.segments]
        starts = [segment.start_ms for segment in self.segments]
        if len(ids) != len(set(ids)) or starts != sorted(starts):
            raise ValueError("Los segmentos requieren IDs únicos y orden cronológico.")
        return self


class ReviseSegment(Model):
    version: int = Field(ge=1)
    speaker: Literal["caller", "operator", "unknown"]
    text: str = Field(min_length=1, max_length=1400, pattern=r"\S")


def routes(workspace, store, checked):
    router = APIRouter()

    @router.get("/audio/capabilities")
    def capabilities():
        return {"enabled": audio_enabled()}

    @router.post("/audio/transcribe")
    async def analyze(request: Request, language: Literal["auto", "es", "en", "fr"] = "auto",
                      purpose: Literal["recording", "live"] = "recording"):
        if not audio_enabled():
            raise HTTPException(503, "STT local sin configurar.")
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_AUDIO_BYTES:
                raise HTTPException(413, "El audio excede 8 MiB.")
            data.extend(chunk)
        try:
            return await run_in_threadpool(transcribe, bytes(data), language, purpose)
        except AudioError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.post("/audio/sessions", status_code=201)
    def create(body: ImportTranscript, key=Depends(workspace)):
        if body.provider == "remote" and os.getenv("ECH_ALLOW_REMOTE") != "1":
            raise HTTPException(403, "Proveedor remoto desactivado.")
        session = Session(scenario="audio", provider=body.provider, mode=body.mode, audio_segments=body.segments)
        sid, saved = store().create(key, rebuild(session))
        return {"id": sid, "state": saved}

    @router.post("/audio/sessions/{sid}/segments/{segment_id}")
    def revise(sid: str, segment_id: int, body: ReviseSegment, key=Depends(workspace)):
        session = checked(key, sid, body.version)
        for i, segment in enumerate(session.audio_segments):
            if segment.id == segment_id:
                previous = session.model_copy(deep=True)
                session.audio_segments[i] = segment.model_copy(update={
                    "speaker": body.speaker, "text": body.text, "revision": segment.revision + 1,
                })
                return store().save(key, sid, body.version, rebuild(session, previous))
        raise HTTPException(404, "Segmento desconocido.")

    return router
