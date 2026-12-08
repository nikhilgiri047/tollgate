"""API keys, scopes and a token-bucket rate limiter.

Keys are stored only as ``sha256(pepper + key)``. The pepper lives in the environment, so
a stolen database file cannot be replayed against the API: without the pepper the digests
are useless. Comparison happens through the digest lookup, never against the plaintext.

Scopes:

* ``admin`` — everything, including key management;
* ``sdk``   — evaluate and read flags, the credential an application embeds.

With no keys configured at all the server runs in open development mode. That is stated
in the log line and the UI badge rather than being implicit, because an accidentally
public Tollgate would otherwise be a very quiet way to ship every flag to everyone.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time

SCOPES = ("admin", "sdk")
SCOPE_RANK = {"sdk": 1, "admin": 2}


def generate_key(scope: str) -> str:
    if scope not in SCOPES:
        raise ValueError(f"unknown scope '{scope}'")
    return f"tg_{scope}_{secrets.token_urlsafe(24)}"


def digest_key(plaintext: str, pepper: str) -> str:
    return hashlib.sha256(f"{pepper}:{plaintext}".encode("utf-8")).hexdigest()


def scope_allows(actual: str, required: str) -> bool:
    return SCOPE_RANK.get(actual, 0) >= SCOPE_RANK.get(required, 99)


def same_digest(left: str, right: str) -> bool:
    return hmac.compare_digest(left, right)


class RateLimiter:
    """Token bucket per identity, refilled continuously.

    A sliding window would let a client burst twice the limit across a window boundary;
    a bucket smooths that out and gives an honest ``Retry-After``.
    """

    def __init__(self, per_minute: int, burst: int | None = None) -> None:
        self.rate = max(1, per_minute) / 60.0
        self.capacity = max(1, burst if burst is not None else max(1, per_minute))
        self._state: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def consume(self, identity: str, cost: float = 1.0) -> tuple[bool, int, float]:
        now = time.monotonic()
        with self._lock:
            tokens, updated = self._state.get(identity, (float(self.capacity), now))
            tokens = min(self.capacity, tokens + (now - updated) * self.rate)
            if tokens >= cost:
                self._state[identity] = (tokens - cost, now)
                return True, int(tokens - cost), 0.0
            self._state[identity] = (tokens, now)
            retry_after = (cost - tokens) / self.rate if self.rate else 60.0
            return False, int(tokens), round(retry_after, 2)
