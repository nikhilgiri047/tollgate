"""Targeting conditions.

A rule matches when every condition matches. Attribute lookup walks dotted paths
(``account.plan``), so nested contexts work without flattening them first.

Comparison rules, chosen so that a flag author is never surprised:

* numbers compare numerically even when they arrive as strings from a JSON client;
* strings compare case-insensitively, because emails and plan names are not
  case-sensitive identifiers;
* a list-valued context attribute matches when *any* element matches, which is what
  people mean by ``group in ["beta", "staff"]``;
* an operator that cannot be applied (``gt`` on a non-number) is a non-match, never an
  exception — a misconfigured rule must not take the caller's request down.
"""

from __future__ import annotations

import re
from typing import Any

from .models import Condition

_NUMBER_RE = re.compile(r"^-?\d+(\.\d+)?$")
MAX_REGEX_PATTERN = 200


def resolve(context: dict[str, Any], attribute: str) -> tuple[bool, Any]:
    """Look up ``attribute`` in ``context``; returns ``(found, value)``."""
    value: Any = context
    for part in attribute.split("."):
        if not isinstance(value, dict):
            return False, None
        if part not in value:
            return False, None
        value = value[part]
    return True, value


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and _NUMBER_RE.match(value.strip()):
        return float(value.strip())
    return None


def _as_text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, str):
        return value
    return str(value)


def _equals(left: Any, right: Any) -> bool:
    left_number, right_number = _as_number(left), _as_number(right)
    if left_number is not None and right_number is not None:
        return left_number == right_number
    if isinstance(left, bool) or isinstance(right, bool):
        return bool(left) is bool(right)
    return _as_text(left).casefold() == _as_text(right).casefold()


def _any_element(value: Any, predicate) -> bool:
    items = value if isinstance(value, (list, tuple)) else [value]
    return any(predicate(item) for item in items)


def matches(condition: Condition, context: dict[str, Any]) -> bool:
    found, value = resolve(context, condition.attribute)
    operator = condition.operator
    values = condition.values

    if operator == "exists":
        return found and value is not None
    if not found:
        return False

    if operator == "eq":
        return bool(values) and _any_element(value, lambda item: _equals(item, values[0]))
    if operator == "neq":
        return bool(values) and not _any_element(value, lambda item: _equals(item, values[0]))
    if operator == "in":
        return _any_element(
            value,
            lambda item: any(_equals(item, candidate) for candidate in values),
        )
    if operator == "not_in":
        return not _any_element(
            value,
            lambda item: any(_equals(item, candidate) for candidate in values),
        )
    if operator == "contains":
        needle = _as_text(values[0]).casefold() if values else ""
        return _any_element(value, lambda item: needle in _as_text(item).casefold())
    if operator == "starts_with":
        prefix = _as_text(values[0]).casefold() if values else ""
        return _any_element(value, lambda item: _as_text(item).casefold().startswith(prefix))
    if operator == "ends_with":
        suffix = _as_text(values[0]).casefold() if values else ""
        return _any_element(value, lambda item: _as_text(item).casefold().endswith(suffix))
    if operator in {"gt", "gte", "lt", "lte"}:
        if not values:
            return False
        right = _as_number(values[0])
        if right is None:
            return False

        def compare(left: Any) -> bool:
            number = _as_number(left)
            if number is None:
                return False
            if operator == "gt":
                return number > right
            if operator == "gte":
                return number >= right
            if operator == "lt":
                return number < right
            return number <= right

        return _any_element(value, compare)
    if operator == "matches":
        if not values:
            return False
        pattern = _as_text(values[0])[:MAX_REGEX_PATTERN]
        try:
            compiled = re.compile(pattern, re.IGNORECASE)
        except re.error:
            return False
        return _any_element(value, lambda item: bool(compiled.search(_as_text(item))))
    return False


def evaluate_conditions(
    conditions: list[Condition], context: dict[str, Any]
) -> tuple[bool, Condition | None]:
    """Return ``(all_matched, first_failing_condition)``."""
    for condition in conditions:
        if not matches(condition, context):
            return False, condition
    return True, None
