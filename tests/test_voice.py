import json
from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from emergency import api
from emergency.agents import Agents
from emergency.contracts import Turn
from emergency.scenarios import catalog
from emergency.voice_api import VoiceTurn, stream_turn


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ECH_DB", str(tmp_path / "voice.sqlite3"))
    api.store.cache_clear()
    with TestClient(api.app, headers={"X-Workspace": "v" * 40}) as client:
        yield client
    api.store.cache_clear()


def start(client):
    return client.post("/sessions", json={"scenario": "kiosco"}).json()["id"]


def voice(client, sid, version, generation, text="¿Dónde ocurrió el incidente?"):
    with client.stream("POST", f"/sessions/{sid}/voice-turn",
                       json={"version": version, "generation": generation, "text": text}) as response:
        if response.status_code != 200:
            return response.status_code, []
        return 200, [json.loads(line) for line in response.iter_lines() if line]


def test_voice_turn_streams_then_commits(client):
    sid = start(client)
    status, messages = voice(client, sid, 1, 1)
    assert status == 200
    assert [m["type"] for m in messages] == ["sentence", "state"]
    assert messages[0]["text"] == "El choque ocurrió frente a Los Tilos 142."
    assert messages[-1]["version"] == 2 and all(m["generation"] == 1 for m in messages)
    state = client.get(f"/sessions/{sid}").json()
    assert state["card"]["incident_place"]["value"] == "frente a Los Tilos 142"
    assert [t["detail"] for t in state["trace"] if t["action"] == "voice_turn"] == ["generation=1 sentences=1"]
    assert voice(client, sid, 2, 1)[0] == 409          # a generation cannot be reused
    assert voice(client, sid, 1, 2)[0] == 409          # stale version


def test_voice_events_record_interruption_timings_and_late_events(client):
    sid = start(client)
    voice(client, sid, 1, 1)
    done = client.post(f"/sessions/{sid}/voice-events", json={
        "version": 2, "generation": 1, "outcome": "interrupted", "heard_sentences": 0, "total_sentences": 1,
        "timings": {"request_to_first_sentence_ms": 12.5, "stt_ms": 800}}).json()
    actions = [(t["action"], t["status"], t["detail"]) for t in done["trace"][-3:]]
    assert actions == [("voice_interrupted", "ok", "generation=1 heard=0/1"),
                       ("voice_timing", "ok", "generation=1 request_to_first_sentence_ms"),
                       ("voice_timing", "ok", "generation=1 stt_ms")]
    late = client.post(f"/sessions/{sid}/voice-events", json={
        "version": 3, "generation": 7, "outcome": "completed", "timings": {"stt_ms": 1}}).json()
    assert [(t["action"], t["status"]) for t in late["trace"][-1:]] == [("voice_event", "discarded_late")]
    assert not any(t["detail"] == "generation=7 stt_ms" for t in late["trace"])
    cancelled = client.post(f"/sessions/{sid}/voice-events", json={
        "version": 4, "generation": 2, "outcome": "cancelled_before_commit"}).json()
    assert cancelled["trace"][-1]["action"] == "voice_cancelled" and cancelled["trace"][-1]["status"] == "ok"
    noise = client.post(f"/sessions/{sid}/voice-events", json={
        "version": 5, "generation": 2, "outcome": "false_trigger"}).json()
    assert noise["trace"][-1]["action"] == "vad_false_trigger"
    assert client.post(f"/sessions/{sid}/voice-events", json={
        "version": 6, "generation": 1, "outcome": "completed", "timings": {"otra": 1}}).status_code == 422
    assert len(client.get(f"/sessions/{sid}").json()["turns"]) == 3


def test_closing_the_stream_before_the_end_saves_nothing(client):
    sid = start(client)
    session = api.store().read(api.workspace("v" * 40), sid)
    stream = stream_turn(api.store, api.workspace("v" * 40), sid, session,
                         VoiceTurn(version=1, generation=1, text="¿Dónde ocurrió el incidente?"))
    assert json.loads(next(stream))["type"] == "sentence"
    stream.close()
    assert client.get(f"/sessions/{sid}").json()["version"] == 1


class FakeStream:
    def __init__(self, lines):
        self.lines = lines
        self.closed = False
        self.sent = 0

    def raise_for_status(self):
        pass

    def iter_lines(self):
        for line in self.lines:
            self.sent += 1
            yield line


def remote(monkeypatch, lines):
    for name, value in {"ECH_API_KEY": "k", "ECH_API_URL": "http://unit.invalid", "ECH_MODEL": "m"}.items():
        monkeypatch.setenv(name, value)
    fake = FakeStream(lines)
    requests = []

    @contextmanager
    def stream(method, url, *, headers, json, timeout):
        requests.append(json)
        try:
            yield fake
        finally:
            fake.closed = True
    monkeypatch.setattr(httpx, "stream", stream)
    return fake, requests


def chunk(text):
    return "data: " + json.dumps({"choices": [{"delta": {"content": text}}]})


def test_remote_reply_streams_sentences_and_cancels(monkeypatch):
    lines = [chunk("Vi un "), chunk("choque. Estoy en "), chunk("el kiosco."),
             "data: " + json.dumps({"choices": [], "usage": {"total_tokens": 30}}), "data: [DONE]"]
    fake, requests = remote(monkeypatch, lines)
    trace = []
    witness = catalog()["kiosco"].witness
    parts = list(Agents("remote", trace).reply_stream(witness, [Turn(role="caller", text="Hola")], "¿Qué pasó?"))
    assert parts == ["Vi un choque.", "Estoy en el kiosco."]
    assert requests[0]["stream"] is True and "ficha" in requests[0]["messages"][1]["content"]
    assert trace[-1].status == "ok" and trace[-1].tokens == 30 and trace[-1].detail.startswith("first_token_ms=")

    fake, _ = remote(monkeypatch, lines)
    trace = []
    generator = Agents("remote", trace).reply_stream(witness, [], "¿Qué pasó?")
    assert next(generator) == "Vi un choque."
    generator.close()
    assert fake.closed and fake.sent < len(lines)
    assert trace[-1].status == "cancelled"


def test_voice_page_is_served(client):
    page = client.get("/voice")
    assert page.status_code == 200 and "voice-turn" in page.text
