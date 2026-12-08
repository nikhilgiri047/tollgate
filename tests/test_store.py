import pytest

from tollgate.db import Database
from tollgate.models import Condition, Flag, FlagState, Rule, Serve, Variation
from tollgate.store import Store, StoreError
from tollgate.validate import ModelError


@pytest.fixture
def store(tmp_path):
    db = Database(tmp_path / "test.db")
    return Store(db)


def _flag(key="f"):
    return Flag(
        key=key,
        name="F",
        variations=[Variation(0, "off"), Variation(1, "on")],
    )


def test_create_and_get(store):
    flag = store.create(_flag(), actor="t")
    assert flag.key == "f"
    assert set(flag.states.keys()) == {"production", "staging", "development"}
    fetched = store.get("f")
    assert fetched is not None and fetched.name == "F"


def test_duplicate_key(store):
    store.create(_flag(), actor="t")
    with pytest.raises(StoreError):
        store.create(_flag(), actor="t")


def test_cache_invalidation(store):
    flag = store.create(_flag(), actor="t")
    cached = store.get("f")
    assert cached is flag  # cached instance
    store.update_meta("f", name="Renamed", actor="t")
    fresh = store.get("f")
    assert fresh is not cached
    assert fresh.name == "Renamed"


def test_set_state_validation(store):
    store.create(_flag(), actor="t")
    bad = FlagState(environment="production", enabled=True, default_variation=99)
    with pytest.raises(ModelError):
        store.set_state("f", bad, actor="t")


def test_set_state_roundtrip(store):
    store.create(_flag(), actor="t")
    state = FlagState(
        environment="production", enabled=True, default_variation=0,
        fallthrough=Serve(variation=1),
        rules=[
            Rule(
                id="r1",
                conditions=[Condition("role", "eq", ["staff"])],
                serve=Serve(variation=1),
            )
        ],
        overrides={"u1": 1},
    )
    store.set_state("f", state, actor="t")
    fetched = store.get("f")
    assert fetched.states["production"].enabled is True
    assert fetched.states["production"].rules[0].id == "r1"
    assert fetched.states["production"].overrides == {"u1": 1}


def test_archive_restore_delete(store):
    store.create(_flag(), actor="t")
    store.archive("f", True, actor="t")
    assert store.list_flags() == []
    assert len(store.list_flags(include_archived=True)) == 1
    store.archive("f", False, actor="t")
    assert len(store.list_flags()) == 1
    store.delete("f", actor="t")
    assert store.get("f") is None


def test_audit_log(store):
    store.create(_flag(), actor="t")
    store.set_state("f", FlagState(environment="production", enabled=True), actor="t")
    entries = store.audit_log(limit=10)
    assert len(entries) >= 2
    assert entries[0]["action"] == "flag.state.updated"


def test_environments(store):
    keys = store.environment_keys()
    assert "production" in keys
    env = store.ensure_environment("canary", "Canary")
    assert env["key"] == "canary"
    assert "canary" in store.environment_keys()


def test_api_keys(store):
    assert store.key_count() == 0
    from tollgate.config import Config
    from tollgate.security import digest_key, generate_key
    config = Config.from_env()
    plaintext = generate_key("sdk")
    record = store.create_key("test", "sdk", digest_key(plaintext, config.pepper))
    assert store.key_by_digest(digest_key(plaintext, config.pepper))["id"] == record["id"]
    assert store.revoke_key(record["id"]) is True
    assert store.key_by_digest(digest_key(plaintext, config.pepper)) is None


def test_demo_seed(store):
    count = store.list_flags(include_archived=True)
    assert len(count) == 0
    from tollgate.seed import seed_demo
    created = seed_demo(store)
    assert created == 5
    assert len(store.list_flags()) == 5
    # idempotent
    assert seed_demo(store) == 0
