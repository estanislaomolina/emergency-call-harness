from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from emergency import api, georef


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


def propose(client, sid, version):
    response = client.post(f"/cad/{sid}/plans", json={"kind": "ambulancia", "version": version})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_georef_candidate_requires_operator_selection(client, monkeypatch):
    def stub(url, *, params, timeout):
        assert url == georef.ENDPOINT
        assert params == {**georef.PLACES["cordoba"], "max": 5}
        return httpx.Response(200, request=httpx.Request("GET", url), json={
            "direcciones": [
                {"nomenclatura": "Dirección A", "ubicacion": {"lat": -31.4, "lon": -64.2}},
                {"nomenclatura": "Dirección B", "ubicacion": None},
            ],
        })
    monkeypatch.setattr(httpx, "get", stub)
    sid = create(client)
    path = f"/cad/{sid}"
    result = client.post(path + "/georef", json={"place": "cordoba", "version": 1})
    assert result.status_code == 200
    query = result.json()
    assert len(query["candidates"]) == 2
    assert client.post(path + "/plans", json={"kind":"ambulancia","version":1}).status_code == 409
    assert client.post(path + "/location", json={"query_id":query["id"],"index":4,"version":1}).status_code == 422
    other = create(client)
    assert client.post(f"/cad/{other}/location",
                       json={"query_id":query["id"],"index":0,"version":1}).status_code == 404
    confirmed = client.post(path + "/location", json={"query_id":query["id"],"index":1,"version":1})
    assert confirmed.json()["card"]["incident_place"]["value"] == "Dirección B"
    assert confirmed.json()["card"]["incident_place"]["source"] == "operator"
    assert client.post(path + "/location", json={"query_id":query["id"],"index":0,"version":2}).status_code == 409


def test_georef_failure_preserves_state(client, monkeypatch):
    def down(place):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(georef, "search", down)
    sid = create(client)
    assert client.post(f"/cad/{sid}/georef", json={"version":1,"place":"cordoba"}).status_code == 502
    assert client.get(f"/sessions/{sid}").json()["version"] == 1
    monkeypatch.setattr(georef, "search", lambda place: [])
    assert client.post(f"/cad/{sid}/georef", json={"version":1,"place":"cordoba"}).json()["candidates"] == []


def test_dispatch_race_and_release_are_transactional(client):
    sessions = [create(client), create(client)]
    plans = [propose(client, sid, correct(client, sid)) for sid in sessions]
    urls = [f"/cad/{sid}/plans/{plan}" for sid, plan in zip(sessions, plans)]
    assert client.get(f"/cad/{sessions[0]}").json()["fleet"][0]["available"]
    def approve(url):
        return client.post(url, json={"action":"approve"}).status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(approve, urls))
    assert sorted(results) == [200, 409]
    winner = results.index(200)
    assert approve(urls[winner]) == 200
    assert client.post(urls[winner], json={"action":"release"}).json()["status"] == "released"
    assert approve(urls[1-winner]) == 200
    assert not client.get(f"/cad/{sessions[0]}").json()["fleet"][0]["available"]


def test_changed_card_invalidates_plan(client):
    sid = create(client)
    version = correct(client, sid)
    plan = propose(client, sid, version)
    assert propose(client, sid, version) == plan
    correct(client, sid, version)
    url = f"/cad/{sid}/plans/{plan}"
    assert client.post(url, json={"action":"approve"}).status_code == 409
    assert client.post(url, json={"action":"reject"}).json()["status"] == "rejected"
    assert client.get(f"/cad/{sid}").json()["fleet"][0]["available"]
