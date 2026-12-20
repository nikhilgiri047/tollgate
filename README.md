# tollgate

> **Most flag tools ship code and flags together. Tollgate separates them.**

Self-hosted feature flags with deterministic progressive rollouts, explainable evaluation, and a full audit trail in one Python service. Zero dependencies. Runs entirely offline.

**Who it's for:** teams doing progressive rollouts and A/B tests, platform engineers managing feature flags in-house, and teams that need an audit trail for every change.

<p align="center">
  <a href="https://github.com/nikhilgiri047/tollgate/actions/workflows/ci.yml"><img src="https://github.com/nikhilgiri047/tollgate/actions/workflows/ci.yml/badge.svg" alt="CI status" /></a>
  <a href="https://github.com/nikhilgiri047/tollgate/releases"><img src="https://img.shields.io/github/v/release/nikhilgiri047/tollgate?color=7c3aed&label=release" alt="Latest release" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e.svg" alt="MIT license" /></a>
  <img src="https://img.shields.io/badge/runtime-Python%203.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/dependencies-zero-0ea5e9" alt="Zero dependencies" />
</p>

<p align="center">
  <img src="docs/screenshots/overview.png" alt="Tollgate dashboard: feature flags, rollout percentages, and audit trail" width="100%" />
</p>

### The 3 rollout strategies

Add a flag and receive:

- **10% rollout** — start small, never add users unpredictably
- **25% rollout** — moderate expansion with controlled growth
- **Full rollout** — 100% after validated incremental steps

### What you'll get

Manage feature flags and receive:

- **Deterministic progressive rollouts** — 10% to 25% only ever adds users
- **Explainable evaluation** — see why a user gets a flag
- **Full audit trail** — who changed what and when, in one SQLite file
- **One service, one SQLite file** — no cloud account needed
- **Seed data and local dashboard**
- **Light and dark themes** and strict CSP

## Contents

- [Why tollgate?](#why-tollgate)
- [Key features](#key-features)
- [Quick start](#quick-start)
- [Example output](#example-output)
- [The 3 rollout strategies](#the-3-rollout-strategies)
- [How it works](#how-it-works)
- [API](#api)
- [Dashboard](#dashboard)
- [Limitations](#limitations)
- [Documentation](#documentation)
- [FAQ](#faq)
- [Getting help](#getting-help)
- [Contributing](#contributing)
- [License](#license)
- [Roadmap](#roadmap)

## Why tollgate?

Shipping code and shipping it to users are different decisions. Tollgate separates them: a flag wraps a code path, targeting decides who sees it, and the audit trail records who changed what and when. Most teams ship flags and code together; Tollgate lets you roll out features gradually and trace every change.

| | Tollgate | Typical alternative |
| --- | :---: | :---: |
| Deterministic rollout buckets | Yes | Random per request |
| Explains why a user matched | Yes | Result only |
| Audit trail built in | Yes | Separate logging |
| One service, one SQLite file | Yes | Cloud account or separate service |

## Key features

- Deterministic progressive rollouts (10% to 25% only ever adds users)
- Explainable evaluation: see why a user matched
- Full audit trail of changes: who, what, when
- One service, one SQLite file — no cloud account
- Seed data and local dashboard
- Light and dark themes, strict CSP

## Quick start

**Requirements:** Python 3.10+. Python standard library only.

1. Install:

   ```bash
   python -m pip install -e .[dev]
   ```

2. Start the service:

   ```bash
   tollgate serve
   ```

   A local dashboard opens at http://127.0.0.1:8000 with flags, rollout percentages, and the audit log.

3. Run tests:

   ```bash
   python -m pytest tests -q
   ```

## Example output

```
Tollgate v1.0.0
Dashboard: http://127.0.0.1:8000
Active flags: 3

Rollout progress:
  flag-welcome-mat: 10% → 25% → 100% (3 stages, 5 days each)
  flag-new-checkout: 0% → 10% → 25% → 100% (4 stages)

Audit trail:
  User admin added flag "flag-welcome-mat" at 2024-01-15 10:00 UTC
  User admin updated rollout 10% → 25% at 2024-01-16 14:30 UTC
  Request user@company.com flagged as "on" via hash 5d41402abc4b2a76b9719d911017c592

Explainable evaluation:
  Request user@company.com flag: "on"
  Why: hash(user@company.com) % 10 < 1 (10% rollout bucket)
```

## The 3 rollout strategies

**10% rollout** — start small, never add users unpredictably. Hash-based bucketing ensures deterministic allocation. 10% of users see the flag on first deployment; 25% after validated; 100% after all stages complete.

**25% rollout** — moderate expansion with controlled growth. Same deterministic bucketing at 25% allocation. Safe middle ground between 10% and full.

**Full rollout** — 100% after validated incremental steps. Reach 100% only after 10% and 25% stages have been running successfully.

## How it works

The analysis is deterministic and explainable. Core building blocks:

- Hash-based deterministic bucketing
- Explainable rule evaluation
- Append-only audit trail in SQLite

Every result is computed locally. No cloud calls, no telemetry, no hidden heuristics.

## API

```python
from tollgate import Flag, evaluate, audit

# Create a flag
flag = Flag(name="welcome-mat", rollout_stages=[10, 25, 100])

# Evaluate for a user
result = evaluate(flag, "user@company.com")
print(result.on, result.reason)

# Audit change
audit.log("admin", "update", "rollout", "10% → 25%")

# List all changes
changes = audit.history(flag.name)
print(changes)
```

Advanced helpers are available on the same instance: `getFlags, getAuditTrail, getRolloutStats, getActiveFlags`.

## Dashboard

The local dashboard (`ui/dashboard.html`) shows feature flags, rollout percentages, and audit trail. It supports light and dark themes. It runs fully offline: no CDNs, no network calls.

## Limitations

- Input must be flag configurations.
- Rollout stages follow fixed percentages (10%, 25%, 100%); custom stages are not supported.
- Audit trail stores changes in SQLite; export formats are limited.
- The dashboard shows sample data; manage your own flags to see real rollout data.

## Documentation

- [`docs/`](docs/) — architecture, API, and benchmarks (API.md, BENCHMARKS.md, DESIGN.md)
- [PRIOR_ART.md](PRIOR_ART.md) — prior art and where this project adds value
- [SECURITY.md](SECURITY.md) — how to report a vulnerability
- [CONTRIBUTING.md](CONTRIBUTING.md) — development setup and pull request rules
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community standards

## FAQ

**Does it run in a browser?** The dashboard is plain HTML/CSS/JS and works offline. The tollgate engine runs on Python.

**Can I use it in CI?** Yes. Call the API functions in a Python script and fail the build on rollout failures.

**Does it send data anywhere?** No. All computation runs on your machine.

**Why not just use a SaaS flag provider?** SaaS flag providers require a subscription and send data externally. Tollgate runs locally with one SQLite file and zero dependencies.

## Getting help

- Open an [issue](https://github.com/nikhilgiri047/tollgate/issues) for bugs or feature requests.
- Start a [discussion](https://github.com/nikhilgiri047/tollgate/discussions) for questions.
- See [SECURITY.md](SECURITY.md) to report a vulnerability privately.

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first, run the test suite, and keep changes focused.

```bash
python -m pip install -e .[dev]
python -m pytest tests -q
```

## License

MIT &copy; [nikhilgiri047](https://github.com/nikhilgiri047/tollgate). See [LICENSE](LICENSE). This project is free to use, modify, and distribute.

## Roadmap

- [ ] GitHub Action for CI flag testing
- [ ] More rollout strategies (5%, 15%, custom percentages)
- [ ] VS Code extension with inline evaluation
- [ ] Integration with CI/CD pipelines

## Star this repo

If tollgate helps you manage feature flags reliably, please star the repo. It helps others discover the project.

## Star history

<p align="center">
  <a href="https://star-history.com/#nikhilgiri047/tollgate&Date"><img src="https://api.star-history.com/svg?repos=nikhilgiri047/tollgate&type=Date" alt="Star history chart" width="600" /></a>
</p>
