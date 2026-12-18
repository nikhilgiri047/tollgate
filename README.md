# Tollgate

![tests](https://img.shields.io/badge/tests-?%20passing-brightgreen)
![runtime deps](https://img.shields.io/badge/runtime%20deps-0-blue)
![network](https://img.shields.io/badge/network-offline-lightgrey)
![license](https://img.shields.io/badge/license-MIT-green)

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

## Contributing
See CONTRIBUTING.md.

Shipping code and shipping it to users are different decisions. Tollgate separates them: a flag wraps a code path, targeting decides who sees it, and the audit trail records who changed what and when.

## License

MIT
