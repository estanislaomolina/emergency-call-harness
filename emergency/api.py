import hashlib
import os
from functools import lru_cache
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import Field

from . import copilot, triage
from .agents import Agents, ProviderError
from .audio_api import routes as audio_routes
from .contracts import FieldName, Model, Session
from .evaluate import run
from .dispatch_api import routes as dispatch_routes
from .voice_api import routes as voice_routes
from .runtime import advance, correct, reconnect
from .scenarios import catalog
from .storage import Conflict, Store

app = FastAPI(title="Emergency Call Harness", version="0.1.0")
from .skills import index, use_next, selected_skill


@lru_cache
def store():
    return Store(os.getenv("ECH_DB", "var/calls.sqlite3"))


def workspace(x_workspace: str = Header(min_length=32, max_length=128)):
    return hashlib.sha256(x_workspace.encode()).hexdigest()


class Start(Model):
    scenario: str
    mode: Literal["guarded", "verified"] = "guarded"
    provider: Literal["offline", "remote"] = "offline"


class Edit(Model):
    version: int = Field(ge=1)


class Question(Edit):
    text: str = Field(min_length=1, max_length=1000, pattern=r"\S")


class TriageChoice(Edit):
    category: Literal["verde", "amarillo", "rojo"]


class Correction(Edit):
    field: FieldName
    value: str = Field(max_length=250)


def get_session(key, sid, version=None):
    try:
        return store().read(key, sid, version)
    except KeyError:
        raise HTTPException(404, "Sesión o revisión desconocida.")


def checked(key, sid, version):
    current = get_session(key, sid)
    if current.version != version:
        raise HTTPException(409, "Hay una revisión posterior. Actualizá antes de guardar.")
    return current


@app.exception_handler(Conflict)
def conflict_handler(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse({"detail": str(exc) or "Otra operación actualizó la sesión."}, status_code=409)


@app.exception_handler(ProviderError)
def provider_handler(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse({"detail": str(exc)}, status_code=502)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/scenarios")
def scenarios():
    return [{"id": s.id, "title": s.title} for s in catalog().values()]


@app.get("/sessions")
def recent(key=Depends(workspace)):
    return store().recent(key)


@app.post("/sessions", status_code=201)
def start(body: Start, key=Depends(workspace)):
    scenario = catalog().get(body.scenario)
    if scenario is None:
        raise HTTPException(404, "Escenario desconocido.")
    if body.provider == "remote" and os.getenv("ECH_ALLOW_REMOTE") != "1":
        raise HTTPException(403, "Proveedor remoto desactivado.")
    session = Session(**body.model_dump())
    session = advance(session, scenario.witness.opening)
    sid, saved = store().create(key, session)
    return {"id": sid, "state": saved}


@app.get("/sessions/{sid}")
def read(sid: str, revision: int | None = None, key=Depends(workspace)):
    return get_session(key, sid, revision)


@app.post("/sessions/{sid}/turns")
def turn(sid: str, body: Question, key=Depends(workspace)):
    session = checked(key, sid, body.version)
    if session.audio_segments:
        raise HTTPException(422, "Esta sesión se edita por segmentos de audio.")
    if len(session.turns) >= 59:
        raise HTTPException(422, "La sesión alcanzó el límite de turnos.")
    reply = Agents(session.provider, session.trace).reply(catalog()[session.scenario].witness, session.turns, body.text)
    updated = advance(session, reply, body.text)
    return store().save(key, sid, body.version, updated)


@app.post("/sessions/{sid}/corrections")
def correction(sid: str, body: Correction, key=Depends(workspace)):
    session = checked(key, sid, body.version)
    updated = correct(session, body.field, body.value)
    updated.question = use_next(updated, Agents(updated.provider, updated.trace))
    return store().save(key, sid, body.version, updated)


@app.post("/sessions/{sid}/reconnect")
def reconnection(sid: str, body: Edit, key=Depends(workspace)):
    session = checked(key, sid, body.version)
    updated = reconnect(session)
    updated.question = use_next(updated, Agents(updated.provider, updated.trace))
    return store().save(key, sid, body.version, updated)


@app.post("/sessions/{sid}/copilot")
def copilot_run(sid: str, body: Edit, key=Depends(workspace)):
    session = checked(key, sid, body.version)
    if session.provider == "remote" and os.getenv("ECH_ALLOW_REMOTE") != "1":
        raise HTTPException(403, "Proveedor remoto desactivado.")
    context = copilot.Context(store=store(), key=key, sid=sid)
    updated, runner = copilot.run(session, context)
    saved = store().save(key, sid, body.version, updated)
    return {"state": saved, "question": runner.question, "loaded": runner.loaded, "effects": context.effects}


@app.get("/sessions/{sid}/triage")
def triage_state(sid: str, key=Depends(workspace)):
    session = get_session(key, sid)
    return {"applies": triage.involved(session), "recommendation": triage.recommend(session),
            "signs": {sign.value: entry.model_dump() for sign, entry in session.triage_signs.items()},
            "confirmed": session.triage_category.value if session.triage_category else None,
            "needs_review": triage.needs_review(session), "changes": triage.changes_since_choice(session)}


@app.post("/sessions/{sid}/triage")
def triage_confirm(sid: str, body: TriageChoice, key=Depends(workspace)):
    """Only the operator stores a START category; the panel acts as the operator."""
    session = checked(key, sid, body.version)
    updated = session.model_copy(deep=True)
    triage.confirm(updated, body.category, "operator")
    updated.question = use_next(updated, Agents(updated.provider, updated.trace))
    return store().save(key, sid, body.version, updated)


@app.get("/skills")
def skills_index():
    return index()


@app.get("/sessions/{sid}/skill")
def skill(sid: str, key=Depends(workspace)):
    return selected_skill(get_session(key, sid))


@app.get("/lab/{scenario}")
def lab(scenario: str):
    if scenario not in catalog():
        raise HTTPException(404, "Escenario desconocido.")
    return run(ids=[scenario])


app.include_router(audio_routes(workspace, store, checked))

app.include_router(dispatch_routes(workspace, store, checked, get_session))

app.include_router(voice_routes(workspace, store, checked))
