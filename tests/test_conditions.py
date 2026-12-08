
from tollgate.conditions import evaluate_conditions, matches
from tollgate.models import Condition


def ctx():
    return {
        "key": "user-1",
        "role": "staff",
        "plan": "pro",
        "country": "NL",
        "groups": ["beta", "staff"],
        "account": {"tier": 3, "name": "Acme"},
        "score": 42,
        "email": "Alice@Example.com",
    }


def cond(attr, op, values=None):
    return Condition(attr, op, values or [])


def test_eq_case_insensitive():
    assert matches(cond("email", "eq", ["alice@example.com"]), ctx())
    assert not matches(cond("email", "eq", ["bob@example.com"]), ctx())


def test_neq():
    assert matches(cond("plan", "neq", ["free"]), ctx())
    assert not matches(cond("plan", "neq", ["pro"]), ctx())


def test_in_list_any_element():
    assert matches(cond("country", "in", ["NL", "DE"]), ctx())
    assert matches(cond("groups", "in", ["staff"]), ctx())
    assert not matches(cond("groups", "in", ["admin"]), ctx())


def test_not_in():
    assert matches(cond("country", "not_in", ["US"]), ctx())
    assert not matches(cond("country", "not_in", ["NL"]), ctx())


def test_contains_starts_ends():
    assert matches(cond("email", "contains", ["example"]), ctx())
    assert matches(cond("email", "starts_with", ["alice"]), ctx())
    assert matches(cond("email", "ends_with", ["com"]), ctx())


def test_numeric_comparisons():
    assert matches(cond("score", "gt", [40]), ctx())
    assert matches(cond("score", "gte", [42]), ctx())
    assert matches(cond("score", "lt", [50]), ctx())
    assert matches(cond("account.tier", "gte", [2]), ctx())
    assert matches(cond("account.tier", "lt", [5]), ctx())
    # string-encoded numbers still compare numerically
    assert matches(cond("score", "gt", ["41.5"]), ctx())


def test_exists():
    assert matches(cond("account.name", "exists"), ctx())
    assert not matches(cond("missing", "exists"), ctx())
    assert not matches(cond("missing", "exists", [True]), ctx())


def test_matches_regex():
    assert matches(cond("email", "matches", [r"^[a-z]+@"]), ctx())
    assert not matches(cond("email", "matches", [r"\d+"]), ctx())


def test_dotted_missing_is_false():
    assert not matches(cond("account.missing", "eq", ["x"]), ctx())


def test_evaluate_all_returns_first_failing():
    conditions = [
        Condition("role", "eq", ["staff"]),
        Condition("plan", "eq", ["enterprise"]),
    ]
    matched, failing = evaluate_conditions(conditions, ctx())
    assert matched is False
    assert failing is not None and failing.attribute == "plan"


def test_evaluate_all_all_match():
    conditions = [Condition("role", "eq", ["staff"]), Condition("plan", "eq", ["pro"])]
    matched, failing = evaluate_conditions(conditions, ctx())
    assert matched is True
    assert failing is None


def test_unknown_operator_is_false():
    assert not matches(cond("role", "frob", ["staff"]), ctx())


def test_bad_regex_is_false():
    assert not matches(cond("email", "matches", ["["]), ctx())
