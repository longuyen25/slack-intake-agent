"""Append-only event log. There is no update or delete method, and the database refuses both."""
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  stream TEXT NOT NULL,            -- a conversation or a ticket
  seq INTEGER NOT NULL,            -- position within the stream
  kind TEXT NOT NULL,
  at TEXT NOT NULL,
  actor TEXT NOT NULL,
  payload TEXT NOT NULL,
  source_id TEXT UNIQUE,           -- identity of the chat message, so a redelivery is recognised
  UNIQUE (stream, seq)
);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
  BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
  BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
-- INSERT OR REPLACE would delete the old row without firing the trigger above.
CREATE TRIGGER IF NOT EXISTS events_no_replace BEFORE INSERT ON events
  WHEN EXISTS (SELECT 1 FROM events WHERE id = NEW.id OR source_id = NEW.source_id
               OR (stream = NEW.stream AND seq = NEW.seq))
  BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
"""


class Duplicate(Exception):
    """This chat message was already handled."""


class Conflict(Exception):
    """Someone else appended to this stream first. Re-read and try again."""


@dataclass(frozen=True)
class Event:
    id: int
    stream: str
    seq: int
    kind: str
    at: datetime
    actor: str
    payload: dict


class Store:
    def __init__(self, path: str):
        self.path = str(path)
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            yield db
        finally:
            db.close()

    def events(self, stream: str | None = None, prefix: str = "") -> list[Event]:
        where, args = ("stream = ?", (stream,)) if stream else ("substr(stream, 1, ?) = ?", (len(prefix), prefix))
        with self._connect() as db:
            rows = db.execute("SELECT id, stream, seq, kind, at, actor, payload FROM events "
                              f"WHERE {where} ORDER BY id", args).fetchall()
        return [Event(*r[:4], datetime.fromisoformat(r[4]), r[5], json.loads(r[6])) for r in rows]

    def seen(self, source_id: str) -> bool:
        with self._connect() as db:
            return db.execute("SELECT 1 FROM events WHERE source_id = ?", (source_id,)).fetchone() is not None

    @contextmanager
    def transaction(self):
        """Everything appended inside is saved together or not at all."""
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield Writer(db)
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")


class Writer:
    def __init__(self, db: sqlite3.Connection):
        self._db = db

    def append(self, stream: str, kind: str, at: datetime, actor: str, payload: dict,
               source_id: str | None = None, expected_seq: int | None = None) -> None:
        if source_id and self._db.execute("SELECT 1 FROM events WHERE source_id = ?", (source_id,)).fetchone():
            raise Duplicate(source_id)
        last = self._db.execute("SELECT COALESCE(MAX(seq), 0) FROM events WHERE stream = ?", (stream,)).fetchone()[0]
        if expected_seq is not None and last != expected_seq:
            raise Conflict(stream)
        self._db.execute(
            "INSERT INTO events (stream, seq, kind, at, actor, payload, source_id) VALUES (?,?,?,?,?,?,?)",
            (stream, last + 1, kind, at.isoformat(), actor, json.dumps(payload), source_id))

    def next_ticket_id(self) -> str:
        filed = self._db.execute("SELECT COUNT(*) FROM events WHERE kind = 'ticket_filed'").fetchone()[0]
        return f"T-{filed + 1}"
