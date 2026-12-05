import json
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from .contracts import Session


class Conflict(Exception):
    pass


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS revisions (
                workspace TEXT NOT NULL, session_id TEXT NOT NULL, version INTEGER NOT NULL,
                snapshot TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (workspace, session_id, version))""")

    def connect(self):
        return sqlite3.connect(self.path, timeout=5)

    def save(self, workspace, session_id, expected, session):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("SELECT MAX(version) FROM revisions WHERE workspace=? AND session_id=?",
                                 (workspace, session_id)).fetchone()[0] or 0
            if version != expected:
                raise Conflict
            previous = db.execute("SELECT snapshot FROM revisions WHERE workspace=? AND session_id=? AND version=?",
                                  (workspace, session_id, version)).fetchone()
            card_version = version + 1
            if previous:
                before = Session.model_validate_json(previous[0])
                if before.card == session.card:
                    card_version = before.card_version
            updated = session.model_copy(update={"version": version+1, "card_version": card_version})
            db.execute("INSERT INTO revisions (workspace, session_id, version, snapshot) VALUES (?,?,?,?)",
                       (workspace, session_id, updated.version, updated.model_dump_json()))
        return updated

    def create(self, workspace, session):
        session_id = str(uuid4())
        return session_id, self.save(workspace, session_id, 0, session)

    def read(self, workspace, session_id, version=None):
        query = "SELECT snapshot FROM revisions WHERE workspace=? AND session_id=?"
        params = [workspace, session_id]
        if version is not None:
            query += " AND version=?"
            params.append(version)
        with closing(self.connect()) as db:
            row = db.execute(query + " ORDER BY version DESC LIMIT 1", params).fetchone()
        if not row:
            raise KeyError(session_id)
        return Session.model_validate_json(row[0])

    def recent(self, workspace):
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT session_id, max(version), max(created) FROM revisions
                              WHERE workspace=? GROUP BY session_id ORDER BY max(rowid) DESC LIMIT 50""", (workspace,))
            return [{"id": sid, "version": rev, "updated": stamp} for sid, rev, stamp in rows]
