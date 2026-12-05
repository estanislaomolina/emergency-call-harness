import copy
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from emergency import api, copilot, georef
from emergency.contracts import Entry, Session

FIXTURES = georef.RECORDED


def recorded(url, *, params, timeout):
    place = next(p for p in georef.places().values()
                 if params == {**{k: v for k, v in p.query.model_dump().items() if v}, "max": 5})
    payload = json.loads((FIXTURES / f"{place.id}.json").read_text(encoding="utf-8"))
    return httpx.Response(200, request=httpx.Request("GET", url), json=payload)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ECH_DB", str(tmp_path / "copilot.sqlite3"))
    monkeypatch.setattr(httpx, "get", recorded)
    api.store.cache_clear()
    with TestClient(api.app, headers={"X-Workspace": "c" * 40}) as client:
        yield client
    api.store.cache_clear()


def test_offline_copilot_geocodes_but_never_confirms(client):
    sid = client.post("/sessions", json={"scenario": "kiosco"}).json()["id"]
    client.post(f"/sessions/{sid}/turns", json={"version": 1, "text": "¿Dónde ocurrió el incidente?"})
    result = client.post(f"/sessions/{sid}/copilot", json={"version": 2}).json()
    assert result["loaded"] == ["verify"] and len(result["effects"]["queries"]) == 1
    steps = [(t["action"], t["status"]) for t in result["state"]["trace"] if t["role"] == "copilot"]
    assert steps == [("geocode_card_location", "ok"), ("suggest_question", "ok")]
    assert result["state"]["card"]["incident_place"]["source"] == "extractor"
    assert result["state"]["card_version"] == 2
    cad = client.get(f"/cad/{sid}").json()
    assert cad["georef"]["place"] == "tilos-142" and not cad["plans"]
    # The operator confirms a candidate from the copilot's query; the copilot then proposes a unit.
    confirmed = client.post(f"/cad/{sid}/location", json={"version": 3, "query_id": cad["georef"]["id"], "index": 0})
    assert confirmed.status_code == 200, confirmed.text
    second = client.post(f"/sessions/{sid}/copilot", json={"version": 4}).json()
    plans = client.get(f"/cad/{sid}").json()["plans"]
    assert len(plans) == 1 and plans[0]["proposer"] == "copilot" and plans[0]["unit"] == "AMB-01"
    assert plans[0]["status"] == "proposed" and "más cercana" in plans[0]["justification"]
    approve = client.post(f"/cad/{sid}/plans/{plans[0]['id']}", json={"action": "approve"})
    assert approve.json()["status"] == "approved"
    third = client.post(f"/sessions/{sid}/copilot", json={"version": second["state"]["version"]}).json()
    assert not third["effects"]["plans"]


def test_harness_rejects_forbidden_and_unsafe_actions(client):
    session = Session(scenario="kiosco", provider="offline", mode="guarded")
    runner = copilot.Runner(session, copilot.Context())
    assert runner.run("approve_plan", {"plan": "x"})[0]["motivo"] == "permission"
    assert runner.run("confirm_location", {})[0]["motivo"] == "permission"
    assert runner.run("load_skill", {"node": "verify"})[0]["motivo"] == "entry_condition"
    assert runner.run("load_skill", {"node": "nada"})[0]["motivo"] == "unknown_node"
    assert runner.run("propose_plan", {"unit": "AMB-01", "justification": "x"})[0]["motivo"] == "location_unconfirmed"
    assert runner.run("list_units", {"kind": "helicoptero"})[0]["motivo"] == "invalid_arguments"
    session.card["incident_place"] = Entry(value="calle sin lista", source="extractor")
    assert runner.run("geocode_card_location", {})[0]["motivo"] == "not_whitelisted"
    rejected = [t.detail.split()[0] for t in session.trace if t.status == "rejected"]
    assert rejected == ["permission", "permission", "entry_condition", "unknown_node", "location_unconfirmed",
                        "invalid_arguments", "not_whitelisted"]


def test_copilot_cannot_propose_a_busy_unit(client):
    first, second = (client.post("/sessions", json={"scenario": "kiosco"}).json()["id"] for _ in range(2))
    for sid in (first, second):
        client.post(f"/sessions/{sid}/corrections", json={"version": 1, "field": "incident_place", "value": "Lugar"})
    plan = client.post(f"/cad/{first}/plans", json={"version": 2, "kind": "ambulancia"}).json()["id"]
    client.post(f"/cad/{first}/plans/{plan}", json={"action": "approve"})
    state = api.store().read(api.workspace("c" * 40), second)
    runner = copilot.Runner(state, copilot.Context(api.store(), api.workspace("c" * 40), second))
    assert runner.run("propose_plan", {"unit": "AMB-01", "justification": "x"})[0]["motivo"] == "unit_unavailable"
    assert runner.run("propose_plan", {"unit": "AMB-03", "justification": "x"})[0]["motivo"] == "unit_unavailable"
    assert runner.run("propose_plan", {"unit": "AMB-02", "justification": "Libre"})[0]["ok"]


def scripted(monkeypatch, steps):
    for name, value in {"ECH_API_KEY": "k", "ECH_API_URL": "http://unit.invalid", "ECH_MODEL": "m"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("ECH_OUTPUT_MODE", raising=False)
    requests = []

    def post(url, *, headers, json, timeout):
        requests.append(copy.deepcopy(json))
        name, arguments = steps.pop(0)
        call = {"id": f"c{len(requests)}", "type": "function",
                "function": {"name": name, "arguments": __import__("json").dumps(arguments)}}
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "choices": [{"message": {"content": None, "tool_calls": [call]}}], "usage": {"total_tokens": 50}})
    monkeypatch.setattr(httpx, "post", post)
    return requests


def test_remote_copilot_loop_sees_only_the_card(monkeypatch):
    requests = scripted(monkeypatch, [
        ("load_skill", {"node": "location"}),
        ("approve_plan", {"plan": "p"}),
        ("suggest_question", {"text": "¿En qué calle fue el choque?"}),
    ])
    session = Session(scenario="kiosco", provider="remote", mode="guarded",
                      card={"incident": Entry(value="choque", source="extractor", turn=1, quote="Vi un choque")})
    updated, runner = copilot.run(session, copilot.Context(tools=("load_skill", "suggest_question")))
    assert updated.question == "¿En qué calle fue el choque?" and runner.loaded == ["location"]
    assert len(requests) == 3 and requests[0]["tool_choice"] == "required"
    assert {spec["function"]["name"] for spec in requests[0]["tools"]} == {"load_skill", "suggest_question"}
    first = json.loads(requests[0]["messages"][1]["content"])
    assert set(first) == {"carta", "pendientes", "indice_de_guia", "nodo_actual"}
    assert "guidance" not in json.dumps(first) and "Vi un choque" not in json.dumps(first)
    assert requests[1]["messages"][-1]["role"] == "tool" and '"seccion"' in requests[1]["messages"][-1]["content"]
    assert json.loads(requests[2]["messages"][-1]["content"])["motivo"] == "permission"
    steps = [(t.role, t.action, t.status) for t in updated.trace if t.role in ("copilot", "runtime")]
    assert ("copilot", "tool_call", "rejected") in steps
    assert sum(t.tokens or 0 for t in updated.trace) == 150


def test_step_limit(monkeypatch):
    scripted(monkeypatch, [("list_units", {})] * copilot.MAX_STEPS)
    session = Session(scenario="kiosco", provider="remote", mode="guarded")
    updated, _ = copilot.run(session, copilot.Context(tools=("list_units", "suggest_question")))
    assert updated.trace[-2].action == "copilot_step_limit"
