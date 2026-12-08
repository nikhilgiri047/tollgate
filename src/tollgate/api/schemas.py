"""Request models.

Pydantic does the shape work (types, required fields, ranges) and the domain validators do
the meaning work (a rollout that references a variation the flag does not have). Keeping
those apart makes the 422 messages useful: "weight must be between 0 and 100000" comes
from here, "rollout references variation 3" comes from ``validate.py``.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..models import (
    OPERATORS,
    ROLLOUT_SCALE,
    Condition,
    FlagState,
    Rollout,
    Rule,
    Serve,
    Variation,
    WeightedVariation,
)

KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


class VariationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=0, le=19)
    value: Any
    name: str = ""
    description: str = ""

    def to_model(self) -> Variation:
        return Variation(self.index, self.value, self.name, self.description)


class ConditionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attribute: str = Field(min_length=1, max_length=120)
    operator: str = "eq"
    values: list[Any] = Field(default_factory=list)

    @field_validator("operator")
    @classmethod
    def known_operator(cls, value: str) -> str:
        if value not in OPERATORS:
            raise ValueError(f"operator must be one of: {', '.join(OPERATORS)}")
        return value

    def to_model(self) -> Condition:
        return Condition(self.attribute, self.operator, list(self.values))


class WeightedIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variation: int = Field(ge=0, le=19)
    weight: int = Field(ge=0, le=ROLLOUT_SCALE)

    def to_model(self) -> WeightedVariation:
        return WeightedVariation(self.variation, self.weight)


class RolloutIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variations: list[WeightedIn] = Field(min_length=1)

    def to_model(self) -> Rollout:
        return Rollout([item.to_model() for item in self.variations])


class ServeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variation: int | None = Field(default=None, ge=0, le=19)
    rollout: RolloutIn | None = None

    @model_validator(mode="after")
    def one_of(self) -> ServeIn:
        if (self.variation is None) == (self.rollout is None):
            raise ValueError("serve needs exactly one of variation or rollout")
        return self

    def to_model(self) -> Serve:
        return Serve(
            variation=self.variation,
            rollout=self.rollout.to_model() if self.rollout else None,
        )


class RuleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str | None = Field(default=None, max_length=60)
    description: str = ""
    conditions: list[ConditionIn] = Field(min_length=1)
    serve: ServeIn

    def to_model(self, position: int) -> Rule:
        return Rule(
            id=(self.id or f"rule-{position + 1}").strip(),
            description=self.description,
            conditions=[item.to_model() for item in self.conditions],
            serve=self.serve.to_model(),
        )


class StateIn(BaseModel):
    """Full replacement of one environment's targeting document."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    default_variation: int = Field(default=0, ge=0, le=19, alias="defaultVariation")
    fallthrough: ServeIn | None = None
    rules: list[RuleIn] = Field(default_factory=list)
    overrides: dict[str, int] = Field(default_factory=dict)

    def to_model(self, environment: str) -> FlagState:
        return FlagState(
            environment=environment,
            enabled=self.enabled,
            default_variation=self.default_variation,
            fallthrough=(self.fallthrough.to_model() if self.fallthrough else Serve()),
            rules=[rule.to_model(index) for index, rule in enumerate(self.rules)],
            overrides={str(key): int(value) for key, value in self.overrides.items()},
        )


class FlagCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    variations: list[VariationIn] = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)
    temporary: bool = True
    environments: dict[str, StateIn] = Field(default_factory=dict)

    @field_validator("key")
    @classmethod
    def valid_key(cls, value: str) -> str:
        if not KEY_PATTERN.match(value):
            raise ValueError(
                "key must be 1-64 chars of lowercase letters, digits, '.', '_' or '-', "
                "starting with a letter or digit"
            )
        return value


class FlagPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    tags: list[str] | None = None
    temporary: bool | None = None
    variations: list[VariationIn] | None = None


class ToggleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment: str
    enabled: bool


class EvaluateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    flag: str
    context: dict[str, Any] = Field(default_factory=dict)
    environment: str | None = None

    @field_validator("context")
    @classmethod
    def context_is_flat_enough(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(value) > 64:
            raise ValueError("context may have at most 64 top-level attributes")
        return value


class EvaluateAllIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context: dict[str, Any] = Field(default_factory=dict)
    environment: str | None = None


class KeyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    scope: Literal["admin", "sdk"] = "sdk"


class EnvironmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    name: str | None = None
