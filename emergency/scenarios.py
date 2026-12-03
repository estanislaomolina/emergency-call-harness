import json
from functools import lru_cache
from pathlib import Path

from .contracts import Scenario

SCENARIO_PATH = Path(__file__).parent / "data" / "scenarios.json"


@lru_cache
def catalog() -> dict[str, Scenario]:
    records = json.loads(SCENARIO_PATH.read_text(encoding="utf-8"))
    scenarios = [Scenario.model_validate(record) for record in records]
    by_id = {s.id: s for s in scenarios}
    if len(by_id) != len(scenarios):
        raise ValueError("ID repetido")
    for scenario in scenarios:
        if not scenario.steps or scenario.witness.opening != scenario.steps[0].reply:
            raise ValueError(f"Apertura incoherente: {scenario.id}")
    return by_id
