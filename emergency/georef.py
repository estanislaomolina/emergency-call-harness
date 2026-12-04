"""Read-only lookups against a catalog of public demonstration addresses."""

import httpx
from pydantic import Field

from .contracts import Model

ENDPOINT = "https://apis.datos.gob.ar/georef/api/v2.0/direcciones"
PLACES = {
    "cordoba": {"direccion": "Av. Santa Fe 260", "departamento": "capital", "provincia": "cordoba"},
    "rosario": {"direccion": "Buenos Aires 711", "departamento": "rosario", "provincia": "santa fe"},
}


class Candidate(Model):
    label: str = Field(min_length=1, max_length=250)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


def search(place: str) -> list[Candidate]:
    response = httpx.get(ENDPOINT, params={**PLACES[place], "max": 5}, timeout=8)
    response.raise_for_status()
    directions = response.json()["direcciones"]
    if not isinstance(directions, list):
        raise ValueError("Respuesta geográfica inesperada")
    candidates = []
    for row in directions[:5]:
        location = row.get("ubicacion") or {}
        candidates.append(Candidate(label=row["nomenclatura"], latitude=location.get("lat"),
                                    longitude=location.get("lon")))
    return candidates
