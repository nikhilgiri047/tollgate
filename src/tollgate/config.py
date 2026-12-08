"""Runtime configuration from the environment, with defaults that just work locally."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(slots=True)
class Config:
    data_dir: Path
    database_path: Path
    pepper: str
    rate_limit_per_minute: int = 600
    max_body_bytes: int = 1_000_000
    seed_demo: bool = True
    cors_origins: list[str] = field(default_factory=list)

    @classmethod
    def from_env(cls) -> Config:
        data_dir = Path(os.getenv("TOLLGATE_DATA_DIR", "data"))
        database = os.getenv("TOLLGATE_DATABASE")
        pepper = os.getenv("TOLLGATE_PEPPER") or ""
        if not pepper:
            # Development-only fallback: keys stop working after a restart, which the
            # README treats as a feature (it forces you to set the pepper in production).
            pepper = secrets.token_hex(16)
        origins = [
            origin.strip()
            for origin in os.getenv("TOLLGATE_CORS_ORIGINS", "").split(",")
            if origin.strip()
        ]
        return cls(
            data_dir=data_dir,
            database_path=Path(database) if database else data_dir / "tollgate.db",
            pepper=pepper,
            rate_limit_per_minute=int(os.getenv("TOLLGATE_RATE_LIMIT", "600")),
            max_body_bytes=int(os.getenv("TOLLGATE_MAX_BODY_BYTES", "1000000")),
            seed_demo=_bool("TOLLGATE_SEED_DEMO", True),
            cors_origins=origins,
        )
