import json

from tollgate.bucketing import (
    bucketing_key,
    compute_bucket,
    murmur3_32,
    select_variation,
)
from tollgate.models import Rollout, WeightedVariation


def test_murmur_vectors():
    assert murmur3_32(b"") == 0
    assert murmur3_32(b"hello") == 613153351
    assert murmur3_32(b"hello") == 0x248BFA47


def test_murmur_determinism():
    for payload in (b"", b"abc", b"\x00\x01\x02", b"a" * 100):
        assert murmur3_32(payload) == murmur3_32(payload)


def test_bucket_range():
    for flag in ("a", "b", "checkout-redesign"):
        for target in ("u1", "u2", "user-42"):
            value = compute_bucket(flag, "production", target)
            assert 0 <= value < 100_000


def test_bucket_json_encoding_contract():
    # The encoding is part of the contract: concatenation would collide "a"+"bc" == "ab"+"c".
    left = compute_bucket("f", "s", "abc")
    # recomputing via the same JSON form must match
    from tollgate.bucketing import murmur3_32
    payload = json.dumps(["f", "s", "abc"], separators=(",", ":"), ensure_ascii=False)
    assert murmur3_32(payload.encode()) % 100_000 == left


def test_bucketing_key_resolution():
    assert bucketing_key({"key": "u1"}) == "u1"
    assert bucketing_key({"user": {"id": 42}}, "user.id") == "42"
    assert bucketing_key({"key": None}) is None
    assert bucketing_key({"key": ""}) is None
    assert bucketing_key({}) is None
    assert bucketing_key({"key": True}) == "true"
    assert bucketing_key({"key": 7.0}) == "7"


def test_monotonic_prefix():
    # Raising a rollout from 10% to 25% must only add contexts, never remove them.
    rollout_10 = Rollout([WeightedVariation(1, 10_000), WeightedVariation(0, 90_000)])
    rollout_25 = Rollout([WeightedVariation(1, 25_000), WeightedVariation(0, 75_000)])
    gained = 0
    lost = 0
    for bucket in range(100_000):
        v10, _ = select_variation(bucket, rollout_10)
        v25, _ = select_variation(bucket, rollout_25)
        if v10 == 1 and v25 != 1:
            lost += 1
        if v10 != 1 and v25 == 1:
            gained += 1
    assert lost == 0
    assert gained > 0


def test_select_variation_bands():
    rollout = Rollout([WeightedVariation(1, 25_000), WeightedVariation(0, 75_000)])
    assert select_variation(0, rollout)[0] == 1
    assert select_variation(24_999, rollout)[0] == 1
    assert select_variation(25_000, rollout)[0] == 0
    assert select_variation(99_999, rollout)[0] == 0


def test_normalise_weights():
    rollout = Rollout([WeightedVariation(1, 1), WeightedVariation(0, 1)])
    normalised = rollout.normalised()
    assert sum(item.weight for item in normalised) == 100_000
    assert all(item.weight == 50_000 for item in normalised)
