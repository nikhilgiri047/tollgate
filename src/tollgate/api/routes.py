"""REST API.

Two audiences share this router. The dashboard speaks the admin scope; an application
embeds an sdk key and only calls ``/evaluate`` and ``/flags``. The split is enforced in
``require`` rather than by convention, so an sdk key cannot flip a flag even if a client
guesses the endpoint.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, status

from .. import __version__
from ..evaluator import evaluate
from ..models import DEFAULT_ENVIRONMENT, ModelError
from ..security import digest_key, generate_key, scope_allows
from ..store import Store, StoreError
from .schemas import (
    EnvironmentCreate,
    EvaluateAllIn,
    EvaluateIn,
    FlagCreate,
    FlagPatch,
    KeyCreate,
    StateIn,
    ToggleIn,
)

router = APIRouter(prefix="/api/v1")


# --------------------------------------------------------------------- plumbing
def _store(request: Request) -> Store:
    return request.app.state.store


def _error(code: str, message: str, http_status: int) -> HTTPException:
    return HTTPException(status_code=http_status, detail={"code": code, "message": message})


def _presented_key(request: Request) -> str | None:
    header = request.headers.get("x-api-key")
    if header:
        return header.strip()
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def require(request: Request, scope: str = "sdk") -> str:
    """Authenticate and authorise; returns the actor name for the audit trail."""
    store = _store(request)
    if store.key_count() == 0:
        return "open-dev"  # no keys configured: explicitly open development mode
    presented = _presented_key(request)
    if not presented:
        raise _error(
            "unauthorized", "an API key is required (X-API-Key)", status.HTTP_401_UNAUTHORIZED
        )
    record = store.key_by_digest(digest_key(presented, request.app.state.config.pepper))
    if record is None:
        raise _error("unauthorized", "the API key is not valid", status.HTTP_401_UNAUTHORIZED)
    if not scope_allows(record["scope"], scope):
        raise _error(
            "forbidden",
            f"this key has scope '{record['scope']}', which cannot perform '{scope}' actions",
            status.HTTP_403_FORBIDDEN,
        )
    return f"key:{record['name']}"


def _environment(request: Request, requested: str | None) -> str:
    environment = (requested or DEFAULT_ENVIRONMENT).strip() or DEFAULT_ENVIRONMENT
    if environment not in _store(request).environment_keys():
        raise _error("invalid_environment", f"unknown environment '{environment}'", 400)
    return environment


def _flag_or_404(request: Request, key: str):
    flag = _store(request).get(key)
    if flag is None:
        raise _error("flag_not_found", f"flag '{key}' does not exist", status.HTTP_404_NOT_FOUND)
    return flag


def _handle(callable_, *args, **kwargs):
    try:
        return callable_(*args, **kwargs)
    except StoreError as exc:
        raise _error("conflict", str(exc), status.HTTP_409_CONFLICT) from exc
    except ModelError as exc:
        raise _error("invalid_flag", str(exc), status.HTTP_422_UNPROCESSABLE_ENTITY) from exc


# --------------------------------------------------------------------- service
@router.get("/health", tags=["service"])
def health(request: Request) -> dict[str, Any]:
    store = _store(request)
    return {
        "status": "ok",
        "version": __version__,
        "flags": len(store.list_flags(include_archived=True)),
    }


@router.get("/meta", tags=["service"])
def meta(request: Request) -> dict[str, Any]:
    store = _store(request)
    return {
        "version": __version__,
        "authMode": "open-dev" if store.key_count() == 0 else "key-required",
        "rateLimitPerMinute": request.app.state.config.rate_limit_per_minute,
        "environments": store.environments(),
        "flags": len(store.list_flags(include_archived=True)),
        "features": [
            "deterministic-bucketing",
            "percentage-rollouts",
            "attribute-targeting",
            "individual-overrides",
            "evaluation-reasons",
            "audit-trail",
            "scoped-api-keys",
        ],
    }


@router.get("/environments", tags=["service"])
def list_environments(request: Request) -> dict[str, Any]:
    require(request, "sdk")
    return {"results": _store(request).environments()}


@router.post("/environments", status_code=status.HTTP_201_CREATED, tags=["service"])
def create_environment(payload: EnvironmentCreate, request: Request) -> dict[str, Any]:
    actor = require(request, "admin")
    environment = _handle(_store(request).ensure_environment, payload.key, payload.name)
    _store(request).record(actor, "environment.created", None, payload.key)
    return environment


# --------------------------------------------------------------------- flags
@router.get("/flags", tags=["flags"])
def list_flags(
    request: Request,
    q: str = "",
    include_archived: bool = Query(default=False, alias="includeArchived"),
) -> dict[str, Any]:
    require(request, "sdk")
    flags = _store(request).list_flags(include_archived=include_archived)
    needle = q.strip().casefold()
    if needle:
        flags = [
            flag
            for flag in flags
            if needle in flag.key.casefold()
            or needle in flag.name.casefold()
            or any(needle in tag.casefold() for tag in flag.tags)
        ]
    return {"results": [flag.to_dict() for flag in flags], "count": len(flags)}


@router.post("/flags", status_code=status.HTTP_201_CREATED, tags=["flags"])
def create_flag(payload: FlagCreate, request: Request) -> dict[str, Any]:
    actor = require(request, "admin")
    store = _store(request)
    from ..models import Flag, FlagState

    flag = Flag(
        key=payload.key,
        name=payload.name,
        description=payload.description,
        variations=[item.to_model() for item in payload.variations],
        tags=payload.tags,
        temporary=payload.temporary,
    )
    for environment in store.environment_keys():
        state = payload.environments.get(environment)
        flag.states[environment] = (
            state.to_model(environment) if state else FlagState(environment=environment)
        )
    created = _handle(store.create, flag, actor=actor)
    return created.to_dict()


@router.get("/flags/{key}", tags=["flags"])
def get_flag(key: str, request: Request) -> dict[str, Any]:
    require(request, "sdk")
    return _flag_or_404(request, key).to_dict()


@router.patch("/flags/{key}", tags=["flags"])
def patch_flag(key: str, payload: FlagPatch, request: Request) -> dict[str, Any]:
    actor = require(request, "admin")
    _flag_or_404(request, key)
    updated = _handle(
        _store(request).update_meta,
        key,
        name=payload.name,
        description=payload.description,
        tags=payload.tags,
        temporary=payload.temporary,
        variations=[item.to_model() for item in payload.variations] if payload.variations else None,
        actor=actor,
    )
    return updated.to_dict()


@router.put("/flags/{key}/environments/{environment}", tags=["flags"])
def put_state(key: str, environment: str, payload: StateIn, request: Request) -> dict[str, Any]:
    actor = require(request, "admin")
    _flag_or_404(request, key)
    _environment(request, environment)
    updated = _handle(
        _store(request).set_state, key, payload.to_model(environment), actor=actor
    )
    return updated.to_dict()


@router.post("/flags/{key}/toggle", tags=["flags"])
def toggle_flag(key: str, payload: ToggleIn, request: Request) -> dict[str, Any]:
    actor = require(request, "admin")
    flag = _flag_or_404(request, key)
    environment = _environment(request, payload.environment)
    state = flag.state(environment)
    state.enabled = payload.enabled
    updated = _handle(_store(request).set_state, key, state, actor=actor)
    return updated.to_dict()


@router.post("/flags/{key}/archive", tags=["flags"])
def archive_flag(key: str, request: Request) -> dict[str, Any]:
    actor = require(request, "admin")
    _flag_or_404(request, key)
    return _handle(_store(request).archive, key, True, actor).to_dict()


@router.post("/flags/{key}/restore", tags=["flags"])
def restore_flag(key: str, request: Request) -> dict[str, Any]:
    actor = require(request, "admin")
    _flag_or_404(request, key)
    return _handle(_store(request).archive, key, False, actor).to_dict()


@router.delete("/flags/{key}", status_code=status.HTTP_204_NO_CONTENT, tags=["flags"])
def delete_flag(key: str, request: Request) -> None:
    actor = require(request, "admin")
    _flag_or_404(request, key)
    _handle(_store(request).delete, key, actor=actor)


@router.get("/flags/{key}/audit", tags=["flags"])
def flag_audit(key: str, request: Request, limit: int = 30) -> dict[str, Any]:
    require(request, "sdk")
    _flag_or_404(request, key)
    return {"results": _store(request).audit_log(limit=limit, flag_key=key)}


# --------------------------------------------------------------------- evaluate
@router.post("/evaluate", tags=["evaluation"])
def evaluate_one(payload: EvaluateIn, request: Request) -> dict[str, Any]:
    require(request, "sdk")
    environment = _environment(request, payload.environment)
    flag = _store(request).get(payload.flag)
    result = evaluate(flag, environment, payload.context, flag_key=payload.flag)
    request.app.state.metrics.record(result.flag_key, environment, result.reason, result.variation)
    return result.to_dict()


@router.post("/evaluate-all", tags=["evaluation"])
def evaluate_all(payload: EvaluateAllIn, request: Request) -> dict[str, Any]:
    require(request, "sdk")
    environment = _environment(request, payload.environment)
    store = _store(request)
    metrics = request.app.state.metrics
    results: dict[str, Any] = {}
    for flag in store.list_flags():
        result = evaluate(flag, environment, payload.context)
        metrics.record(result.flag_key, environment, result.reason, result.variation)
        results[flag.key] = result.to_dict()
    return {"environment": environment, "evaluations": results}


# --------------------------------------------------------------------- audit + stats
@router.get("/audit", tags=["audit"])
def audit(request: Request, limit: int = 60, flag: str | None = None) -> dict[str, Any]:
    require(request, "sdk")
    return {"results": _store(request).audit_log(limit=limit, flag_key=flag)}


@router.get("/stats", tags=["audit"])
def stats(request: Request) -> dict[str, Any]:
    require(request, "sdk")
    store = _store(request)
    return {
        "flags": len(store.list_flags()),
        "archived": len(store.list_flags(include_archived=True)) - len(store.list_flags()),
        "environments": len(store.environment_keys()),
        "keys": store.key_count(),
        "evaluations": request.app.state.metrics.snapshot(),
    }


# --------------------------------------------------------------------- keys
@router.get("/keys", tags=["admin"])
def list_keys(request: Request) -> dict[str, Any]:
    require(request, "admin")
    return {"results": _store(request).list_keys()}


@router.post("/keys", status_code=status.HTTP_201_CREATED, tags=["admin"])
def create_key(payload: KeyCreate, request: Request) -> dict[str, Any]:
    actor = require(request, "admin")
    plaintext = generate_key(payload.scope)
    record = _store(request).create_key(
        payload.name, payload.scope, digest_key(plaintext, request.app.state.config.pepper)
    )
    _store(request).record(
        actor, "key.created", None, None, {"id": record["id"], "scope": payload.scope}
    )
    return {**record, "key": plaintext}


@router.delete("/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["admin"])
def revoke_key(key_id: str, request: Request) -> None:
    actor = require(request, "admin")
    if not _store(request).revoke_key(key_id, actor=actor):
        raise _error("key_not_found", f"key '{key_id}' does not exist", status.HTTP_404_NOT_FOUND)
