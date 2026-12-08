"""Flag evaluation.

The order below is the product. Every commercial flag system evaluates in this order and
for the same reason: a kill switch must beat everything, an explicit exception must beat
a rule, and a rule must beat the fallthrough. Anyone debugging a rollout needs to know
*which* gate fired, so every result carries a reason and, when bucketing was involved,
the bucket itself.

    1. flag missing        -> FLAG_NOT_FOUND
    2. flag disabled       -> FLAG_OFF
    3. individual override -> TARGET_MATCH
    4. first matching rule -> RULE_MATCH
    5. fallthrough         -> FALLTHROUGH

One decision that differs from a naive implementation: the bucket is computed **once**
per evaluation and reused by every rule and by the fallthrough. Recomputing it per rule
with the rule id mixed in would make a user fall out of rule 1 and into a different band
of rule 2 when the rules change, which is exactly the reshuffle progressive delivery is
supposed to avoid.
"""

from __future__ import annotations

from typing import Any

from .bucketing import bucketing_key, compute_bucket, select_variation
from .conditions import evaluate_conditions
from .models import Evaluation, Flag, FlagState, Rollout, Serve

NOT_FOUND = "FLAG_NOT_FOUND"
OFF = "FLAG_OFF"
TARGET_MATCH = "TARGET_MATCH"
RULE_MATCH = "RULE_MATCH"
FALLTHROUGH = "FALLTHROUGH"
ERROR = "ERROR"


def _serve_value(flag: Flag, index: int) -> tuple[int, Any]:
    variation = flag.variation(index)
    if variation is None:
        return index, None
    return variation.index, variation.value


def _serve(
    flag: Flag,
    state: FlagState,
    serve: Serve,
    bucket: int | None,
    *,
    reason: str,
    detail: str,
    rule_id: str | None = None,
    target: str | None = None,
) -> Evaluation:
    """Resolve one ``Serve`` (single variation or rollout) into an evaluation."""
    if serve.variation is not None:
        index, value = _serve_value(flag, serve.variation)
        return Evaluation(
            flag_key=flag.key,
            environment=state.environment,
            variation=index,
            value=value,
            reason=reason,
            rule_id=rule_id,
            bucket=bucket,
            bucketing_key=target,
            detail=detail,
        )

    rollout: Rollout | None = serve.rollout
    if rollout is None or not rollout.normalised():
        index, value = _serve_value(flag, state.default_variation)
        return Evaluation(
            flag_key=flag.key,
            environment=state.environment,
            variation=index,
            value=value,
            reason=reason,
            rule_id=rule_id,
            bucket=bucket,
            bucketing_key=target,
            detail=f"{detail}; serve had no usable variation, default applied",
        )

    if bucket is None:
        index, value = _serve_value(flag, state.default_variation)
        return Evaluation(
            flag_key=flag.key,
            environment=state.environment,
            variation=index,
            value=value,
            reason=reason,
            rule_id=rule_id,
            bucket=None,
            bucketing_key=None,
            detail=f"{detail}; context has no bucketing key, rollout skipped",
        )

    index, threshold = select_variation(bucket, rollout)
    if index is None:
        index, value = _serve_value(flag, state.default_variation)
        return Evaluation(
            flag_key=flag.key,
            environment=state.environment,
            variation=index,
            value=value,
            reason=ERROR,
            rule_id=rule_id,
            bucket=bucket,
            bucketing_key=target,
            detail="rollout had no bands",
        )
    variation_index, value = _serve_value(flag, index)
    share = round(100.0 * threshold / 100_000, 2)
    return Evaluation(
        flag_key=flag.key,
        environment=state.environment,
        variation=variation_index,
        value=value,
        reason=reason,
        rule_id=rule_id,
        bucket=bucket,
        bucketing_key=target,
        detail=f"bucket {bucket} inside the first {share:g}% of the range",
    )


def evaluate(
    flag: Flag | None,
    environment: str,
    context: dict[str, Any],
    *,
    flag_key: str | None = None,
) -> Evaluation:
    """Evaluate one flag for one context. Pure: no I/O, no clock, no randomness."""
    key = flag.key if flag else (flag_key or "")
    if flag is None or not flag.variations:
        return Evaluation(
            flag_key=key,
            environment=environment,
            variation=0,
            value=None,
            reason=NOT_FOUND,
            detail="no such flag in this project",
        )

    state = flag.state(environment)
    if not state.enabled:
        index, value = _serve_value(flag, state.default_variation)
        return Evaluation(
            flag_key=flag.key,
            environment=environment,
            variation=index,
            value=value,
            reason=OFF,
            detail="flag is off in this environment",
        )

    target = bucketing_key(context)
    bucket = compute_bucket(flag.key, environment, target) if target is not None else None

    if target is not None and target in state.overrides:
        index, value = _serve_value(flag, state.overrides[target])
        return Evaluation(
            flag_key=flag.key,
            environment=environment,
            variation=index,
            value=value,
            reason=TARGET_MATCH,
            bucket=bucket,
            bucketing_key=target,
            detail=f"individual target '{target}' is pinned to variation {index}",
        )

    for rule in state.rules:
        matched, _ = evaluate_conditions(rule.conditions, context)
        if not matched:
            continue
        if rule.serve.variation is None and rule.serve.rollout is None:
            continue
        if rule.serve.variation is None and bucket is None:
            continue  # a rollout with no bucketing key cannot fire; try the next rule
        served = _serve(
            flag,
            state,
            rule.serve,
            bucket,
            reason=RULE_MATCH,
            detail=f"matched rule '{rule.id}'"
            + (f" ({rule.description})" if rule.description else ""),
            rule_id=rule.id,
            target=target,
        )
        if served.reason == RULE_MATCH:
            return served

    return _serve(
        flag,
        state,
        state.fallthrough,
        bucket,
        reason=FALLTHROUGH,
        detail="no rule matched, served the fallthrough",
        target=target,
    )
