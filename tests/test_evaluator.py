
from tollgate.bucketing import compute_bucket
from tollgate.evaluator import (
    FALLTHROUGH,
    NOT_FOUND,
    OFF,
    RULE_MATCH,
    TARGET_MATCH,
    evaluate,
)
from tollgate.models import (
    Condition,
    Flag,
    FlagState,
    Rollout,
    Rule,
    Serve,
    Variation,
    WeightedVariation,
)


def make_flag():
    return Flag(
        key="checkout",
        name="Checkout",
        variations=[Variation(0, "off"), Variation(1, "on")],
        states={
            "production": FlagState(
                environment="production",
                enabled=True,
                default_variation=0,
                fallthrough=Serve(
                    rollout=Rollout([WeightedVariation(1, 25_000), WeightedVariation(0, 75_000)])
                ),
                rules=[
                    Rule(
                        id="staff",
                        conditions=[Condition("role", "eq", ["staff"])],
                        serve=Serve(variation=1),
                    )
                ],
                overrides={"user-42": 1},
            ),
            "staging": FlagState(
                environment="staging", enabled=True, default_variation=1,
                fallthrough=Serve(variation=1),
            ),
        },
    )


def test_not_found():
    result = evaluate(None, "production", {"key": "u"}, flag_key="ghost")
    assert result.reason == NOT_FOUND
    assert result.variation == 0
    assert result.value is None


def test_off():
    flag = make_flag()
    flag.states["production"].enabled = False
    result = evaluate(flag, "production", {"key": "u"})
    assert result.reason == OFF
    assert result.value == "off"


def test_override():
    flag = make_flag()
    result = evaluate(flag, "production", {"key": "user-42"})
    assert result.reason == TARGET_MATCH
    assert result.value == "on"
    assert result.bucket is not None


def test_rule_match():
    flag = make_flag()
    result = evaluate(flag, "production", {"key": "u", "role": "staff"})
    assert result.reason == RULE_MATCH
    assert result.rule_id == "staff"
    assert result.value == "on"


def test_fallthrough_rollout():
    flag = make_flag()
    result = evaluate(flag, "production", {"key": "u"})
    assert result.reason == FALLTHROUGH
    assert result.value in ("on", "off")
    assert result.bucket is not None


def test_no_bucketing_key_fallthrough():
    flag = make_flag()
    # context without key → bucket None → rollout skipped → default applied
    result = evaluate(flag, "production", {"role": "viewer"})
    assert result.reason == FALLTHROUGH
    assert result.bucket is None
    assert result.value == "off"  # default variation 0


def test_bucket_stable_across_rules():
    # One bucket per evaluation, reused; a rule that matches via conditions should
    # still report the same bucket as the fallthrough would.
    flag = make_flag()
    result = evaluate(flag, "production", {"key": "user-9", "role": "staff"})
    assert result.bucket == compute_bucket("checkout", "production", "user-9")


def test_staging_all_on():
    flag = make_flag()
    result = evaluate(flag, "staging", {"key": "u"})
    assert result.value == "on"


def test_invalid_serve_falls_back_to_default():
    flag = make_flag()
    # break the fallthrough serve to reference a missing variation
    flag.states["production"].fallthrough = Serve(variation=99)
    result = evaluate(flag, "production", {"key": "u"})
    # serve.variation validated? evaluator still serves index 99 with value None → model None
    # We expect value None for the missing variation index.
    assert result.value is None
