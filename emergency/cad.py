"""Persisted dispatch exercises. Plan suggestions never reserve resources."""

from contextlib import closing
from typing import Literal
from uuid import uuid4

from .contracts import FieldName, Session
from .storage import Conflict

UnitKind = Literal["ambulancia", "bomberos", "patrulla"]
FLEET = {"AMB-01": "ambulancia", "BOM-01": "bomberos", "PAT-01": "patrulla"}
PLAN_FIELDS = "id, session_id, session_version, unit, location, status, created"


class Dispatch:
    def __init__(self, store):
        self.store = store
        with closing(store.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS geo_queries (
                    workspace TEXT, id TEXT, session_id TEXT, session_version INTEGER, place TEXT, candidates TEXT,
                    PRIMARY KEY (workspace, id)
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

    def save_query(self, key, sid, version, place, candidates):
        ident = str(uuid4())
        with closing(self.store.connect()) as db, db:
            db.execute("INSERT INTO geo_queries VALUES (?,?,?,?,?,?)",
                       (key, ident, sid, version, place, candidates))
        return ident

    def query(self, key, sid, ident):
        with closing(self.store.connect()) as db:
            return db.execute("SELECT session_version, candidates FROM geo_queries WHERE workspace=? AND id=? AND session_id=?",
                              (key, ident, sid)).fetchone()

    def read(self, key, sid):
        with closing(self.store.connect()) as db:
            db.row_factory = lambda cur, row: dict(zip([col[0] for col in cur.description], row))
            plans = db.execute(f"SELECT {PLAN_FIELDS} FROM dispatch_plans WHERE workspace=? AND session_id=? ORDER BY rowid DESC LIMIT 30",
                               (key, sid)).fetchall()
            active = db.execute("SELECT unit FROM dispatch_plans WHERE workspace=? AND status='approved'", (key,)).fetchall()
        busy = {row["unit"] for row in active}
        return {"plans": plans, "fleet": [{"id": unit, "kind": kind, "available": unit not in busy}
                                        for unit, kind in FLEET.items()]}

    def current(self, db, key, sid, expected):
        row = db.execute("SELECT snapshot FROM revisions WHERE workspace=? AND session_id=? ORDER BY version DESC LIMIT 1",
                         (key, sid)).fetchone()
        if not row:
            raise KeyError(sid)
        state = Session.model_validate_json(row[0])
        if state.version != expected:
            raise Conflict("La carta cambió. Consultá la última revisión.")
        location = state.card.get(FieldName.incident_place)
        if not location or location.source != "operator" or not location.value:
            raise Conflict("Confirmá primero el lugar del incidente.")
        return location.value

    def propose(self, key, sid, version, kind):
        with closing(self.store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            location = self.current(db, key, sid, version)
            busy = {row[0] for row in db.execute(
                "SELECT unit FROM dispatch_plans WHERE workspace=? AND status='approved'", (key,))}
            unit = next((unit for unit, category in FLEET.items() if category == kind and unit not in busy), None)
            if unit is None:
                raise Conflict("No hay una unidad ficticia disponible de ese tipo.")
            row = db.execute("""SELECT id FROM dispatch_plans WHERE workspace=? AND session_id=?
                             AND session_version=? AND unit=? AND status='proposed'""",
                             (key, sid, version, unit)).fetchone()
            if row:
                return row[0]
            ident = str(uuid4())
            db.execute("""INSERT INTO dispatch_plans
                       (workspace,id,session_id,session_version,unit,location,status)
                       VALUES (?,?,?,?,?,?,'proposed')""", (key, ident, sid, version, unit, location))
            return ident

    def transition(self, key, sid, ident, action):
        with closing(self.store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT session_version, unit, status FROM dispatch_plans WHERE workspace=? AND session_id=? AND id=?",
                             (key, sid, ident)).fetchone()
            if not row:
                raise KeyError(ident)
            version, unit, status = row
            before, after = {"approve": ("proposed", "approved"), "reject": ("proposed", "rejected"),
                             "release": ("approved", "released")}[action]
            if status == after:
                return after
            if status != before:
                raise Conflict("La transición no está disponible para este plan.")
            if action == "approve":
                self.current(db, key, sid, version)
                occupied = db.execute("""SELECT 1 FROM dispatch_plans WHERE workspace=? AND status='approved'
                                       AND (unit=? OR session_id=?)""", (key, unit, sid)).fetchone()
                if occupied:
                    raise Conflict("La unidad o el incidente ya tienen una asignación activa.")
            db.execute("UPDATE dispatch_plans SET status=? WHERE workspace=? AND id=?", (after, key, ident))
            return after
