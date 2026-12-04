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
