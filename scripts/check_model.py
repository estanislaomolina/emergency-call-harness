"""Check that the configured model server works with every role of the harness.

Uses ECH_API_URL, ECH_MODEL, ECH_API_KEY and ECH_OUTPUT_MODE. Sends only fictitious scenario data.
"""
import os
import sys
from time import perf_counter

from emergency import copilot
from emergency.agents import Agents, ProviderError
from emergency.contracts import Entry, Proposal, Session, Turn
from emergency.scenarios import catalog


def step(label, action):
    started = perf_counter()
    try:
        result = action()
    except ProviderError as exc:
        print(f"FALLA  {label}: {exc}")
        return False
    print(f"OK     {label} · {perf_counter() - started:.1f} s · {result}")
    return True


def main():
    missing = [name for name in ("ECH_API_URL", "ECH_MODEL", "ECH_API_KEY") if not os.getenv(name)]
    if missing:
        raise SystemExit(f"Faltan variables: {', '.join(missing)}. Ver docs/lab-gpu.md.")
    print(f"Servidor {os.environ['ECH_API_URL']} · modelo {os.environ['ECH_MODEL']} · "
          f"modo {os.getenv('ECH_OUTPUT_MODE', 'tools')}")
    witness = catalog()["kiosco"].witness
    turns = [Turn(role="caller", text=witness.opening)]
    trace = []
    agents = Agents("remote", trace)
    results = [
        step("testigo", lambda: agents.reply(witness, turns, "¿Dónde ocurrió el incidente?")[:60]),
        step("testigo en streaming", lambda: list(agents.reply_stream(witness, turns, "¿Cuántos vehículos ves?"))),
        step("extractor", lambda: [(p.field.value, p.value) for p in agents.extract(turns)]),
        step("verificador", lambda: agents.verify(turns, Proposal(field="caller_place", value="el kiosco de Los Tilos y Las Acacias",
                                                                  turn=1, quote="Estoy en el kiosco de Los Tilos y Las Acacias"))),
    ]
    session = Session(scenario="kiosco", provider="remote", mode="guarded",
                      card={"incident": Entry(value="choque", source="extractor", turn=1, quote="Vi un choque")})

    def run_copilot():
        updated, runner = copilot.run(session, copilot.Context(tools=("load_skill", "list_units", "suggest_question")))
        calls = [(t.action, t.status) for t in updated.trace if t.role == "copilot"]
        if not runner.question:
            raise ProviderError(f"El copiloto no terminó con una pregunta: {calls}")
        return f"{calls} · «{runner.question}»"
    results.append(step("copiloto con herramientas", run_copilot))
    tokens = sum(t.tokens or 0 for t in trace)
    print(f"Tokens informados por el servidor en las llamadas de rol: {tokens or 'sin dato'}")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
