import json

import httpx
import pytest

from emergency.agents import Agents, ProviderError
from emergency.contracts import Proposal, Turn


def setup_transport(monkeypatch, outputs, status=200):
    for key, value in {"ECH_API_URL":"http://unit.invalid", "ECH_API_KEY":"test", "ECH_MODEL":"test",
                       "ECH_OUTPUT_MODE":"json_schema",
                       "ECH_INPUT_USD_PER_M":"1", "ECH_OUTPUT_USD_PER_M":"2"}.items():
        monkeypatch.setenv(key, value)
    requests = []
    def respond(url, headers, json, timeout):
        requests.append(json)
        msg = {"content": outputs.pop(0)}
        return httpx.Response(status,request=httpx.Request("POST",url),
                              json={"choices":[{"message":msg}],"usage":{"total_tokens":10,"prompt_tokens":7,"completion_tokens":3}})
    monkeypatch.setattr(httpx, "post", respond)
    return requests


def test_retry_preserves_usage_and_schema(monkeypatch):
    requests = setup_transport(monkeypatch, ["{}", '{"proposals":[]}'])
    trace = []
    result = Agents("remote",trace).extract([Turn(role="caller",text="Hola")])
    assert result == [] and len(requests) == 2
    assert [t.status for t in trace] == ["invalid_output","ok"]
    assert sum(t.tokens for t in trace) == 20
    assert sum(t.estimated_usd for t in trace) == pytest.approx(26/1_000_000)
    assert "response_format" in requests[0] and "tools" not in requests[0]


def test_semantic_agent_does_not_see_answer_key(monkeypatch):
    requests = setup_transport(monkeypatch, ['{"supported":false}'])
    proposal=Proposal(field="incident_place",value="kiosco",quote="en el kiosco",turn=1)
    assert not Agents("remote",[]).verify([Turn(role="caller",text="Estoy en el kiosco")],proposal)
    payload=json.loads(requests[0]["messages"][1]["content"])
    assert set(payload) == {"dialogo","propuesta"}


def test_rate_limit_aborts_without_extra_call(monkeypatch):
    requests = setup_transport(monkeypatch, ["{}"],status=429)
    with pytest.raises(ProviderError):
        Agents("remote",[]).extract([Turn(role="caller",text="Hola")])
    assert len(requests) == 1
