from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FieldName(str, Enum):
    incident = "incident"
    caller_place = "caller_place"
    incident_place = "incident_place"
    vehicles = "vehicles"
    people_affected = "people_affected"


LABELS = {
    FieldName.incident: "Tipo de incidente",
    FieldName.caller_place: "Ubicación del llamante",
    FieldName.incident_place: "Ubicación del incidente",
    FieldName.vehicles: "Vehículos reportados",
    FieldName.people_affected: "Personas afectadas",
}


class Turn(Model):
    role: Literal["caller", "operator"]
    text: str = Field(min_length=1, max_length=1400)


class Proposal(Model):
    field: FieldName
    value: str | None = Field(max_length=250)
    turn: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=1400)

    @field_validator("value", "quote")
    @classmethod
    def nonblank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("El texto está vacío")
        return value


class Entry(Model):
    value: str | None
    source: Literal["extractor", "operator"]
    turn: int | None = None
    quote: str | None = None


class Trace(Model):
    role: str
    action: str
    status: str
    field: FieldName | None = None
    detail: str = ""
    elapsed_ms: float | None = None
    tokens: int | None = None
    estimated_usd: float | None = None


class Session(Model):
    scenario: str
    mode: Literal["guarded", "verified"]
    provider: Literal["offline", "remote"]
    version: int = 0
    turns: list[Turn] = Field(default_factory=list)
    card: dict[FieldName, Entry] = Field(default_factory=dict)
    trace: list[Trace] = Field(default_factory=list)
    question: str = ""


class Fact(Model):
    topics: list[str]
    answer: str


class Witness(Model):
    opening: str
    facts: list[Fact]


class Step(Model):
    question: str | None = None
    reply: str
    expected: dict[FieldName, str | None]


class Scenario(Model):
    id: str
    title: str
    witness: Witness
    steps: list[Step]
