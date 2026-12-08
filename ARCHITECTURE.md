# Architecture

```
┌──────────────┐     ┌─────────────────────────────────────┐
│  Browser UI  │────▶│  FastAPI  (src/tollgate/main.py)     │
│  static/*    │◀────│  Guard middleware (CSP, rate limit)  │
└──────────────┘     └────────────┬────────────────────────┘
                                  │
                  ┌───────────────┼────────────────┐
                  ▼               ▼                ▼
            ┌──────────┐   ┌────────────┐   ┌──────────────┐
            │  routes  │   │  evaluator │   │  bucketing   │
            │ api/     │   │ (pure)     │   │ murmur3_32   │
            └────┬─────┘   └─────┬──────┘   └──────────────┘
                 │               │
                 ▼               ▼
            ┌────────────────────────────┐
            │  Store (cache + audit)     │
            │  db.py (sqlite, WAL)       │
            └────────────────────────────┘
```

## Modules

- `models.py` — dataclasses for Flag, FlagState, Variation, Rule, Condition, Serve, Rollout, Evaluation. JSON (de)serialisation lives here.
- `validate.py` — structural validation run before every write.
- `bucketing.py` — MurmurHash3 x86-32, bucket computation, weighted selection. Pure.
- `conditions.py` — attribute targeting. Pure.
- `evaluator.py` — evaluation order and reason selection. Pure, no I/O.
- `db.py` — SQLite connection, schema, transactions.
- `store.py` — persistence, audit trail, in-process cache, API keys.
- `security.py` — key generation, digest, scopes, rate limiter.
- `seed.py` — demo catalogue.
- `metrics.py` — process-lifetime counters.
- `api/schemas.py` — pydantic request models.
- `api/routes.py` — REST endpoints.
- `main.py` — app factory, middleware, static mount.
- `cli.py` — command line entry point.

## Data flow (evaluation)

1. `POST /api/v1/evaluate` → `routes.evaluate_one`.
2. Store cache lookup for the flag (dropped on every write).
3. `evaluator.evaluate(flag, environment, context)` — pure.
4. Metrics counter incremented.
5. Evaluation JSON returned.

## Storage layout

- `flags` — one row per flag (metadata + variations as JSON).
- `flag_states` — one row per (flag, environment) with the targeting document as JSON.
- `environments` — name, salt (per-environment bucketing independence).
- `api_keys` — id, name, scope, digest.
- `audit` — append-only trail.

## Concurrency

Single SQLite connection behind an `RLock`, WAL journal mode. Evaluation reads never block on writes beyond the lock acquisition (microseconds). No second writer process by design.
