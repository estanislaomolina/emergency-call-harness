from emergency.agents import Agents
from emergency.contracts import Entry, Segment, Session
from emergency.skills import selected_skill, use_next


def test_intake_only_exposes_the_active_node():
    session = Session(scenario="test", provider="offline", mode="guarded")
    agents = Agents("offline", session.trace)
    assert use_next(session, agents)
    assert selected_skill(session)["id"] == "incident"
    session.card["incident"] = Entry(value="choque", source="extractor")
    assert use_next(session, agents)
    assert selected_skill(session)["id"] == "location"
    session.card["incident_place"] = Entry(value="Lugar de prueba", source="extractor")
    assert use_next(session, agents)
    assert selected_skill(session)["id"] == "verify"
    session.card["incident_place"].source = "operator"
    use_next(session, agents)
    assert selected_skill(session) is None


def test_uncertain_speaker_uses_review_before_geocoding():
    session = Session(scenario="audio", provider="offline", mode="guarded",
                      audio_segments=[Segment(id=1, start_ms=0, end_ms=1500, text="Se escucha una voz.")])
    use_next(session, Agents("offline", session.trace))
    assert selected_skill(session)["id"] == "speaker"


def test_model_receives_only_the_loaded_step(monkeypatch):
    from emergency.skills import Draft
    session = Session(scenario="test", provider="remote", mode="guarded")
    received = []
    def draft(self, role, prompt, payload, result_type):
        received.append((role, payload))
        return Draft(text="¿Qué pasó?")
    monkeypatch.setattr(Agents, "call", draft)
    assert use_next(session, Agents("remote", session.trace)) == "¿Qué pasó?"
    assert received == [("assistant", {"paso": "¿Qué pasó en el lugar del incidente?"})]


import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from emergency import api, skills
from emergency.runtime import advance
from emergency.scenarios import catalog


def test_tree_is_valid_and_index_hides_guidance():
    tree = skills.tree()
    assert len(tree.nodes) == 7
    assert {"contradiction", "reconnect", "start"} <= set(skills.nodes())
    for entry in skills.index():
        assert set(entry) == {"id", "title", "summary"}


@pytest.mark.parametrize("change,message", [
    (lambda t: t["nodes"][0]["transitions"].append("missing"), "inexistentes"),
    (lambda t: [n["transitions"].remove("reconnect") for n in t["nodes"] if "reconnect" in n["transitions"]],
     "inalcanzables"),
    (lambda t: [n.update(transitions=[x for x in n["transitions"] if x != "exit"]) for n in t["nodes"]],
     "salida"),
    (lambda t: t["nodes"][3].update(requires=["telefono"]), "Evidencia"),
    (lambda t: t["nodes"][3].update(priority=1), "prioridades"),
])
def test_invalid_trees_are_rejected(change, message):
    tree = json.loads(skills.TREE_PATH.read_text(encoding="utf-8"))
    change(tree)
    with pytest.raises(ValidationError, match=message):
        skills.Tree.model_validate(tree)


def replay(ident):
    scenario = catalog()[ident]
    session = Session(scenario=ident, provider="offline", mode="guarded")
    states = []
    for step in scenario.steps:
        session = advance(session, step.reply, step.question)
        states.append(session)
    return states


def test_contradiction_node_after_witness_changes_a_value():
    states = replay("altura")
    assert skills.selected_skill(states[1])["id"] == "verify"
    last = states[2]
    assert skills.selected_skill(last)["id"] == "contradiction"
    assert "Ubicación del incidente" in last.question
    assert [t.detail for t in last.trace if t.action == "contradiction"] == ["turn 3 -> 5"]


def test_every_scenario_follows_declared_transitions():
    for ident in catalog():
        final = replay(ident)[-1]
        moves = [t for t in final.trace if t.action == "skill_transition"]
        assert all(t.status == "ok" for t in moves), (ident, [t.detail for t in moves])


def test_reconnection_loads_its_node_once(tmp_path, monkeypatch):
    monkeypatch.setenv("ECH_DB", str(tmp_path / "db.sqlite3"))
    api.store.cache_clear()
    with TestClient(api.app, headers={"X-Workspace": "r" * 40}) as client:
        sid = client.post("/sessions", json={"scenario": "kiosco"}).json()["id"]
        state = client.post(f"/sessions/{sid}/reconnect", json={"version": 1}).json()
        assert "volvió a comunicarse" in state["question"]
        assert client.get(f"/sessions/{sid}/skill").json()["id"] == "reconnect"
        assert client.post(f"/sessions/{sid}/reconnect", json={"version": 1}).status_code == 409
        after = client.post(f"/sessions/{sid}/turns", json={"version": 2, "text": "¿Dónde ocurrió el incidente?"}).json()
        assert client.get(f"/sessions/{sid}/skill").json()["id"] == "verify"
        assert any(t["detail"] == "reconnect->verify" for t in after["trace"])
        assert [n["id"] for n in client.get("/skills").json()][0] == "reconnect"
    api.store.cache_clear()
