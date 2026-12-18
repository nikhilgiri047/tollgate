# Tollgate

Self-hosted feature flags.

One binary. One SQLite file. No cloud account.

## What it does

Self-hosted feature flags with deterministic progressive rollouts, explainable evaluation and an audit trail. One binary, one SQLite file, no cloud account. A flag wraps a code path, targeting decides who sees it, and the audit trail records who changed what and when. Rollouts are deterministic and monotonic, so ramping 10% → 25% only ever adds users.

## Quick start

```text
$ tollgate serve
```

Then open http://127.0.0.1:8000.

## Key features

- Deterministic progressive rollouts
- Explainable evaluation
- Audit trail of all changes
- One binary, one SQLite file
- Light and dark themes, strict CSP

## Why it matters

Shipping code and shipping it to users are different decisions. Tollgate separates them: a flag wraps a code path, targeting decides who sees it, and the audit trail records who changed what and when.

## License

MIT
