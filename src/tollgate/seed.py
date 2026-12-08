"""Demo catalogue.

Five flags that between them exercise every gate in the evaluator: a kill switch, a
plain percentage ramp, attribute targeting, an individual override and a multi-variation
rollout. They are the fixture the README walks through and the UI opens with.
"""

from __future__ import annotations

from typing import Any

from .models import (
    Condition,
    Flag,
    FlagState,
    Rollout,
    Rule,
    Serve,
    Variation,
    WeightedVariation,
)
from .store import Store

BOOL = [Variation(0, False, "off"), Variation(1, True, "on")]


def _state(
    environment: str,
    *,
    enabled: bool,
    default: int = 0,
    fallthrough: Serve | None = None,
    rules: list[Rule] | None = None,
    overrides: dict[str, int] | None = None,
) -> tuple[str, FlagState]:
    return (
        environment,
        FlagState(
            environment=environment,
            enabled=enabled,
            default_variation=default,
            fallthrough=fallthrough or Serve(variation=default),
            rules=rules or [],
            overrides=overrides or {},
        ),
    )


def demo_flags() -> list[Flag]:
    checkout = Flag(
        key="checkout-redesign",
        name="Checkout redesign",
        description="New single-page checkout. Ramps 25% in production with staff pinned on.",
        variations=BOOL,
        tags=["checkout", "revenue"],
        states=dict(
            [
                _state(
                    "production",
                    enabled=True,
                    rules=[
                        Rule(
                            id="staff-beta",
                            description="everyone with role=staff",
                            conditions=[Condition("role", "eq", ["staff"])],
                            serve=Serve(variation=1),
                        )
                    ],
                    overrides={"user-42": 1},
                    fallthrough=Serve(
                        rollout=Rollout(
                            [
                                WeightedVariation(1, 25_000),
                                WeightedVariation(0, 75_000),
                            ]
                        )
                    ),
                ),
                _state("staging", enabled=True, default=1),
                _state("development", enabled=True, default=1),
            ]
        ),
    )

    pricing = Flag(
        key="new-pricing-table",
        name="New pricing table",
        description="Staging-only preview of the 2026 pricing page.",
        variations=BOOL,
        tags=["billing"],
        states=dict(
            [
                _state("production", enabled=False),
                _state("staging", enabled=True, default=1),
                _state("development", enabled=True, default=1),
            ]
        ),
    )

    ranking = Flag(
        key="search-ranking",
        name="Search ranking",
        description="Which ranking pipeline the catalog search uses. EU first, then a 50/50 split.",
        variations=[
            Variation(0, "control", "control", "current BM25F pipeline"),
            Variation(1, "boosted", "boosted", "recency-boosted reranking"),
            Variation(2, "freshness", "freshness", "freshness-heavy reranking"),
        ],
        tags=["search", "latency"],
        states=dict(
            [
                _state(
                    "production",
                    enabled=True,
                    rules=[
                        Rule(
                            id="eu-first",
                            description="Netherlands and Germany",
                            conditions=[Condition("country", "in", ["NL", "DE"])],
                            serve=Serve(variation=1),
                        )
                    ],
                    fallthrough=Serve(
                        rollout=Rollout(
                            [
                                WeightedVariation(0, 50_000),
                                WeightedVariation(1, 50_000),
                            ]
                        )
                    ),
                ),
                _state("staging", enabled=True, default=2),
                _state("development", enabled=True, default=2),
            ]
        ),
    )

    upload = Flag(
        key="max-upload-mb",
        name="Maximum upload size",
        description="Numeric variation: raises the ceiling for paid plans.",
        variations=[
            Variation(0, 10, "10 MB"),
            Variation(1, 50, "50 MB"),
            Variation(2, 200, "200 MB"),
        ],
        tags=["limits"],
        states=dict(
            [
                _state(
                    "production",
                    enabled=True,
                    rules=[
                        Rule(
                            id="paid-plans",
                            conditions=[Condition("plan", "in", ["pro", "enterprise"])],
                            serve=Serve(variation=2),
                        )
                    ],
                    fallthrough=Serve(
                        rollout=Rollout(
                            [
                                WeightedVariation(1, 20_000),
                                WeightedVariation(0, 80_000),
                            ]
                        )
                    ),
                ),
                _state("staging", enabled=True, default=1),
                _state("development", enabled=True, default=1),
            ]
        ),
    )

    banner = Flag(
        key="beta-banner",
        name="Beta banner",
        description="Off everywhere. This is the kill switch: flip it and nothing else changes.",
        variations=BOOL,
        tags=["ui"],
        states=dict(
            [
                _state("production", enabled=False),
                _state("staging", enabled=False),
                _state("development", enabled=False),
            ]
        ),
    )

    return [checkout, pricing, ranking, upload, banner]


def seed_demo(store: Store, actor: str = "seed") -> int:
    """Create the demo catalogue when the project has no flags yet."""
    if store.list_flags(include_archived=True):
        return 0
    created: list[dict[str, Any]] = []
    for flag in demo_flags():
        store.create(flag, actor=actor)
        created.append({"key": flag.key, "variations": len(flag.variations)})
    store.record(actor, "demo.seeded", None, None, {"flags": created})
    return len(created)
