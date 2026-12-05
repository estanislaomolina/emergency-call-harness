"""Annotated recordings for the audio evaluation. Labels never enter agent contexts."""

import json
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from .contracts import FieldName, Model

ANNOTATIONS_PATH = Path(__file__).parent / "data" / "audio_annotations.json"


def folded(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in plain if not unicodedata.combining(c))


class Expected(Model):
    value: str | None
    key_terms: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def terms_in_value(self):
        missing = [term for term in self.key_terms if folded(term) not in folded(self.value or "")]
        if missing:
            raise ValueError(f"Términos clave ausentes del valor: {missing}")
        return self


class AnnotatedTurn(Model):
    n: int = Field(ge=1)
    speaker: Literal["caller", "operator"]
    approx_start_ms: int | None = Field(default=None, ge=0)
    approx_end_ms: int | None = Field(default=None, gt=0)
    expected: dict[FieldName, Expected] | None = None
    flags: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def coherent(self):
        if (self.speaker == "caller") != (self.expected is not None):
            raise ValueError("Sólo las intervenciones del testigo llevan estado esperado.")
        if (self.approx_start_ms is None) != (self.approx_end_ms is None):
            raise ValueError("Inicio y fin aproximados van juntos.")
        if self.approx_start_ms is not None and self.approx_end_ms <= self.approx_start_ms:
            raise ValueError("El final debe ser posterior al inicio.")
        return self


class Quality(Model):
    bilingual: bool
    locatable: bool
    non_emergency: bool
    noise: bool | None = None
    overlap: bool | None = None
    cut: bool | None = None
    unintelligible: bool | None = None


class Recording(Model):
    id: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    duration_ms: int = Field(gt=0, le=120_000)
    language: dict[Literal["caller", "operator"], str]
    quality: Quality
    notes: str = ""
    turns: list[AnnotatedTurn] = Field(min_length=2)

    @model_validator(mode="after")
    def ordered(self):
        if [turn.n for turn in self.turns] != list(range(1, len(self.turns) + 1)):
            raise ValueError("Los turnos deben numerarse desde 1 sin huecos.")
        if any((turn.approx_end_ms or 0) > self.duration_ms for turn in self.turns):
            raise ValueError("Un turno termina después del audio.")
        return self


class Annotations(Model):
    dataset: str
    dataset_url: str
    license: str
    recording_type: str
    review_status: Literal["borrador", "revisado"]
    method: dict
    recordings: list[Recording]

    @model_validator(mode="after")
    def flags_documented(self):
        known = set(self.method.get("flags", {}))
        for recording in self.recordings:
            for turn in recording.turns:
                unknown = set(turn.flags) - known
                if unknown:
                    raise ValueError(f"{recording.id}: indicadores sin definir {sorted(unknown)}")
        return self


@lru_cache
def annotations() -> Annotations:
    return Annotations.model_validate_json(ANNOTATIONS_PATH.read_text(encoding="utf-8"))
