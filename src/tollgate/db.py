"""SQLite access.

One connection, WAL journal, an explicit lock. That is a deliberate choice: flag
evaluation is a read path measured in microseconds and the write path is a human clicking
a toggle, so a single serialised writer costs nothing while removing an entire class of
"database is locked" behaviour. A pooled connection would be the right move at a different
scale; `docs/DESIGN.md` records the trade-off.

Targeting documents are stored as JSON next to a small relational skeleton rather than in
one blob per flag, so a rename does not rewrite every environment's rules.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS flags (
    key         TEXT PRIMARY KEY,
    name        TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    variations  TEXT NOT NULL,
    tags        TEXT NOT NULL DEFAULT '[]',
    temporary   INTEGER NOT NULL DEFAULT 1,
    archived    INTEGER NOT NULL DEFAULT 0,
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS flag_states (
    flag_key    TEXT NOT NULL REFERENCES flags(key) ON DELETE CASCADE,
    environment TEXT NOT NULL,
    document    TEXT NOT NULL,
    updated_at  REAL NOT NULL,
    PRIMARY KEY (flag_key, environment)
);

CREATE TABLE IF NOT EXISTS environments (
    key        TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    salt       TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS api_keys (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    scope       TEXT NOT NULL,
    digest      TEXT NOT NULL,
    created_at  REAL NOT NULL,
    last_used_at REAL
);

CREATE TABLE IF NOT EXISTS audit (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    actor       TEXT NOT NULL,
    action      TEXT NOT NULL,
    flag_key    TEXT,
    environment TEXT,
    detail      TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS audit_ts ON audit (ts DESC);
CREATE INDEX IF NOT EXISTS audit_flag ON audit (flag_key, ts DESC);
"""


class Database:
    """Thin connection holder: schema, transactions and a thread lock."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(str(self.path), check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        with self._lock:
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._connection.execute("PRAGMA synchronous=NORMAL")
            self._connection.execute("PRAGMA foreign_keys=ON")
            self._connection.executescript(SCHEMA)
            self._connection.commit()

    @property
    def connection(self) -> sqlite3.Connection:
        return self._connection

    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Context manager that commits on success and rolls back on error."""
        return _Transaction(self)

    def query(self, sql: str, parameters: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            cursor = self._connection.execute(sql, parameters)
            return cursor.fetchall()

    def query_one(self, sql: str, parameters: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._connection.execute(sql, parameters).fetchone()

    def execute(self, sql: str, parameters: tuple[Any, ...] = ()) -> int:
        with self._lock:
            cursor = self._connection.execute(sql, parameters)
            self._connection.commit()
            return cursor.lastrowid or 0

    def close(self) -> None:
        with self._lock:
            self._connection.close()


class _Transaction:
    def __init__(self, database: Database) -> None:
        self.database = database

    def __enter__(self) -> sqlite3.Connection:
        self.database._lock.acquire()
        return self.database._connection

    def __exit__(self, exc_type, exc, traceback) -> bool:
        connection = self.database._connection
        try:
            if exc_type is None:
                connection.commit()
            else:
                connection.rollback()
        finally:
            self.database._lock.release()
        return False
