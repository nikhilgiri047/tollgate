# Tollgate

Self-hosted feature flags. Built for teams who need deterministic progressive rollouts, explainable evaluation, and an audit trail — without a cloud account.

![tests](https://img.shields.io/badge-tests-34%20passing-brightgreen)
![runtime deps](https://img.shields.io/badge/runtime%20deps-0-blue)
![network](https://img.shields.io/badge/network-offline-lightgrey)
![license](https://img.shields.io/badge/license-MIT-green)

Self-hosted feature flags with deterministic progressive rollouts, explainable evaluation and an audit trail. One binary, one SQLite file, no cloud account. A flag wraps a code path, targeting decides who sees it, and the audit trail records who changed what and when. Rollouts are deterministic and monotonic, so ramping 10% → 25% only ever adds users.

## Quick start

```bash
tollgate serve
```

Then open http://127.0.0.1:8000.

## Why it exists

Shipping code and shipping it to users are different decisions. Tollgate separates them: a flag wraps a code path, targeting decides who sees it, and the audit trail records who changed what and when. Most teams ship flags and code together; Tollgate lets you roll out features gradually and trace every change.

## Who it's for

- Teams doing progressive rollouts and A/B tests
- Platform engineers managing feature flags in-house
- Teams who need an audit trail for who changed what and when
- Anyone who wants deterministic feature flags without a SaaS subscription

## Key features

- Deterministic progressive rollouts (10% → 25% only ever adds users)
- Explainable evaluation of why a user gets a flag
- Audit trail of all changes (who, what, when)
- One binary, one SQLite file — no cloud account needed
- Light and dark themes, strict CSP

## Quick start

```bash
tollgate serve
```

Then open http://127.0.0.1:8000.

## CLI

```bash
tollgate serve
tollgate flag create --name "new-feature" --target "user.id = 123" --rollout 10
tollgate flag get "new-feature"
tollgate flag list
tollgate audit list
```

## Security

Open-dev (no keys) for frictionless local use. Once a key exists, reads need `read` scope and writes/CRUD need `admin` (Bearer or `X-API-Key`). Keys are SHA-256 hashed at rest; every mutation is audited.

## Documentation

- `docs/` — feature flag guide, rollout methodology, audit trail guide

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).


## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=nikhilgiri047/tollgate&type=Date)](https://star-history.com/#nikhilgiri047/tollgate&Date)


## Badges

![stars](https://img.shields.io/github/stars/nikhilgiri047/tollgate?style=social)
![forks](https://img.shields.io/github/forks/nikhilgiri047/tollgate?style=social)
![license](https://img.shields.io/github/license/nikhilgiri047/tollgate)
## License

MIT