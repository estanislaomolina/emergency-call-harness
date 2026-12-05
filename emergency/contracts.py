from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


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


class Sign(str, Enum):
    """Signs of the phone-adapted START check that a witness can report."""
    walks = "walks"
    breathes = "breathes"
    responds = "responds"


SIGN_LABELS = {Sign.walks: "Camina", Sign.breathes: "Respira", Sign.responds: "Responde cuando le hablan"}


class Turn(Model):
    role: Literal["caller", "operator", "unknown"]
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
    segment_id: int | None = None
    segment_revision: int | None = None


class Trace(Model):
    role: str
    action: str
    status: str
    field: FieldName | None = None
    detail: str = ""
    elapsed_ms: float | None = None
    tokens: int | None = None
    estimated_usd: float | None = None


class Segment(Model):
    id: int = Field(ge=1)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0, le=120_000)
    text: str = Field(min_length=1, max_length=1400, pattern=r"\S")
    speaker: Literal["caller", "operator", "unknown"] = "unknown"
    revision: int = Field(1, ge=1)

    @model_validator(mode="after")
    def valid_span(self):
        if self.end_ms <= self.start_ms:
            raise ValueError("El final debe ser posterior al inicio.")
        return self


class Session(Model):
    scenario: str
    mode: Literal["guarded", "verified"]
    provider: Literal["offline", "remote"]
    version: int = 0
    card_version: int = 0  # session version of the last revision that changed the card
    turns: list[Turn] = Field(default_factory=list)
    card: dict[FieldName, Entry] = Field(default_factory=dict)
    trace: list[Trace] = Field(default_factory=list)
    question: str = ""
    audio_segments: list[Segment] = Field(default_factory=list)
    triage_signs: dict[Sign, Entry] = Field(default_factory=dict)
    triage_category: Entry | None = None  # set only by the operator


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
