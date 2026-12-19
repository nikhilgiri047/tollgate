<div align="center">
  <img src="docs/banner.svg" alt="Tollgate banner" width="100%" />
</div>

<p align="center">
  <a href="https://github.com/nikhilgiri047/tollgate/actions/workflows/ci.yml"><img src="https://github.com/nikhilgiri047/tollgate/actions/workflows/ci.yml/badge.svg" alt="CI status" /></a>
  <a href="https://github.com/nikhilgiri047/tollgate/releases"><img src="https://img.shields.io/github/v/release/nikhilgiri047/tollgate?color=7c3aed&label=release" alt="Latest release" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e.svg" alt="MIT license" /></a>
  <img src="https://img.shields.io/badge/runtime-Python%203.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+" />
  <a href="https://github.com/nikhilgiri047/tollgate/stargazers"><img src="https://img.shields.io/github/stars/nikhilgiri047/tollgate?style=social" alt="GitHub stars" /></a>
</p>

<h3 align="center">Self-hosted feature flags with deterministic rollouts, explainable evaluation, and an audit trail.</h3>

<p align="center">Self-hosted feature flags with deterministic progressive rollouts, explainable evaluation, and a full audit trail in one Python service.</p>

<p align="center">
  <a href="#quick-start"><strong>Quick start</strong></a> &middot;
  <a href="#key-features"><strong>Features</strong></a> &middot;
  <a href="#how-it-works"><strong>How it works</strong></a> &middot;
  <a href="https://github.com/nikhilgiri047/tollgate/discussions"><strong>Discussions</strong></a>
</p>

<p align="center">
  <img src="docs/screenshots/overview.png" alt="Tollgate dashboard" width="100%" />
</p>

## Why Tollgate?

Shipping code and shipping it to users are different decisions. Tollgate separates them: a flag wraps a code path, targeting decides who sees it, and the audit trail records who changed what and when. Most teams ship flags and code together; Tollgate lets you roll out features gradually and trace every change.

| | Tollgate | Typical alternative |
| --- | :---: | :---: |
| Deterministic rollout buckets | Yes | Random per request |
| Explains why a user matched | Yes | Result only |
| Audit trail built in | Yes | Separate logging |

## Who it's for

- Teams doing progressive rollouts and A/B tests
- Platform engineers managing feature flags in-house
- Teams that need an audit trail for every change

## Key features

- Deterministic progressive rollouts (10% to 25% only ever adds users)
- Explainable evaluation: see why a user gets a flag
- Full audit trail of changes: who, what, when
- One service, one SQLite file — no cloud account
- Seed data and local dashboard
- Light and dark themes, strict CSP

## Quick start

**Requirements:** Python 3.10+. Python standard library only.

```bash
python -m pip install -e ".[dev]"
tollgate serve
# open http://127.0.0.1:8000
```

A local dashboard opens with flags, rollout percentages, and the audit log.

## Usage

```bash
tollgate serve
python -m pytest tests -q
```

## How it works

The analysis is deterministic and explainable. Core building blocks:

- Hash-based deterministic bucketing
- Explainable rule evaluation
- Append-only audit trail

Every result is computed locally. No cloud calls, no telemetry, no hidden heuristics.

## Documentation

- [`docs/`](docs/) — architecture, API, and benchmarks (API.md, BENCHMARKS.md, DESIGN.md)
- [PRIOR_ART.md](PRIOR_ART.md) — prior art and where this project adds value
- [SECURITY.md](SECURITY.md) — how to report a vulnerability
- [CONTRIBUTING.md](CONTRIBUTING.md) — development setup and pull request rules
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community standards

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first, run the test suite, and keep changes focused.

## License

MIT &copy; [nikhilgiri047](https://github.com/nikhilgiri047/tollgate). See [LICENSE](LICENSE).
