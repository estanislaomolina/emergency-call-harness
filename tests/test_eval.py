import json

import httpx
import pytest

from emergency.agents import Agents, ProviderError
from emergency.contracts import Proposal, Session, Turn
from emergency.evaluate import run
from emergency.faults import fault_checks
from emergency.runtime import execute_proposal


def test_faults():
    results = fault_checks()
    assert len(results) == 6
    assert all(row["passed"] for row in results)


def test_replay():
    metrics = run(ids=["kiosco","dos-esquinas"])["metrics"]
    assert metrics["guarded"]["omissions"] > 0
    assert all(m["tokens"] == 0 for m in metrics.values())


def test_attribution():
    turns = [Turn(role="caller",text="Estoy en el kiosco."),Turn(role="operator",text="¿Fue en el 142?")]
    proposal = Proposal(field="incident_place",value="el kiosco",turn=1,quote="Estoy en el kiosco")
    for mode,expected in [("guarded",None),("verified","unsupported")]:
        state = Session(scenario="kiosco",mode=mode,provider="offline",turns=turns)
        agents = Agents("offline",[])
        assert execute_proposal(state,proposal,agents,mode,"extractor",0) == expected
        wrong = proposal.model_copy(update={"turn":2,"quote":"142"})
        assert execute_proposal(state,wrong,agents,mode,"extractor",0) == "missing_evidence"


def test_remote_adapter(monkeypatch):
    for name,val in {"ECH_API_KEY":"example","ECH_API_URL":"https://example.invalid","ECH_MODEL":"example"}.items():
        monkeypatch.setenv(name,val)
    calls = []
    def transport(url, *, headers, json, timeout):
        calls.append(json)
        tool = {"function":{"name":"submit_extractor","arguments":'{"proposals":[]}'}}
        return httpx.Response(200,request=httpx.Request("POST",url),
                              json={"choices":[{"message":{"tool_calls":[tool]}}],"usage":{"total_tokens":15}})
    monkeypatch.setattr(httpx,"post",transport)
    trace = []
    assert Agents("remote",trace).extract([Turn(role="caller",text="Hola")]) == []
    assert json.loads(calls[0]["messages"][1]["content"]) == [{"role":"caller","text":"Hola"}]
    assert trace[0].tokens == 15 and trace[0].estimated_usd is None
