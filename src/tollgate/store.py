"""Persistence and the audit trail.

Reads are cached in-process and the whole cache is dropped on every write. Flags are
small and change rarely, so this turns the hot path (thousands of evaluations a second)
into a dictionary lookup while keeping one obvious rule: after a write, the next read sees
it. There is no second writer process, by design — see the single-writer note in
``db.py``.
"""

from __future__ import annotations

import json
import secrets
import time
from typing import Any, Iterable

from .db import Database
from .models import (
    DEFAULT_ENVIRONMENT,
    Flag,
    FlagState,
    ModelError,
    Variation,
)
from .validate import validate_flag, validate_key, validate_variations

DEFAULT_ENVIRONMENTS = (
    ("production", "Production"),
    ("staging", "Staging"),
    ("development", "Development"),
)


class StoreError(Exception):
    """Conflict or missing record."""


class Store:
    def __init__(self, database: Database) -> None:
        self.db = database
        self._cache: dict[str, Flag] = {}
        self._cache_version = 0
        self._ensure_environments()

    # -- environments -------------------------------------------------------
    def _ensure_environments(self) -> None:
        existing = {row["key"] for row in self.db.query("SELECT key FROM environments")}
        for order, (key, name) in enumerate(DEFAULT_ENVIRONMENTS):
            if key in existing:
                continue
            self.db.execute(
                "INSERT INTO environments (key, name, salt, sort_order) VALUES (?, ?, ?, ?)",
                (key, name, secrets.token_hex(8), order),
            )

    def environments(self) -> list[dict[str, Any]]:
        rows = self.db.query(
            "SELECT key, name, salt, sort_order FROM environments ORDER BY sort_order, key"
        )
        return [dict(row) for row in rows]

    def environment_keys(self) -> list[str]:
        return [item["key"] for item in self.environments()]

    def ensure_environment(self, key: str, name: str | None = None) -> dict[str, Any]:
        key = validate_key(key)
        row = self.db.query_one(
            "SELECT key, name, salt, sort_order FROM environments WHERE key = ?", (key,)
        )
        if row:
            return dict(row)
        order = len(self.environments())
        self.db.execute(
            "INSERT INTO environments (key, name, salt, sort_order) VALUES (?, ?, ?, ?)",
            (key, name or key.title(), secrets.token_hex(8), order),
        )
        return {"key": key, "name": name or key.title(), "salt": "", "sort_order": order}

    # -- flags --------------------------------------------------------------
    def _invalidate(self, key: str | None = None) -> None:
        self._cache_version += 1
        if key is None:
            self._cache.clear()
        else:
            self._cache.pop(key, None)

    def _flag_from_rows(self, row: Any, states: Iterable[Any]) -> Flag:
        flag = Flag(
            key=row["key"],
            name=row["name"],
            description=row["description"],
            variations=[Variation.from_dict(item) for item in json.loads(row["variations"])],
            tags=list(json.loads(row["tags"])),
            temporary=bool(row["temporary"]),
            archived=bool(row["archived"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
        for state_row in states:
            flag.states[state_row["environment"]] = FlagState.from_dict(
                json.loads(state_row["document"]), state_row["environment"]
            )
        return flag

    def get(self, key: str) -> Flag | None:
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        row = self.db.query_one("SELECT * FROM flags WHERE key = ?", (key,))
        if row is None:
            return None
        states = self.db.query("SELECT * FROM flag_states WHERE flag_key = ?", (key,))
        flag = self._flag_from_rows(row, states)
        self._cache[key] = flag
        return flag

    def list_flags(self, *, include_archived: bool = False) -> list[Flag]:
        sql = "SELECT * FROM flags"
        if not include_archived:
            sql += " WHERE archived = 0"
        sql += " ORDER BY key"
        rows = self.db.query(sql)
        states = self.db.query("SELECT * FROM flag_states")
        grouped: dict[str, list[Any]] = {}
        for state_row in states:
            grouped.setdefault(state_row["flag_key"], []).append(state_row)
        return [self._flag_from_rows(row, grouped.get(row["key"], [])) for row in rows]

    def create(self, flag: Flag, actor: str = "system") -> Flag:
        flag.key = validate_key(flag.key)
        validate_flag(flag)
        if self.db.query_one("SELECT 1 FROM flags WHERE key = ?", (flag.key,)):
            raise StoreError(f"flag '{flag.key}' already exists")
        now = time.time()
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO flags (key, name, description, variations, tags, temporary,"
                " archived, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    flag.key,
                    flag.name,
                    flag.description,
                    json.dumps([item.to_dict() for item in flag.variations]),
                    json.dumps(flag.tags),
                    int(flag.temporary),
                    int(flag.archived),
                    now,
                    now,
                ),
            )
            for environment in self.environment_keys():
                state = flag.states.get(environment) or FlagState(environment=environment)
                connection.execute(
                    "INSERT INTO flag_states (flag_key, environment, document, updated_at)"
                    " VALUES (?, ?, ?, ?)",
                    (flag.key, environment, json.dumps(state.to_dict()), now),
                )
        self._invalidate(flag.key)
        self.record(actor, "flag.created", flag.key, None, {"name": flag.name})
        created = self.get(flag.key)
        assert created is not None
        return created

    def update_meta(
        self,
        key: str,
        *,
        name: str | None = None,
        description: str | None = None,
        tags: list[str] | None = None,
        temporary: bool | None = None,
        variations: list[Variation] | None = None,
        actor: str = "system",
    ) -> Flag:
        flag = self.get(key)
        if flag is None:
            raise StoreError(f"flag '{key}' does not exist")
        if name is not None:
            flag.name = name.strip() or flag.name
        if description is not None:
            flag.description = description
        if tags is not None:
            flag.tags = [str(tag) for tag in tags if str(tag).strip()]
        if temporary is not None:
            flag.temporary = bool(temporary)
        if variations is not None:
            validate_variations(variations)
            flag.variations = variations
            for state in flag.states.values():
                limit = len(flag.variations)
                state.default_variation = min(state.default_variation, limit - 1)
                state.overrides = {
                    target: min(index, limit - 1) for target, index in state.overrides.items()
                }
        validate_flag(flag)
        now = time.time()
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE flags SET name = ?, description = ?, tags = ?, temporary = ?,"
                " variations = ?, updated_at = ? WHERE key = ?",
                (
                    flag.name,
                    flag.description,
                    json.dumps(flag.tags),
                    int(flag.temporary),
                    json.dumps([item.to_dict() for item in flag.variations]),
                    now,
                    key,
                ),
            )
            if variations is not None:
                for environment, state in flag.states.items():
                    connection.execute(
                        "UPDATE flag_states SET document = ?, updated_at = ?"
                        " WHERE flag_key = ? AND environment = ?",
                        (json.dumps(state.to_dict()), now, key, environment),
                    )
        self._invalidate(key)
        self.record(actor, "flag.updated", key, None, {"name": flag.name})
        updated = self.get(key)
        assert updated is not None
        return updated

    def set_state(self, key: str, state: FlagState, actor: str = "system") -> Flag:
        flag = self.get(key)
        if flag is None:
            raise StoreError(f"flag '{key}' does not exist")
        if state.environment not in self.environment_keys():
            raise ModelError(f"unknown environment '{state.environment}'")
        validate_flag(
            Flag(
                key=flag.key,
                name=flag.name,
                variations=flag.variations,
                states={state.environment: state},
            )
        )
        now = time.time()
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO flag_states (flag_key, environment, document, updated_at)"
                " VALUES (?, ?, ?, ?) ON CONFLICT(flag_key, environment)"
                " DO UPDATE SET document = excluded.document, updated_at = excluded.updated_at",
                (key, state.environment, json.dumps(state.to_dict()), now),
            )
            connection.execute(
                "UPDATE flags SET updated_at = ? WHERE key = ?", (now, key)
            )
        self._invalidate(key)
        self.record(
            actor,
            "flag.state.updated",
            key,
            state.environment,
            {
                "enabled": state.enabled,
                "rules": len(state.rules),
                "overrides": len(state.overrides),
            },
        )
        updated = self.get(key)
        assert updated is not None
        return updated

    def archive(self, key: str, archived: bool = True, actor: str = "system") -> Flag:
        flag = self.get(key)
        if flag is None:
            raise StoreError(f"flag '{key}' does not exist")
        self.db.execute(
            "UPDATE flags SET archived = ?, updated_at = ? WHERE key = ?",
            (int(archived), time.time(), key),
        )
        self._invalidate(key)
        self.record(actor, "flag.archived" if archived else "flag.restored", key)
        updated = self.get(key)
        assert updated is not None
        return updated

    def delete(self, key: str, actor: str = "system") -> None:
        if self.get(key) is None:
            raise StoreError(f"flag '{key}' does not exist")
        with self.db.transaction() as connection:
            connection.execute("DELETE FROM flag_states WHERE flag_key = ?", (key,))
            connection.execute("DELETE FROM flags WHERE key = ?", (key,))
        self._invalidate(key)
        self.record(actor, "flag.deleted", key)

    # -- audit --------------------------------------------------------------
    def record(
        self,
        actor: str,
        action: str,
        flag_key: str | None = None,
        environment: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        self.db.execute(
            "INSERT INTO audit (ts, actor, action, flag_key, environment, detail)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                time.time(),
                actor,
                action,
                flag_key,
                environment,
                json.dumps(detail or {}, separators=(",", ":")),
            ),
        )

    def audit_log(self, *, limit: int = 50, flag_key: str | None = None) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        if flag_key:
            rows = self.db.query(
                "SELECT * FROM audit WHERE flag_key = ? ORDER BY id DESC LIMIT ?",
                (flag_key, limit),
            )
        else:
            rows = self.db.query("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))
        return [
            {
                "id": row["id"],
                "ts": row["ts"],
                "actor": row["actor"],
                "action": row["action"],
                "flag": row["flag_key"],
                "environment": row["environment"],
                "detail": json.loads(row["detail"] or "{}"),
            }
            for row in rows
        ]

    # -- api keys -----------------------------------------------------------
    def key_count(self) -> int:
        row = self.db.query_one("SELECT COUNT(*) AS n FROM api_keys")
        return int(row["n"]) if row else 0

    def list_keys(self) -> list[dict[str, Any]]:
        rows = self.db.query(
            "SELECT id, name, scope, created_at, last_used_at FROM api_keys ORDER BY created_at"
        )
        return [dict(row) for row in rows]

    def create_key(self, name: str, scope: str, digest: str) -> dict[str, Any]:
        key_id = secrets.token_hex(6)
        self.db.execute(
            "INSERT INTO api_keys (id, name, scope, digest, created_at) VALUES (?, ?, ?, ?, ?)",
            (key_id, name, scope, digest, time.time()),
        )
        self.record(name or key_id, "key.created", None, None, {"scope": scope})
        return {"id": key_id, "name": name, "scope": scope}

    def revoke_key(self, key_id: str, actor: str = "system") -> bool:
        row = self.db.query_one("SELECT id, name FROM api_keys WHERE id = ?", (key_id,))
        if row is None:
            return False
        self.db.execute("DELETE FROM api_keys WHERE id = ?", (key_id,))
        self.record(actor, "key.revoked", None, None, {"id": key_id})
        return True

    def key_by_digest(self, digest: str) -> dict[str, Any] | None:
        row = self.db.query_one(
            "SELECT id, name, scope FROM api_keys WHERE digest = ?", (digest,)
        )
        if row is None:
            return None
        self.db.execute(
            "UPDATE api_keys SET last_used_at = ? WHERE id = ?", (time.time(), row["id"])
        )
        return dict(row)


__all__ = ["DEFAULT_ENVIRONMENT", "Store", "StoreError"]
