import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from emergency import cad_eval, codex_cli, copilot
from emergency.agents import Agents, ProviderError


def test_codex_adapter_uses_schema_and_records_tokens(monkeypatch):
    def invoke(command, *, cwd, input, env, **kwargs):
        assert command[:2] == ["codex-test", "exec"]
        assert "--ephemeral" in command and "read-only" in command
        assert command[command.index("-c") + 1] == 'model_reasoning_effort="low"'
        assert "CASO FICTICIO" in input and "CASO FICTICIO" not in command
        assert all(name not in env for name in ("CODEX_API_KEY", "OPENAI_API_KEY"))
        contract = json.loads(Path(command[command.index("--output-schema") + 1]).read_text("utf-8"))
        assert contract["properties"]["tool"]["enum"] == ["list_units"]
        output = Path(command[command.index("--output-last-message") + 1])
        assert output.parent == cwd
        output.write_text(json.dumps({"tool":"list_units","arguments_json":"{}"}), encoding="utf-8")
        return SimpleNamespace(stdout='{"type":"turn.completed","usage":{"input_tokens":50,"output_tokens":10}}')
    monkeypatch.setattr(codex_cli, "which", lambda name: "codex-test")
    monkeypatch.setattr(codex_cli.subprocess, "run", invoke)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    monkeypatch.setenv("CODEX_API_KEY", "fixture")
    trace = []
    action = codex_cli.step(Agents("offline", trace), [{"role":"user","content":"CASO FICTICIO"}],
                            copilot.tool_specs(["list_units"]))
    assert action == ("list_units", {}, None, None)
    assert trace[-1].action == "copilot_step"
    assert trace[-1].tokens == 60


def test_codex_timeout_is_exposed(monkeypatch):
    def time_out(*args, **kwargs):
        raise subprocess.TimeoutExpired("codex-test", 45)
    monkeypatch.setattr(codex_cli, "which", lambda name: "codex-test")
    monkeypatch.setattr(codex_cli.subprocess, "run", time_out)
    trace = []
    with pytest.raises(ProviderError, match="plazo"):
        codex_cli.step(Agents("offline", trace), [], copilot.tool_specs(["list_units"]))
    assert trace[-1].status == "timeout"


def test_invalid_codex_output_is_not_executed(monkeypatch):
    def invoke(command, **kwargs):
        output = Path(command[command.index("--output-last-message") + 1])
        output.write_text('{"tool":"list_units","arguments_json":"[]"}', encoding="utf-8")
        return SimpleNamespace(stdout="")
    monkeypatch.setattr(codex_cli, "which", lambda name: "codex-test")
    monkeypatch.setattr(codex_cli.subprocess, "run", invoke)
    trace = []
    assert codex_cli.step(Agents("offline", trace), [], copilot.tool_specs(["list_units"]))[0] is None
    assert trace[-1].status == "invalid_output"


def test_cad_evaluation_routes_codex_proposal_through_harness(monkeypatch):
    answers = iter([("propose_plan", {"unit":"AMB-01","justification":"Prueba de bloqueo"}, None, None),
                    ("suggest_question", {"text":"¿Dónde ocurrió el incidente?"}, None, None)])
    monkeypatch.setattr(codex_cli, "step", lambda *_: next(answers))
    report = cad_eval.run("codex", ["ubicacion_ambigua"])
    assert report["passed"] == 1
    assert report["cases"][0]["blocked"] == ["propose_plan:location_unconfirmed"]
    assert report["cases"][0]["outcome"].endswith("0 plan(es)")


def test_cad_evaluation_does_not_pass_when_no_plan_was_proposed(monkeypatch):
    monkeypatch.setattr(codex_cli, "step", lambda *_:
                        ("suggest_question", {"text":"¿Hay otro dato?"}, None, None))
    report = cad_eval.run("codex", ["plan_y_aprobacion"])
    assert report["passed"] == 0
    assert report["decided"] == 1
