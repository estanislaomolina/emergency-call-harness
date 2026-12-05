import pytest
from fastapi.testclient import TestClient

from emergency import api, skills, triage, triage_eval
from emergency.agents import Agents
from emergency.contracts import Entry, Session, Sign, Turn
from emergency.runtime import advance


def read(text):
    return {o.sign.value: o.value for o in triage.offline_observe([Turn(role="caller", text=text)])}


@pytest.mark.parametrize("text,expected", [
    ("Sí, puede caminar.", {"walks": "si"}),
    ("No puede caminar, le duele la pierna.", {"walks": "no"}),
    ("Respira pero no me responde.", {"breathes": "si", "responds": "no"}),
    ("No respira.", {"breathes": "no"}),
    ("No sé si respira, está boca abajo.", {}),
    ("No se mueve y no me contesta.", {"responds": "no"}),
])
def test_rules_read_only_what_the_witness_states(text, expected):
    assert read(text) == expected


def with_signs(**signs):
    session = Session(scenario="t", provider="offline", mode="guarded")
    session.card["people_affected"] = Entry(value="una persona afectada", source="extractor")
    for sign, value in signs.items():
        session.triage_signs[Sign(sign)] = Entry(value=value, source="extractor", turn=1, quote="x")
    return session


@pytest.mark.parametrize("signs,category,missing", [
    ({}, None, Sign.walks),
    ({"walks": "si"}, "verde", None),
    ({"walks": "no"}, None, Sign.breathes),
    ({"walks": "no", "breathes": "no"}, "rojo", None),
    ({"walks": "no", "breathes": "si"}, None, Sign.responds),
    ({"walks": "no", "breathes": "si", "responds": "no"}, "rojo", None),
    ({"walks": "no", "breathes": "si", "responds": "si"}, "amarillo", None),
])
def test_recommendation_follows_the_adapted_start_order(signs, category, missing):
    result = triage.recommend(with_signs(**signs))
    assert (result["category"], result["missing"]) == (category, missing)


def test_start_node_only_when_someone_is_affected():
    session = with_signs()
    session.card["incident"] = Entry(value="choque", source="extractor")
    session.card["incident_place"] = Entry(value="Los Tilos 142", source="extractor")
    assert skills.use_next(session, Agents("offline", session.trace)) == triage.QUESTIONS[Sign.walks]
    assert skills.selected_skill(session)["source"] == triage.SOURCE
    session.card["people_affected"] = Entry(value="no hay heridos", source="operator")
    assert not triage.pending(session)
    assert skills.select(session).id == "verify"


def test_observations_are_skipped_once_the_recommendation_is_complete():
    session = advance(Session(scenario="t", provider="offline", mode="guarded"),
                      "Hubo un choque. Veo una persona afectada.")
    session = advance(session, "Sí, puede caminar.", "¿Puede caminar?")
    assert triage.recommend(session)["category"] == "verde"
    session = advance(session, "No puede caminar.", "¿Y ahora?")
    assert session.triage_signs[Sign.walks].value == "si"


def test_offline_evaluation_and_injected_faults():
    runs = [triage_eval.interview(case, "offline") for case in triage_eval.cases()]
    assert all(run["match"] for run in runs)
    assert all(row["passed"] for row in triage_eval.injected())


def test_only_the_operator_stores_a_category(tmp_path, monkeypatch):
    monkeypatch.setenv("ECH_DB", str(tmp_path / "db.sqlite3"))
    api.store.cache_clear()
    with TestClient(api.app, headers={"X-Workspace": "t" * 40}) as client:
        sid = client.post("/sessions", json={"scenario": "personas"}).json()["id"]
        assert client.get(f"/sessions/{sid}/triage").json()["applies"] is False
        version = 1
        for text in ("¿Hay personas afectadas?", "¿Qué podés ver ahora?"):
            version = client.post(f"/sessions/{sid}/turns", json={"version": version, "text": text}).json()["version"]
        info = client.get(f"/sessions/{sid}/triage").json()
        assert info["applies"] and info["recommendation"]["category"] is None and info["confirmed"] is None
        assert client.post(f"/sessions/{sid}/triage", json={"version": version - 1, "category": "rojo"}).status_code == 409
        assert client.post(f"/sessions/{sid}/triage", json={"version": version, "category": "negro"}).status_code == 422
        saved = client.post(f"/sessions/{sid}/triage", json={"version": version, "category": "amarillo"}).json()
        assert saved["triage_category"] == {"value": "amarillo", "source": "operator", "turn": None, "quote": None,
                                            "segment_id": None, "segment_revision": None}
        confirms = [t for t in saved["trace"] if t["action"] == "triage_confirm"]
        assert [(t["role"], t["status"], t["detail"]) for t in confirms] == \
            [("operator", "accepted", "recomendada=sin_determinar elegida=amarillo")]
    api.store.cache_clear()


def test_model_reads_only_the_dialogue(monkeypatch):
    received = []

    def call(self, role, prompt, payload, result_type):
        received.append((role, payload))
        return triage.Observations(observations=[triage.Observation(sign="walks", value="no", turn=1,
                                                                    quote="No puede caminar")])
    monkeypatch.setattr(Agents, "call", call)
    session = with_signs()
    session.provider = "remote"
    session.turns = [Turn(role="caller", text="No puede caminar.")]
    triage.observe(session, Agents("remote", session.trace))
    assert received == [("triage", [{"role": "caller", "text": "No puede caminar."}])]
    assert session.triage_signs[Sign.walks].value == "no"
