"""Deterministic bucketing.

Progressive delivery only works if a context keeps its answer while a percentage ramps
up. Every production flag system solves this the same way: hash a stable set of inputs
once, map the hash onto a fixed bucket range, and let a rollout be a prefix of that
range. Because the range is a prefix, 10% -> 25% only *adds* contexts; nobody who already
had the feature loses it.

What goes into the hash matters:

* the flag key, so two flags at 10% do not select the same 10% of users;
* the environment's salt, so staging and production are independent;
* the context's bucketing key (``key`` by default), so the answer is stable per user.

The inputs are JSON-encoded rather than concatenated, because a concatenation like
``"a" + "bc"`` and ``"ab" + "c"`` would collide and silently merge two contexts.

Reference: MurmurHash3 x86-32 (Austin Appleby), the same family LaunchDarkly, Unleash
and flagd use. The algorithm is implemented here rather than pulled in as a dependency;
``tests/test_bucketing.py`` checks it against published vectors.
"""

from __future__ import annotations

import json
from typing import Any, Sequence

from .models import ROLLOUT_SCALE, Rollout, WeightedVariation

MASK32 = 0xFFFFFFFF
C1 = 0xCC9E2D51
C2 = 0x1B873593


def murmur3_32(data: bytes, seed: int = 0) -> int:
    """MurmurHash3 x86-32. Deterministic across platforms and Python versions."""
    length = len(data)
    h1 = seed & MASK32
    rounded = length & ~0x3

    for offset in range(0, rounded, 4):
        k1 = int.from_bytes(data[offset : offset + 4], "little")
        k1 = (k1 * C1) & MASK32
        k1 = ((k1 << 15) | (k1 >> 17)) & MASK32
        k1 = (k1 * C2) & MASK32
        h1 ^= k1
        h1 = ((h1 << 13) | (h1 >> 19)) & MASK32
        h1 = (h1 * 5 + 0xE6546B64) & MASK32

    tail = data[rounded:]
    if tail:
        k1 = 0
        if len(tail) == 3:
            k1 ^= tail[2] << 16
        if len(tail) >= 2:
            k1 ^= tail[1] << 8
        k1 ^= tail[0]
        k1 = (k1 * C1) & MASK32
        k1 = ((k1 << 15) | (k1 >> 17)) & MASK32
        k1 = (k1 * C2) & MASK32
        h1 ^= k1

    h1 ^= length
    h1 ^= h1 >> 16
    h1 = (h1 * 0x85EBCA6B) & MASK32
    h1 ^= h1 >> 13
    h1 = (h1 * 0xC2B2AE35) & MASK32
    h1 ^= h1 >> 16
    return h1


def bucketing_key(context: dict[str, Any], attribute: str = "key") -> str | None:
    """Resolve the attribute used for bucketing; ``None`` when the context has none."""
    value: Any = context
    for part in attribute.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def compute_bucket(
    flag_key: str,
    salt: str,
    target: str,
    *,
    buckets: int = ROLLOUT_SCALE,
) -> int:
    """Map (flag, salt, target) onto ``[0, buckets)``.

    The JSON encoding is part of the contract: changing it reshuffles every rollout, so
    it is covered by a regression test.
    """
    payload = json.dumps([flag_key, salt, target], separators=(",", ":"), ensure_ascii=False)
    return murmur3_32(payload.encode("utf-8")) % buckets


def select_variation(bucket: int, rollout: Rollout) -> tuple[int | None, int]:
    """Walk the weighted bands in order and return the variation covering ``bucket``.

    Returns ``(variation, cumulative_weight)``. Bands are cumulative from zero, which is
    what makes a raised weight strictly additive instead of a reshuffle.
    """
    cumulative = 0
    entries = rollout.normalised()
    for entry in entries:
        cumulative += entry.weight
        if bucket < cumulative:
            return entry.variation, cumulative
    if entries:
        return entries[-1].variation, cumulative
    return None, 0


def rollout_percentage(rollout: Rollout, variation: int) -> float:
    """Share of traffic served ``variation``, as a percentage (for the UI)."""
    entries: Sequence[WeightedVariation] = rollout.normalised()
    total = sum(entry.weight for entry in entries) or 1
    weight = sum(entry.weight for entry in entries if entry.variation == variation)
    return round(100.0 * weight / total, 2)
