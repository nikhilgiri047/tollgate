import os

import pytest
from fastapi.testclient import TestClient

from tollgate.config import Config
from tollgate.main import create_app


@pytest.fixture
def client(tmp_path):
    os.environ["TOLLGATE_DATA_DIR"] = str(tmp_path)
    os.environ["TOLLGATE_DATABASE"] = str(tmp_path / "tollgate.db")
    os.environ["TOLLGATE_SEED_DEMO"] = "true"
    config = Config.from_env()
    app = create_app(config)
    with TestClient(app) as c:
        yield c
    for key in ("TOLLGATE_DATA_DIR", "TOLLGATE_DATABASE", "TOLLGATE_SEED_DEMO"):
        os.environ.pop(key, None)


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["flags"] == 5


def test_meta_open_mode(client):
    body = client.get("/api/v1/meta").json()
    assert body["authMode"] == "open-dev"


def test_list_flags(client):
    body = client.get("/api/v1/flags").json()
    assert body["count"] == 5
    keys = {item["key"] for item in body["results"]}
    assert "checkout-redesign" in keys


def test_evaluate(client):
    response = client.post(
        "/api/v1/evaluate",
        json={
            "flag": "checkout-redesign",
            "context": {"key": "user-1", "role": "staff"},
            "environment": "production",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["reason"] == "TARGET_MATCH" or body["reason"] == "RULE_MATCH"
    assert body["value"] is True


def test_evaluate_all(client):
    body = client.post(
        "/api/v1/evaluate-all", json={"context": {"key": "u"}, "environment": "production"}
    ).json()
    assert "checkout-redesign" in body["evaluations"]


def test_toggle_and_audit(client):
    response = client.post(
        "/api/v1/flags/beta-banner/toggle",
        json={"environment": "production", "enabled": True},
    )
    assert response.status_code == 200
    assert response.json()["states"]["production"]["enabled"] is True
    audit = client.get("/api/v1/flags/beta-banner/audit").json()
    assert any(item["action"] == "flag.state.updated" for item in audit["results"])


def test_create_flag_validation(client):
    response = client.post(
        "/api/v1/flags",
        json={"key": "Bad Key", "name": "x", "variations": [{"index": 0, "value": True}]},
    )
    assert response.status_code == 422


def test_create_flag_and_evaluate(client):
    response = client.post(
        "/api/v1/flags",
        json={
            "key": "new-flag",
            "name": "New",
            "variations": [{"index": 0, "value": "a"}, {"index": 1, "value": "b"}],
            "environments": {
                "production": {
                    "enabled": True,
                    "defaultVariation": 0,
                    "fallthrough": {"variation": 1},
                }
            },
        },
    )
    assert response.status_code == 201
    eval_response = client.post(
        "/api/v1/evaluate",
        json={"flag": "new-flag", "context": {"key": "u"}, "environment": "production"},
    )
    assert eval_response.status_code == 200
    assert eval_response.json()["value"] == "b"


def test_stats(client):
    body = client.get("/api/v1/stats").json()
    assert "evaluations" in body
    assert body["flags"] == 5


def test_security_headers(client):
    response = client.get("/api/v1/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "content-security-policy" in response.headers


def test_no_cdn_in_index(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "http://" not in response.text or "http://127" in response.text
    # no script src to external domains
    assert "<script src=\"http" not in response.text


def test_keys_flow(client):
    # open mode: create first key (admin not required because open mode)
    created = client.post("/api/v1/keys", json={"name": "sdk", "scope": "sdk"}).json()
    assert "key" in created
    plaintext = created["key"]
    # now key-required mode
    # health is unauthenticated
    assert client.get("/api/v1/health").status_code == 200
    # without key, flags should 401
    assert client.get("/api/v1/flags").status_code == 401
    # with key, works
    r = client.get("/api/v1/flags", headers={"X-API-Key": plaintext})
    assert r.status_code == 200
    # sdk key cannot create flags
    r2 = client.post(
        "/api/v1/flags",
        headers={"X-API-Key": plaintext},
        json={"key": "x", "name": "x", "variations": [{"index": 0, "value": 1}]},
    )
    assert r2.status_code == 403
    # revoke
    revoke = client.delete(
        f"/api/v1/keys/{created['id']}", headers={"X-API-Key": plaintext}
    )
    assert revoke.status_code in (204, 403)
