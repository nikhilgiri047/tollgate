"""Domain models.

Everything a flag needs to be evaluated is a plain dataclass with a ``to_dict`` /
``from_dict`` pair, because the database stores targeting as JSON documents. Keeping the
shape explicit (instead of passing raw dicts around) is what lets the evaluator stay a
pure function and the API validate before it writes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

ROLLOUT_SCALE = 100_000  # weights are thousandths of a percent, total is 100%
DEFAULT_ENVIRONMENT = "production"

OPERATORS = (
    "eq",
    "neq",
    "in",
    "not_in",
    "contains",
    "starts_with",
    "ends_with",
    "gt",
    "gte",
    "lt",
    "lte",
    "exists",
    "matches",
)


class ModelError(ValueError):
    """Raised when a flag document is structurally invalid."""


@dataclass(slots=True)
class Variation:
    index: int
    value: Any
    name: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "value": self.value,
            "name": self.name,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Variation:
        return cls(
            index=int(raw["index"]),
            value=raw.get("value"),
            name=str(raw.get("name") or ""),
            description=str(raw.get("description") or ""),
        )


@dataclass(slots=True)
class WeightedVariation:
    variation: int
    weight: int  # out of ROLLOUT_SCALE

    def to_dict(self) -> dict[str, int]:
        return {"variation": self.variation, "weight": self.weight}


@dataclass(slots=True)
class Rollout:
    """A weighted split over variations, expressed in 1/1000 of a percent."""

    variations: list[WeightedVariation] = field(default_factory=list)

    @classmethod
    def even(cls, variation: int, other: int, percentage: int) -> Rollout:
        """``percentage`` of traffic to ``variation``; the rest to ``other``."""
        share = max(0, min(100, percentage)) * (ROLLOUT_SCALE // 100)
        return cls(
            [
                WeightedVariation(variation, share),
                WeightedVariation(other, ROLLOUT_SCALE - share),
            ]
        )

    def normalised(self) -> list[WeightedVariation]:
        entries = [item for item in self.variations if item.weight > 0]
        total = sum(item.weight for item in entries)
        if total <= 0:
            return []
        if total == ROLLOUT_SCALE:
            return entries
        scaled: list[WeightedVariation] = []
        used = 0
        for position, item in enumerate(entries):
            if position == len(entries) - 1:
                weight = max(0, ROLLOUT_SCALE - used)
            else:
                weight = round(item.weight * ROLLOUT_SCALE / total)
                used += weight
            scaled.append(WeightedVariation(item.variation, weight))
        return scaled

    def to_dict(self) -> dict[str, Any]:
        return {"variations": [item.to_dict() for item in self.variations]}

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> Rollout | None:
        if not raw:
            return None
        items = raw.get("variations") or []
        return cls([WeightedVariation(int(i["variation"]), int(i["weight"])) for i in items])


@dataclass(slots=True)
class Serve:
    """What a rule or fallthrough serves: one variation, or a weighted split."""

    variation: int | None = None
    rollout: Rollout | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if self.variation is not None:
            payload["variation"] = self.variation
        if self.rollout is not None:
            payload["rollout"] = self.rollout.to_dict()
        return payload

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> Serve:
        if not raw:
            return Serve()
        return cls(
            variation=int(raw["variation"]) if raw.get("variation") is not None else None,
            rollout=Rollout.from_dict(raw.get("rollout")),
        )


@dataclass(slots=True)
class Condition:
    attribute: str
    operator: str = "eq"
    values: list[Any] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "attribute": self.attribute,
            "operator": self.operator,
            "values": list(self.values),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Condition:
        operator = str(raw.get("operator") or "eq")
        if operator not in OPERATORS:
            raise ModelError(f"unknown operator '{operator}'")
        attribute = str(raw.get("attribute") or "").strip()
        if not attribute:
            raise ModelError("condition attribute is required")
        values = raw.get("values")
        return cls(attribute, operator, list(values) if isinstance(values, list) else [])


@dataclass(slots=True)
class Rule:
    id: str
    description: str = ""
    conditions: list[Condition] = field(default_factory=list)
    serve: Serve = field(default_factory=Serve)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "conditions": [item.to_dict() for item in self.conditions],
            "serve": self.serve.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Rule:
        rule_id = str(raw.get("id") or "").strip()
        if not rule_id:
            raise ModelError("rule id is required")
        conditions = [Condition.from_dict(item) for item in raw.get("conditions") or []]
        if not conditions:
            raise ModelError(f"rule '{rule_id}' needs at least one condition")
        return cls(
            id=rule_id,
            description=str(raw.get("description") or ""),
            conditions=conditions,
            serve=Serve.from_dict(raw.get("serve")),
        )


@dataclass(slots=True)
class FlagState:
    """Per-environment configuration of a flag."""

    environment: str = DEFAULT_ENVIRONMENT
    enabled: bool = False
    default_variation: int = 0
    fallthrough: Serve = field(default_factory=Serve)
    rules: list[Rule] = field(default_factory=list)
    overrides: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "environment": self.environment,
            "enabled": self.enabled,
            "defaultVariation": self.default_variation,
            "fallthrough": self.fallthrough.to_dict(),
            "rules": [rule.to_dict() for rule in self.rules],
            "overrides": dict(self.overrides),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None, environment: str) -> FlagState:
        if not raw:
            return cls(environment=environment)
        return cls(
            environment=environment,
            enabled=bool(raw.get("enabled", False)),
            default_variation=int(raw.get("defaultVariation", 0)),
            fallthrough=Serve.from_dict(raw.get("fallthrough")),
            rules=[Rule.from_dict(item) for item in raw.get("rules") or []],
            overrides={str(k): int(v) for k, v in (raw.get("overrides") or {}).items()},
        )


@dataclass(slots=True)
class Flag:
    key: str
    name: str = ""
    description: str = ""
    variations: list[Variation] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    temporary: bool = True
    archived: bool = False
    states: dict[str, FlagState] = field(default_factory=dict)
    created_at: float = 0.0
    updated_at: float = 0.0

    def variation(self, index: int) -> Variation | None:
        for item in self.variations:
            if item.index == index:
                return item
        return None

    def state(self, environment: str) -> FlagState:
        existing = self.states.get(environment)
        if existing is not None:
            return existing
        return FlagState(environment=environment, default_variation=0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "name": self.name,
            "description": self.description,
            "variations": [item.to_dict() for item in self.variations],
            "tags": list(self.tags),
            "temporary": self.temporary,
            "archived": self.archived,
            "states": {env: state.to_dict() for env, state in self.states.items()},
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }


@dataclass(slots=True)
class Evaluation:
    flag_key: str
    environment: str
    variation: int
    value: Any
    reason: str
    rule_id: str | None = None
    bucket: int | None = None
    bucketing_key: str | None = None
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "flag": self.flag_key,
            "environment": self.environment,
            "variation": self.variation,
            "value": self.value,
            "reason": self.reason,
            "ruleId": self.rule_id,
            "bucket": self.bucket,
            "bucketingKey": self.bucketing_key,
            "detail": self.detail,
        }
