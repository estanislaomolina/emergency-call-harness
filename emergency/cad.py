"""Persisted dispatch exercises over a fictitious fleet. Plan suggestions never reserve resources."""

import json
from contextlib import closing
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import Field

from .contracts import FieldName, Model, Session
from .storage import Conflict

UnitKind = Literal["ambulancia", "bomberos", "patrulla"]
UnitStatus = Literal["libre", "asignada", "fuera_de_servicio"]
FLEET_PATH = Path(__file__).parent / "data" / "fleet.json"
PLAN_FIELDS = "id, session_id, session_version, card_version, unit, location, status, proposer, justification, created"
MIGRATIONS = {
    "geo_queries": {"card_version": "INTEGER"},
    "dispatch_plans": {"card_version": "INTEGER", "proposer": "TEXT DEFAULT 'operator'", "justification": "TEXT DEFAULT ''"},
}


class Unit(Model):
    id: str = Field(pattern=r"^[A-Z]{3}-\d{2}$")
    kind: UnitKind
    base: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    status: Literal["libre", "fuera_de_servicio"]


@lru_cache
def fleet() -> dict[str, Unit]:
    units = [Unit.model_validate(item) for item in json.loads(FLEET_PATH.read_text(encoding="utf-8"))["units"]]
    by_id = {unit.id: unit for unit in units}
    if len(by_id) != len(units):
        raise ValueError("Unidad repetida en la flota")
    return by_id


def distance_km(unit: Unit, latitude: float | None, longitude: float | None) -> float | None:
    """Great-circle distance between a unit's base and a location. None without coordinates."""
    if latitude is None or longitude is None:
        return None
    lat1, lon1, lat2, lon2 = map(radians, (unit.latitude, unit.longitude, latitude, longitude))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return round(2 * 6371 * asin(sqrt(h)), 1)


class Dispatch:
    def __init__(self, store):
        self.store = store
        with closing(store.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS geo_queries (
                    workspace TEXT, id TEXT, session_id TEXT, session_version INTEGER, place TEXT, candidates TEXT,
                    PRIMARY KEY (workspace, id)
                );
                CREATE TABLE IF NOT EXISTS confirmed_places (
                    workspace TEXT NOT NULL, session_id TEXT NOT NULL, session_version INTEGER NOT NULL,
                    label TEXT NOT NULL, latitude REAL, longitude REAL,
                    PRIMARY KEY (workspace, session_id, session_version)
                );
                CREATE TABLE IF NOT EXISTS dispatch_plans (
                    workspace TEXT NOT NULL, id TEXT NOT NULL, session_id TEXT NOT NULL,
                    session_version INTEGER NOT NULL, unit TEXT NOT NULL, location TEXT NOT NULL,
                    status TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (workspace, id)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS dispatch_one_active_unit
                    ON dispatch_plans (workspace, unit) WHERE status='approved';
                CREATE UNIQUE INDEX IF NOT EXISTS dispatch_one_active_incident
                    ON dispatch_plans (workspace, session_id) WHERE status='approved';
            """)
            for table, columns in MIGRATIONS.items():
                present = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
                for column, kind in columns.items():
                    if column not in present:
                        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
            db.commit()

    def save_query(self, key, sid, version, card_version, place, candidates):
        ident = str(uuid4())
        with closing(self.store.connect()) as db, db:
            db.execute("""INSERT INTO geo_queries (workspace, id, session_id, session_version, card_version, place, candidates)
                       VALUES (?,?,?,?,?,?,?)""", (key, ident, sid, version, card_version, place, candidates))
        return ident

    def query(self, key, sid, ident):
        """(card_version, candidates) of a stored Georef query."""
        with closing(self.store.connect()) as db:
            return db.execute("SELECT card_version, candidates FROM geo_queries WHERE workspace=? AND id=? AND session_id=?",
                              (key, ident, sid)).fetchone()

    def latest_query(self, key, sid, card_version):
        with closing(self.store.connect()) as db:
            row = db.execute("""SELECT id, place, candidates FROM geo_queries WHERE workspace=? AND session_id=?
                             AND card_version=? ORDER BY rowid DESC LIMIT 1""", (key, sid, card_version)).fetchone()
        return {"id": row[0], "place": row[1], "candidates": json.loads(row[2])} if row else None

    def save_confirmed(self, key, sid, version, label, latitude, longitude):
        with closing(self.store.connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO confirmed_places VALUES (?,?,?,?,?,?)",
                       (key, sid, version, label, latitude, longitude))

    def coordinates(self, db, key, sid, label):
        """Coordinates of the latest Georef confirmation, if it still names the card's location."""
        row = db.execute("""SELECT label, latitude, longitude FROM confirmed_places
                         WHERE workspace=? AND session_id=? ORDER BY session_version DESC LIMIT 1""",
                         (key, sid)).fetchone()
        if row and row[0] == label:
            return row[1], row[2]
        return None, None

    def busy(self, db, key):
        return {row[0] for row in db.execute(
            "SELECT unit FROM dispatch_plans WHERE workspace=? AND status='approved'", (key,))}

    def units(self, db, key, kind=None, status=None, latitude=None, longitude=None):
        """Typed fleet query: units with their current status and distance to a location."""
        busy = self.busy(db, key)
        rows = []
        for unit in fleet().values():
            state = "fuera_de_servicio" if unit.status == "fuera_de_servicio" else (
                "asignada" if unit.id in busy else "libre")
            if (kind and unit.kind != kind) or (status and state != status):
                continue
            rows.append({"id": unit.id, "kind": unit.kind, "base": unit.base, "status": state,
                         "available": state == "libre", "distance_km": distance_km(unit, latitude, longitude)})
        return sorted(rows, key=lambda row: (row["distance_km"] is None, row["distance_km"] or 0, row["id"]))

    def list_units(self, key, kind=None, status=None, sid=None):
        with closing(self.store.connect()) as db:
            latitude = longitude = None
            if sid:
                location = self.location(db, key, sid)
                if location:
                    latitude, longitude = self.coordinates(db, key, sid, location)
            return self.units(db, key, kind, status, latitude, longitude)

    def location(self, db, key, sid):
        row = db.execute("SELECT snapshot FROM revisions WHERE workspace=? AND session_id=? ORDER BY version DESC LIMIT 1",
                         (key, sid)).fetchone()
        if not row:
            return None
        entry = Session.model_validate_json(row[0]).card.get(FieldName.incident_place)
        return entry.value if entry and entry.source == "operator" and entry.value else None

    def read(self, key, sid):
        with closing(self.store.connect()) as db:
            db.row_factory = lambda cur, row: dict(zip([col[0] for col in cur.description], row))
            plans = db.execute(f"SELECT {PLAN_FIELDS} FROM dispatch_plans WHERE workspace=? AND session_id=? ORDER BY rowid DESC LIMIT 30",
                               (key, sid)).fetchall()
            snapshot = db.execute("SELECT snapshot FROM revisions WHERE workspace=? AND session_id=? ORDER BY version DESC LIMIT 1",
                                  (key, sid)).fetchone()
        card_version = Session.model_validate_json(snapshot["snapshot"]).card_version if snapshot else None
        return {"plans": plans, "fleet": self.list_units(key, sid=sid), "card_version": card_version,
                "georef": self.latest_query(key, sid, card_version) if snapshot else None}

    def current(self, db, key, sid, expected=None, card_version=None):
        """Latest state. Raises Conflict if the session or its card moved, or the location is unconfirmed."""
        row = db.execute("SELECT snapshot FROM revisions WHERE workspace=? AND session_id=? ORDER BY version DESC LIMIT 1",
                         (key, sid)).fetchone()
        if not row:
            raise KeyError(sid)
        state = Session.model_validate_json(row[0])
        if expected is not None and state.version != expected:
            raise Conflict("Hay una revisión posterior. Actualizá antes de proponer.")
        if card_version is not None and state.card_version != card_version:
            raise Conflict("La carta cambió. Consultá la última revisión.")
        location = state.card.get(FieldName.incident_place)
        if not location or location.source != "operator" or not location.value:
            raise Conflict("Confirmá primero el lugar del incidente.")
        return state, location.value

    def propose(self, key, sid, version, kind=None, unit=None, proposer="operator", justification=""):
        """Suggest a unit: the given one, or the nearest free unit of the kind. Nothing is reserved."""
        with closing(self.store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state, location = self.current(db, key, sid, version)
            latitude, longitude = self.coordinates(db, key, sid, location)
            free = self.units(db, key, kind, "libre", latitude, longitude)
            if unit is not None:
                if unit not in fleet():
                    raise Conflict("La unidad no existe en la flota del ejercicio.")
                if unit not in {row["id"] for row in free}:
                    raise Conflict("La unidad no está libre.")
            elif not free:
                raise Conflict("No hay una unidad ficticia disponible de ese tipo.")
            else:
                unit = free[0]["id"]
            row = db.execute("""SELECT id FROM dispatch_plans WHERE workspace=? AND session_id=?
                             AND card_version=? AND unit=? AND status='proposed'""",
                             (key, sid, state.card_version, unit)).fetchone()
            if row:
                return row[0]
            ident = str(uuid4())
            db.execute("""INSERT INTO dispatch_plans
                       (workspace,id,session_id,session_version,card_version,unit,location,status,proposer,justification)
                       VALUES (?,?,?,?,?,?,?,'proposed',?,?)""",
                       (key, ident, sid, version, state.card_version, unit, location, proposer, justification[:300]))
            return ident

    def transition(self, key, sid, ident, action):
        with closing(self.store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT card_version, unit, status FROM dispatch_plans WHERE workspace=? AND session_id=? AND id=?",
                             (key, sid, ident)).fetchone()
            if not row:
                raise KeyError(ident)
            card_version, unit, status = row
            before, after = {"approve": ("proposed", "approved"), "reject": ("proposed", "rejected"),
                             "release": ("approved", "released")}[action]
            if status == after:
                return after
            if status != before:
                raise Conflict("La transición no está disponible para este plan.")
            if action == "approve":
                self.current(db, key, sid, card_version=card_version)
                if fleet()[unit].status == "fuera_de_servicio":
                    raise Conflict("La unidad está fuera de servicio.")
                occupied = db.execute("""SELECT 1 FROM dispatch_plans WHERE workspace=? AND status='approved'
                                       AND (unit=? OR session_id=?)""", (key, unit, sid)).fetchone()
                if occupied:
                    raise Conflict("La unidad o el incidente ya tienen una asignación activa.")
            db.execute("UPDATE dispatch_plans SET status=? WHERE workspace=? AND id=?", (after, key, ident))
            return after
