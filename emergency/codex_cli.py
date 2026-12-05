"""Non-interactive Codex provider for the synthetic copilot evaluation."""

import json
import os
import subprocess
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
from time import perf_counter

from .agents import ProviderError

DEFAULT_MODEL = "gpt-6.2-sol"


def model_name():
    return os.getenv("ECH_CODEX_MODEL", DEFAULT_MODEL)


def _usage(events):
    for raw in reversed(events.splitlines()):
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        if isinstance(item, dict) and item.get("type") == "turn.completed":
            usage = item.get("usage") or {}
            input_tokens, output_tokens = usage.get("input_tokens"), usage.get("output_tokens")
            if type(input_tokens) is int and type(output_tokens) is int:
                return {"usage": {"total_tokens": input_tokens + output_tokens}}
    return {}


def step(agents, messages, specs):
    """Return one proposal through the same contract as the HTTP provider."""
    executable = which(os.getenv("ECH_CODEX_BIN", "codex"))
    if not executable:
        raise ProviderError("No se encontró la CLI de Codex. Instalá la CLI e iniciá sesión.")
    try:
        timeout = float(os.getenv("ECH_CODEX_TIMEOUT_SECONDS", "45"))
        if not 0 < timeout <= 180:
            raise ValueError
    except ValueError as exc:
        raise ProviderError("ECH_CODEX_TIMEOUT_SECONDS debe ser mayor a 0 y menor o igual a 180.") from exc
    names = [spec["function"]["name"] for spec in specs]
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["tool", "arguments_json"],
        "properties": {
            "tool": {"type": "string", "enum": names},
            "arguments_json": {"type": "string", "description": "Objeto JSON con los argumentos de la herramienta."},
        },
    }
    prompt = (
        "Es un caso ficticio de evaluación. No uses shell, archivos, red ni herramientas de Codex. "
        "Elegí una sola propuesta según las instrucciones y el contexto. El harness ejecutará la herramienta. "
        "El campo arguments_json debe contener un objeto JSON serializado, o {} si la herramienta no usa argumentos.\n"
        + json.dumps({"herramientas": specs, "contexto": messages}, ensure_ascii=False)
    )
    env = {key: value for key, value in os.environ.items() if key.upper() not in
           {"CODEX_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL"}}
    started = perf_counter()
    data = {}
    try:
        with TemporaryDirectory(prefix="ech-codex-") as directory:
            root = Path(directory)
            contract, output = root / "schema.json", root / "response.json"
            contract.write_text(json.dumps(schema), encoding="utf-8")
            result = subprocess.run(
                [executable, "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral",
                 "--sandbox", "read-only", "--skip-git-repo-check", "--json", "--model", model_name(),
                 "-c", 'model_reasoning_effort="low"', "--output-schema", str(contract), "--output-last-message", str(output), "-"],
                cwd=root, env=env, input=prompt, capture_output=True, encoding="utf-8",
                errors="replace", timeout=timeout, check=True,
            )
            data = _usage(result.stdout)
            if not output.is_file():
                raise ValueError("salida ausente")
            value = json.loads(output.read_text(encoding="utf-8"))
            if not isinstance(value, dict) or set(value) != {"tool", "arguments_json"}:
                raise ValueError("forma")
            name = value["tool"]
            arguments = json.loads(value["arguments_json"])
            if not isinstance(name, str) or not isinstance(arguments, dict):
                raise ValueError("argumentos")
    except subprocess.TimeoutExpired as exc:
        agents.record("copilot", "copilot_step", "timeout", started, data)
        raise ProviderError("Codex superó el plazo de la invocación.") from exc
    except subprocess.CalledProcessError as exc:
        agents.record("copilot", "copilot_step", "provider_error", started, data)
        raise ProviderError("Codex terminó con un error. Revisá la sesión y el cupo de la CLI.") from exc
    except OSError as exc:
        agents.record("copilot", "copilot_step", "provider_error", started, data)
        raise ProviderError("No se pudo iniciar Codex o leer su salida.") from exc
    except (ValueError, TypeError):
        agents.record("copilot", "copilot_step", "invalid_output", started, data)
        return None, {}, None, None
    agents.record("copilot", "copilot_step", "ok", started, data)
    return name, arguments, None, None
