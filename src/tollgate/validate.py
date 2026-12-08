"""Structural validation for flags and targeting documents.

The API can reject bad input, but the evaluator must never see it: a malformed rollout
that reaches evaluation is a production incident waiting for a percentage change. All
checks run before a write, and every error names the field that is wrong.
"""

from __future__ import annotations

import json
import re

from .models import (
    ROLLOUT_SCALE,
    Flag,
    FlagState,
    ModelError,
    Rollout,
    Serve,
    Variation,
)

FLAG_KEY = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
MAX_VARIATIONS = 20


def validate_key(key: str) -> str:
    candidate = (key or "").strip()
    if not FLAG_KEY.match(candidate):
        raise ModelError(
            "flag key must be 1-64 chars, lowercase letters, digits, '.', '_' or '-' "
            "and start with a letter or digit"
        )
    return candidate


def validate_variations(variations: list[Variation]) -> None:
    if not variations:
        raise ModelError("a flag needs at least one variation")
    if len(variations) > MAX_VARIATIONS:
        raise ModelError(f"a flag may have at most {MAX_VARIATIONS} variations")
    indexes = sorted(item.index for item in variations)
    if indexes != list(range(len(indexes))):
        raise ModelError("variation indexes must be contiguous and start at 0")
    for item in variations:
        try:
            json.dumps(item.value)
        except (TypeError, ValueError) as exc:
            raise ModelError(f"variation {item.index} value is not serialisable") from exc


def _validate_rollout(rollout: Rollout, limit: int) -> None:
    if not rollout.variations:
        raise ModelError("rollout needs at least one weighted variation")
    seen: set[int] = set()
    total = 0
    for entry in rollout.variations:
        if entry.variation < 0 or entry.variation >= limit:
            raise ModelError(
                f"rollout references variation {entry.variation}, but the flag has {limit}"
            )
        if entry.variation in seen:
            raise ModelError(f"variation {entry.variation} appears twice in the rollout")
        seen.add(entry.variation)
        if entry.weight < 0 or entry.weight > ROLLOUT_SCALE:
            raise ModelError(f"rollout weight must be between 0 and {ROLLOUT_SCALE}")
        total += entry.weight
    if total <= 0:
        raise ModelError("rollout weights must add up to more than zero")


def validate_serve(serve: Serve, limit: int, *, required: bool = False) -> None:
    has_variation = serve.variation is not None
    has_rollout = serve.rollout is not None
    if has_variation and has_rollout:
        raise ModelError("serve must use either a variation or a rollout, not both")
    if required and not (has_variation or has_rollout):
        raise ModelError("serve needs a variation or a rollout")
    if has_variation:
        index = serve.variation or 0
        if index < 0 or index >= limit:
            raise ModelError(f"variation {index} does not exist on this flag")
    if has_rollout and serve.rollout is not None:
        _validate_rollout(serve.rollout, limit)


def validate_state(flag: Flag, state: FlagState) -> None:
    limit = len(flag.variations)
    if state.default_variation < 0 or state.default_variation >= limit:
        raise ModelError(f"defaultVariation {state.default_variation} does not exist")
    if state.fallthrough.variation is not None or state.fallthrough.rollout is not None:
        validate_serve(state.fallthrough, limit)
    ids: set[str] = set()
    for rule in state.rules:
        if rule.id in ids:
            raise ModelError(f"rule id '{rule.id}' is used twice")
        ids.add(rule.id)
        validate_serve(rule.serve, limit, required=True)
    for target, index in state.overrides.items():
        if not target:
            raise ModelError("override targets may not be empty")
        if index < 0 or index >= limit:
            raise ModelError(f"override for '{target}' points at missing variation {index}")


def validate_flag(flag: Flag) -> None:
    validate_key(flag.key)
    validate_variations(flag.variations)
    if not flag.name.strip():
        raise ModelError("flag name is required")
    for _environment, state in flag.states.items():
        validate_state(flag, state)
