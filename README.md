# Tollgate

Self-hosted feature flags with deterministic progressive rollouts, explainable
evaluation and an audit trail. One binary, one SQLite file, no cloud account.

```text
$ tollgate serve
```

Then open http://127.0.0.1:8000.

## Why

Shipping code and shipping it to users are different decisions. Tollgate separates
them: a flag wraps a code path, targeting decides who sees it, and the audit trail
records who changed what and when. Rollouts are deterministic and monotonic, so
ramping 10% → 25% only ever *adds* users.

## Features

- Deterministic bucketing (MurmurHash3 x86-32), one bucket per evaluation, monotonic
  rollouts.
- Attribute targeting with dotted paths, numeric and case-insensitive comparison.
- Individual overrides (pin a user to a variation).
- Evaluation reasons: `FLAG_NOT_FOUND`, `FLAG_OFF`, `TARGET_MATCH`, `RULE_MATCH`,
  `FALLTHROUGH`, `ERROR`. Every result carries the bucket.
- Per-environment configuration (production / staging / development out of the box).
- Audit trail for every change.
- Scoped API keys (`admin`, `sdk`); open development mode when no keys exist.
- Strict CSP, no external requests, works offline.
- Light and dark themes, keyboard-first UI.

## Quick start

```bash
python -m pip install -e .
tollgate serve
```

Demo flags are seeded on first run. Create your own with the **New flag** button or
`POST /api/v1/flags`.

## CLI

```text
tollgate serve [--host 0.0.0.0] [--port 8000] [--data-dir ./data]
tollgate seed
tollgate flags [--all]
tollgate eval --flag checkout-redesign --environment production --context '{"key":"u","role":"staff"}'
tollgate keys create --name backend-prod --scope sdk
tollgate keys list
tollgate keys revoke <id>
tollgate bucket --flag checkout-redesign --salt production --target user-9
```

## Docker

```bash
docker build -t tollgate .
docker run -p 8000:8000 -v tollgate-data:/data tollgate
```

Or `docker compose up`.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `TOLLGATE_DATA_DIR` | `data` | Directory for the database |
| `TOLLGATE_DATABASE` | `$DATA_DIR/tollgate.db` | SQLite file path |
| `TOLLGATE_PEPPER` | generated | Pepper for API key digests |
| `TOLLGATE_SEED_DEMO` | `true` | Seed the demo catalogue on first run |
| `TOLLGATE_RATE_LIMIT` | `600` | Requests per minute per identity |
| `TOLLGATE_CORS_ORIGINS` | (none) | Comma-separated allowed origins |
| `TOLLGATE_MAX_BODY_BYTES` | `1000000` | Request body ceiling |

## Walk-through

1. Open the UI. `checkout-redesign` is on in production with a 25% rollout.
2. Enter `{"key":"user-1","role":"staff"}` in the playground and evaluate: `TARGET_MATCH`.
3. Enter `{"key":"user-4"}`: `FALLTHROUGH` with a bucket; ramp the rollout and watch
   the bucket stay inside the band.
4. Flip `beta-banner` on: every other flag is untouched.

## Development

```bash
python -m pip install -e ".[dev]"
PYTHONPATH=src pytest tests -q
PYTHONPATH=src ruff check src tests
python scripts/benchmark.py
```

## License

MIT. See `LICENSE`.
