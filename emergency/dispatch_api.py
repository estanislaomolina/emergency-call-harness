import json
from functools import lru_cache
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from . import georef
from .agents import Agents
from .skills import use_next
from .cad import Dispatch, UnitKind, UnitStatus
from .contracts import FieldName, Model, Trace
from .runtime import correct
from .storage import Conflict


class Revision(Model):
    version: int = Field(ge=1)


class Lookup(Revision):
    place: str | None = Field(default=None, max_length=40,
                              description="ID de una dirección de prueba. Si falta, se usa la ubicación de la carta.")


class Confirm(Revision):
    query_id: str = Field(max_length=36)
    index: int = Field(ge=0, le=4)


class Propose(Revision):
    kind: UnitKind


class Action(Model):
    action: Literal["approve", "reject", "release"]


def routes(workspace, store, checked, get_session):
    router = APIRouter(prefix="/cad")

    @lru_cache
    def cad(db):
        return Dispatch(db)

    @router.get("/places")
    def places():
        return {place.id: {"query": place.query.model_dump(exclude_none=True), "scenario": place.scenario,
                           "note": place.note} for place in georef.places().values()}

    @router.get("/units")
    def units(kind: UnitKind | None = None, status: UnitStatus | None = None, sid: str | None = None,
              key=Depends(workspace)):
        if sid:
            get_session(key, sid)
        return cad(store()).list_units(key, kind, status, sid)

    @router.get("/{sid}")
    def read(sid: str, key=Depends(workspace)):
        get_session(key, sid)
        return cad(store()).read(key, sid)

    @router.post("/{sid}/georef")
    def lookup(sid: str, body: Lookup, key=Depends(workspace)):
        session = checked(key, sid, body.version)
        if body.place is not None:
            place = georef.places().get(body.place)
            if place is None:
                raise HTTPException(404, "Dirección de prueba desconocida.")
        else:
            entry = session.card.get(FieldName.incident_place)
            if not entry or not entry.value:
                raise HTTPException(422, "La carta todavía no tiene una ubicación del incidente.")
            place = georef.match(entry.value)
            if place is None:
                raise HTTPException(422, "La ubicación de la carta no está en la lista de direcciones de prueba. "
                                         "No se consultó el servicio externo.")
        try:
            result = georef.search(place.id)
        except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError) as exc:
            raise HTTPException(502, "Georef no está disponible o devolvió una respuesta inválida.") from exc
        candidates = [item.model_dump() for item in result.candidates]
        ident = cad(store()).save_query(key, sid, body.version, session.card_version, place.id, json.dumps(candidates))
        return {"id": ident, "place": place.id, "status": result.status, "reasons": result.reasons,
                "candidates": candidates}

    @router.post("/{sid}/location")
    def confirm(sid: str, body: Confirm, key=Depends(workspace)):
        session = checked(key, sid, body.version)
        row = cad(store()).query(key, sid, body.query_id)
        if row is None:
            raise HTTPException(404, "Consulta geográfica desconocida.")
        card_version, payload = row
        if card_version != session.card_version:
            raise Conflict("La consulta corresponde a una revisión anterior de la carta.")
        candidates = json.loads(payload)
        if body.index >= len(candidates):
            raise HTTPException(422, "Candidato geográfico inexistente.")
        chosen = candidates[body.index]
        state = correct(session, FieldName.incident_place, chosen["label"])
        state.trace.append(Trace(role="operator", action="confirm_georef", status="ok",
                                 field=FieldName.incident_place, detail=body.query_id))
        state.question = use_next(state, Agents(state.provider, state.trace))
        saved = store().save(key, sid, body.version, state)
        cad(store()).save_confirmed(key, sid, saved.version, chosen["label"],
                                    chosen.get("latitude"), chosen.get("longitude"))
        return saved

    @router.post("/{sid}/plans", status_code=201)
    def propose(sid: str, body: Propose, key=Depends(workspace)):
        get_session(key, sid)
        return {"id": cad(store()).propose(key, sid, body.version, body.kind)}

    @router.post("/{sid}/plans/{plan_id}")
    def transition(sid: str, plan_id: str, body: Action, key=Depends(workspace)):
        try:
            return {"status": cad(store()).transition(key, sid, plan_id, body.action)}
        except KeyError as exc:
            raise HTTPException(404, "Plan o incidente desconocido.") from exc

    return router
