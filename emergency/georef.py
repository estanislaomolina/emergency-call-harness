"""Read-only lookups against Georef, limited to a whitelist of public test addresses.

The location written in the card is normalized and matched against the whitelist. Only the
whitelisted query is sent to the external service: never the text of the call.
"""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Literal

import httpx
from pydantic import Field

from .contracts import Model

ENDPOINT = "https://apis.datos.gob.ar/georef/api/v2.0/direcciones"
PLACES_PATH = Path(__file__).parent / "data" / "georef_places.json"
STREET_TYPES = {"calle", "av", "avda", "avenida", "pje", "pasaje", "bv", "boulevard", "bulevar"}


class Query(Model):
    direccion: str = Field(min_length=1, max_length=120)
    provincia: str | None = None
    departamento: str | None = None
    localidad: str | None = None


class Place(Model):
    id: str
    scenario: str | None
    aliases: list[str] = Field(min_length=1)
    query: Query
    note: str = ""


class Candidate(Model):
    label: str = Field(min_length=1, max_length=250)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    street_match: bool = True


class Lookup(Model):
    place: str
    status: Literal["none", "single", "ambiguous"]
    reasons: list[str]
    candidates: list[Candidate]


def plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", (text or "").casefold())
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", folded))


def street_name(text: str) -> str:
    words = plain(re.sub(r"\s+\d+\s*$", "", text)).split()
    while words and words[0] in STREET_TYPES:
        words = words[1:]
    return " ".join(words)


@lru_cache
def places() -> dict[str, Place]:
    records = [Place.model_validate(item) for item in json.loads(PLACES_PATH.read_text(encoding="utf-8"))]
    by_id = {place.id: place for place in records}
    if len(by_id) != len(records):
        raise ValueError("ID repetido en las direcciones de prueba")
    return by_id


def match(value: str | None) -> Place | None:
    """Find the whitelisted address mentioned in a card value. Longest alias wins."""
    text = f" {plain(value or '')} "
    found = [(len(alias), place) for place in places().values() for alias in place.aliases
             if f" {plain(alias)} " in text]
    return max(found, key=lambda pair: pair[0])[1] if found else None


RECORDED = Path(__file__).parent / "data" / "georef_recorded"


def params_for(place: Place) -> dict:
    return {key: value for key, value in place.query.model_dump().items() if value}


def search(place_id: str) -> Lookup:
    place = places()[place_id]
    response = httpx.get(ENDPOINT, params={**params_for(place), "max": 5}, timeout=8)
    response.raise_for_status()
    return parse(place, response.json())


def recorded(place_id: str) -> Lookup:
    """Replay a stored Georef answer, for reproducible evaluations without network access."""
    path = RECORDED / f"{place_id}.json"
    if not path.exists():
        raise KeyError(place_id)
    return parse(places()[place_id], json.loads(path.read_text(encoding="utf-8")))


def parse(place: Place, payload: dict) -> Lookup:
    directions = payload["direcciones"]
    if not isinstance(directions, list):
        raise ValueError("Respuesta geográfica inesperada")
    expected = street_name(place.query.direccion)
    candidates = []
    for row in directions[:5]:
        location = row.get("ubicacion") or {}
        street = (row.get("calle") or {}).get("nombre") or row["nomenclatura"].split(",")[0]
        candidates.append(Candidate(label=row["nomenclatura"], latitude=location.get("lat"),
                                    longitude=location.get("lon"),
                                    street_match=street_name(street) == expected))
    return classify(place, candidates)


def classify(place: Place, candidates: list[Candidate]) -> Lookup:
    reasons = []
    exact = [candidate for candidate in candidates if candidate.street_match]
    if not candidates:
        reasons.append("sin_candidatos")
    if candidates and not exact:
        reasons.append("nombre_distinto")
    if len(exact) > 1:
        reasons.append("varios_lugares")
    if exact and len(candidates) > len(exact):
        reasons.append("nombres_parecidos")
    if not (place.query.provincia or place.query.departamento or place.query.localidad):
        reasons.append("sin_localidad")
    status = "none" if not candidates else "single" if len(exact) == 1 and len(candidates) == 1 else "ambiguous"
    return Lookup(place=place.id, status=status, reasons=reasons, candidates=candidates)
