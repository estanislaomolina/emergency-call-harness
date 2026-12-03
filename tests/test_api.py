import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from emergency import api
from emergency.agents import Agents, ProviderError
from emergency.storage import Conflict, Store
from emergency.contracts import Session


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ECH_DB", str(tmp_path / "calls.sqlite3"))
    monkeypatch.delenv("ECH_ALLOW_REMOTE", raising=False)
    api.store.cache_clear()
    with TestClient(api.app, headers={"X-Workspace": "a"*40}) as client:
        yield client
    api.store.cache_clear()


def create(client):
    result = client.post("/sessions", json={"scenario":"kiosco"})
    assert result.status_code == 201, result.text
    return "/sessions/" + result.json()["id"]


def test_roundtrip(client):
    url = create(client)
    opening = client.get(url).json()
    assert "incident_place" not in opening["card"] and "142" not in json.dumps(opening)
    def ask(v):
        return client.post(url + "/turns", json={"text":"¿Dónde ocurrió el incidente?", "version":v})
    assert "142" in ask(1).json()["card"]["incident_place"]["value"]
    review = client.post(url+"/corrections", json={"version":2,"field":"incident_place","value":""}).json()
    assert review["card"]["incident_place"]["source"] == "operator"
    latest = ask(3).json()
    assert latest["card"]["incident_place"]["value"] is None
    assert any(t["detail"] == "human_review" for t in latest["trace"])
    assert ask(3).status_code == 409
    assert client.get(url,params={"revision":1}).json() == opening
    assert client.get(url,headers={"X-Workspace":"b"*40}).status_code == 404
    assert client.get("/sessions").json()[0]["version"] == 4


def test_tool_failure(client, monkeypatch):
    url = create(client)
    before = client.get(url).json()
    def fail(*args):
        raise ProviderError("Fallo simulado.")
    monkeypatch.setattr(Agents,"extract",fail)
    assert client.post(url+"/turns",json={"text":"¿Dónde ocurrió?", "version":1}).status_code == 502
    assert client.get(url).json() == before


def test_catalog(client):
    assert all(set(s) == {"id","title"} for s in client.get("/scenarios").json())
    assert client.post("/sessions",json={"scenario":"kiosco","provider":"remote"}).status_code == 403
    assert client.post("/sessions",json={"scenario":"missing"}).status_code == 404


def test_concurrent(tmp_path):
    store = Store(tmp_path/"db")
    sid, initial = store.create("w",Session(scenario="kiosco",provider="offline",mode="guarded"))
    def attempt(value):
        try:
            return store.save("w",sid,1,initial.model_copy(update={"question":value})).version
        except Conflict:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert set(pool.map(attempt,["A","B"])) == {2,"conflict"}
