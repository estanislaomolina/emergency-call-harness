import hashlib

from fastapi.testclient import TestClient

from emergency import api


def test_audio_revision_rebuilds_evidence_and_keeps_human_review(monkeypatch, tmp_path):
    monkeypatch.setenv("ECH_DB", str(tmp_path / "state.sqlite3"))
    api.store.cache_clear()
    with TestClient(api.app, headers={"X-Workspace": "x"*40}) as client:
        created = client.post("/audio/sessions", json={"segments": [
            {"id":1, "start_ms":0, "end_ms":1800, "text":"Vi un choque."},
            {"id":2, "start_ms":1800, "end_ms":5400, "text":"El choque ocurrió frente a Los Tilos 124."},
        ]})
        assert created.status_code == 201
        result = created.json()
        assert not result["state"]["card"]
        sid = result["id"]
        url = f"/audio/sessions/{sid}/segments/2"
        original = client.post(url, json={"version":1,"speaker":"caller","text":"El choque ocurrió frente a Los Tilos 124."})
        assert original.status_code == 200
        assert original.json()["card"]["incident_place"]["value"].endswith("124")
        human = client.post(f"/sessions/{sid}/corrections", json={"version":2,"field":"incident","value":"choque"})
        assert human.status_code == 200
        corrected = client.post(url, json={"version":3,"speaker":"caller","text":"El choque ocurrió frente a Los Tilos 142."})
        assert corrected.status_code == 200
        state = corrected.json()
        assert state["card"]["incident_place"]["value"].endswith("142")
        assert state["card"]["incident"]["source"] == "operator"
        assert state["audio_segments"][1]["revision"] == 3
        assert client.get(f"/sessions/{sid}?revision=2").json()["card"]["incident_place"]["value"].endswith("124")
        assert client.post(url,json={"version":3,"speaker":"unknown","text":"Ruido."}).status_code == 409
        removed = client.post(url,json={"version":4,"speaker":"operator","text":"El choque ocurrió frente a Los Tilos 142."})
        assert "incident_place" not in removed.json()["card"]
        assert client.post(f"/sessions/{sid}/turns",json={"version":5,"text":"Hola"}).status_code == 422
    api.store.cache_clear()


def test_audio_upload_size_and_transcription_boundary(monkeypatch):
    import emergency.audio_api
    monkeypatch.setattr(emergency.audio_api, "audio_enabled", lambda: True)
    monkeypatch.setattr(emergency.audio_api, "MAX_AUDIO_BYTES", 4)
    calls = []
    def fake(raw, language, purpose="recording"):
        calls.append((hashlib.sha256(raw).hexdigest(), language))
        return [{"id":1,"start_ms":0,"end_ms":1000,"text":"Hola","speaker":"unknown"}]
    monkeypatch.setattr(emergency.audio_api, "transcribe", fake)
    with TestClient(api.app) as client:
        assert client.post("/audio/transcribe", content=b"12345").status_code == 413
        response = client.post("/audio/transcribe?language=es", content=b"1234")
        assert response.status_code == 200
        assert response.json()[0]["speaker"] == "unknown"
        assert len(calls) == 1


def test_segment_revision_invalidates_dependent_proposals(monkeypatch, tmp_path):
    monkeypatch.setenv("ECH_DB", str(tmp_path / "state.sqlite3"))
    api.store.cache_clear()
    with TestClient(api.app, headers={"X-Workspace": "z"*40}) as client:
        segments = [
            {"id": 1, "start_ms": 0, "end_ms": 1800, "text": "Vi un choque.", "speaker": "caller"},
            {"id": 2, "start_ms": 1800, "end_ms": 5400, "text": "El choque ocurrió frente a Los Tilos 124.",
             "speaker": "caller"},
        ]
        created = client.post("/audio/sessions", json={"segments": segments}).json()
        sid, state = created["id"], created["state"]
        place = state["card"]["incident_place"]
        assert (place["segment_id"], place["segment_revision"]) == (2, 1)
        assert state["card"]["incident"]["segment_id"] == 1
        revised = client.post(f"/audio/sessions/{sid}/segments/2", json={
            "version": 1, "speaker": "caller", "text": "El choque ocurrió frente a Los Tilos 142."}).json()
        place = revised["card"]["incident_place"]
        assert place["value"].endswith("142") and (place["segment_id"], place["segment_revision"]) == (2, 2)
        events = [t for t in revised["trace"] if t["action"] in {"invalidate", "reevaluate"}]
        assert [(t["action"], t["field"], t["status"]) for t in events] == [
            ("invalidate", "incident_place", "ok"), ("reevaluate", "incident_place", "changed")]
        assert events[0]["detail"] == "segment 2 rev 1->2"
        # The incident came from segment 1, which did not change: it is not invalidated.
        assert revised["card"]["incident"]["segment_revision"] == 1
        # An unrelated revision does not touch the location entry.
        again = client.post(f"/audio/sessions/{sid}/segments/1", json={
            "version": 2, "speaker": "caller", "text": "Vi un choque."}).json()
        statuses = [(t["field"], t["status"]) for t in again["trace"] if t["action"] == "reevaluate"]
        assert statuses[-1] == ("incident", "confirmed")
        assert again["card"]["incident_place"]["segment_revision"] == 2
    api.store.cache_clear()
