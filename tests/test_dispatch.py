import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from emergency import api, cad, georef


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ECH_DB", str(tmp_path / "calls.sqlite3"))
    api.store.cache_clear()
    yield TestClient(api.app, headers={"X-Workspace": "d" * 40})
    api.store.cache_clear()


def create(client):
    return client.post("/sessions", json={"scenario": "kiosco"}).json()["id"]


def correct(client, sid, version=1):
    result = client.post(f"/sessions/{sid}/corrections",
                         json={"field": "incident_place", "value": "Lugar de prueba", "version": version})
    assert result.status_code == 200
    return result.json()["version"]


def unit(client, sid, ident):
    return next(row for row in client.get(f"/cad/{sid}").json()["fleet"] if row["id"] == ident)


def propose(client, sid, version):
    response = client.post(f"/cad/{sid}/plans", json={"kind": "ambulancia", "version": version})
    assert response.status_code == 201, response.text
    return response.json()["id"]


FIXTURES = georef.RECORDED


def recorded(place_id, calls=None):
    """Replay a recorded Georef answer; fail if the request leaves the whitelist."""
    place = georef.places()[place_id]
    def stub(url, *, params, timeout):
        assert url == georef.ENDPOINT
        assert params == {**{k: v for k, v in place.query.model_dump().items() if v}, "max": 5}
        if calls is not None:
            calls.append(params)
        payload = json.loads((FIXTURES / f"{place_id}.json").read_text(encoding="utf-8"))
        return httpx.Response(200, request=httpx.Request("GET", url), json=payload)
    return stub


def ask_location(client, sid):
    result = client.post(f"/sessions/{sid}/turns", json={"text": "¿Dónde ocurrió el incidente?", "version": 1})
    assert result.status_code == 200
    return result.json()["version"]


def test_georef_uses_card_location_and_requires_operator_selection(client, monkeypatch):
    calls = []
    monkeypatch.setattr(httpx, "get", recorded("tilos-142", calls))
    sid = create(client)
    path = f"/cad/{sid}"
    assert client.post(path + "/georef", json={"version": 1}).status_code == 422
    assert not calls
    version = ask_location(client, sid)
    result = client.post(path + "/georef", json={"version": version})
    assert result.status_code == 200, result.text
    query = result.json()
    assert query["place"] == "tilos-142" and query["status"] == "ambiguous"
    assert {"varios_lugares", "sin_localidad"} <= set(query["reasons"])
    assert len(query["candidates"]) == 5 and len(calls) == 1
    assert client.post(path + "/plans", json={"kind": "ambulancia", "version": version}).status_code == 409
    assert client.post(path + "/location", json={"query_id": query["id"], "index": 4,
                                                  "version": version}).status_code == 200
    other = create(client)
    assert client.post(f"/cad/{other}/location",
                       json={"query_id": query["id"], "index": 0, "version": 1}).status_code == 404


def test_georef_single_candidate_and_distance(client, monkeypatch):
    monkeypatch.setattr(httpx, "get", recorded("cedros-13"))
    sid = create(client)
    query = client.post(f"/cad/{sid}/georef", json={"version": 1, "place": "cedros-13"}).json()
    assert query["status"] == "single" and query["reasons"] == []
    confirmed = client.post(f"/cad/{sid}/location", json={"query_id": query["id"], "index": 0, "version": 1})
    entry = confirmed.json()["card"]["incident_place"]
    assert entry["source"] == "operator" and entry["value"].startswith("LOS CEDROS 13")
    ambulances = client.get("/cad/units", params={"kind": "ambulancia", "sid": sid}).json()
    assert [unit["id"] for unit in ambulances] == ["AMB-02", "AMB-01", "AMB-03"]
    assert ambulances[0]["distance_km"] < 5 and ambulances[2]["status"] == "fuera_de_servicio"
    plan = propose(client, sid, confirmed.json()["version"])
    assert client.get(f"/cad/{sid}").json()["plans"][0]["unit"] == "AMB-02"
    assert client.post(f"/cad/{sid}/plans/{plan}", json={"action": "approve"}).json()["status"] == "approved"
    assert client.get("/cad/units", params={"status": "asignada"}).json()[0]["id"] == "AMB-02"


@pytest.mark.parametrize("place_id,status,reason", [
    ("larga-9", "none", "sin_candidatos"),
    ("ronda-sur-20", "ambiguous", "nombre_distinto"),
    ("viento-5", "ambiguous", "nombres_parecidos"),
])
def test_georef_zero_and_mismatched_candidates(client, monkeypatch, place_id, status, reason):
    monkeypatch.setattr(httpx, "get", recorded(place_id))
    sid = create(client)
    query = client.post(f"/cad/{sid}/georef", json={"version": 1, "place": place_id}).json()
    assert query["status"] == status and reason in query["reasons"]
    assert all(not candidate["street_match"] for candidate in query["candidates"]) == (reason != "nombres_parecidos")


def test_card_location_outside_whitelist_is_not_sent(client, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("No debe consultarse el servicio externo")
    monkeypatch.setattr(httpx, "get", forbidden)
    sid = create(client)
    version = correct(client, sid)
    assert client.post(f"/cad/{sid}/georef", json={"version": version}).status_code == 422
    assert client.post(f"/cad/{sid}/georef", json={"version": version, "place": "otra"}).status_code == 404


@pytest.mark.parametrize("error", [httpx.ConnectError("caído"), httpx.ReadTimeout("lento")])
def test_georef_failure_preserves_state(client, monkeypatch, error):
    def down(url, **kwargs):
        raise error
    monkeypatch.setattr(httpx, "get", down)
    sid = create(client)
    assert client.post(f"/cad/{sid}/georef", json={"version":1,"place":"cedros-13"}).status_code == 502
    assert client.get(f"/sessions/{sid}").json()["version"] == 1


def test_fleet_file_is_valid():
    units = cad.fleet()
    assert len(units) >= 8
    for kind in ("ambulancia", "bomberos", "patrulla"):
        assert sum(unit.kind == kind for unit in units.values()) >= 2


def test_dispatch_race_and_release_are_transactional(client):
    sessions = [create(client), create(client)]
    plans = [propose(client, sid, correct(client, sid)) for sid in sessions]
    urls = [f"/cad/{sid}/plans/{plan}" for sid, plan in zip(sessions, plans)]
    assert unit(client, sessions[0], "AMB-01")["available"]
    def approve(url):
        return client.post(url, json={"action":"approve"}).status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(approve, urls))
    assert sorted(results) == [200, 409]
    winner = results.index(200)
    assert approve(urls[winner]) == 200
    assert client.post(urls[winner], json={"action":"release"}).json()["status"] == "released"
    assert approve(urls[1-winner]) == 200
    assert unit(client, sessions[0], "AMB-01")["status"] == "asignada"


def test_changed_card_invalidates_plan(client):
    sid = create(client)
    version = correct(client, sid)
    plan = propose(client, sid, version)
    assert propose(client, sid, version) == plan
    # A revision that only adds trace (reconnection, copilot) keeps the plan valid.
    traced = client.post(f"/sessions/{sid}/reconnect", json={"version": version}).json()
    assert traced["card_version"] == version
    changed = client.post(f"/sessions/{sid}/corrections",
                          json={"field": "incident_place", "value": "Otro lugar", "version": traced["version"]})
    assert changed.json()["card_version"] == changed.json()["version"]
    url = f"/cad/{sid}/plans/{plan}"
    assert client.post(url, json={"action":"approve"}).status_code == 409
    assert client.post(url, json={"action":"reject"}).json()["status"] == "rejected"
    assert unit(client, sid, "AMB-01")["available"]


def test_trace_only_revision_keeps_plan_approvable(client):
    sid = create(client)
    version = correct(client, sid)
    plan = propose(client, sid, version)
    client.post(f"/sessions/{sid}/reconnect", json={"version": version})
    assert client.post(f"/cad/{sid}/plans/{plan}", json={"action": "approve"}).json()["status"] == "approved"
