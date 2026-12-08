# Design

## Why a flag service

The workspace already contains a search engine (`quarry`) and an IaC security scanner
(`iac-auditor`). The third leg of a deployable platform is progressive delivery: shipping
code without shipping it to everyone. Tollgate is that leg, kept small enough to
self-host on a laptop.

## Bucketing

Progressive delivery only works if a context keeps its answer while a percentage ramps
up. Every production flag system solves this the same way: hash a stable set of inputs
once, map the hash onto a fixed bucket range, and let a rollout be a prefix of that
range. Because the range is a prefix, 10% → 25% only *adds* contexts; nobody who already
had the feature loses it.

What goes into the hash matters:

- the flag key, so two flags at 10% do not select the same 10% of users;
- the environment's salt, so staging and production are independent;
- the context's bucketing key (`key` by default), so the answer is stable per user.

The inputs are JSON-encoded rather than concatenated, because `json.dumps(["a","bc"])`
and `json.dumps(["ab","c"])` are different strings while `"a"+"bc"` and `"ab"+"c"` are
the same.

Algorithm: MurmurHash3 x86-32 (Austin Appleby), the same family LaunchDarkly, Unleash
and flagd use. Implemented in `src/tollgate/bucketing.py` with no third-party
dependency; `tests/test_bucketing.py` checks it against published vectors
(`murmur3_32(b"") == 0`, `murmur3_32(b"hello") == 0x248BFA47`).

Bucket range: 0–99,999. Weights are expressed in the same units and must sum to 100,000,
so a 25% rollout is `weight: 25000`.

**Monotonicity invariant**: raising a weight never removes a context from that variation.
Proved by `test_monotonic_prefix` over all 100,000 buckets.

**One bucket per evaluation**: the bucket is computed once and reused by every rule and
by the fallthrough. Recomputing it per rule with the rule id mixed in would make a user
fall out of rule 1 and into a different band of rule 2 when the rules change — exactly
the reshuffle progressive delivery exists to avoid.

## Evaluation order

1. flag missing → `FLAG_NOT_FOUND`
2. flag disabled → `FLAG_OFF`
3. individual override → `TARGET_MATCH`
4. first matching rule → `RULE_MATCH`
5. fallthrough → `FALLTHROUGH`

A kill switch must beat everything, an explicit exception must beat a rule, and a rule
must beat the fallthrough. Every result carries the reason and, when bucketing was
involved, the bucket itself, so a support ticket can be answered with "bucket 41234 is
inside the first 25%".

## Conditions

Attribute lookup walks dotted paths (`account.plan`), so nested contexts work without
flattening. Comparison is numeric when both sides parse as numbers, case-insensitive for
strings, and a list-valued attribute matches when any element matches. An operator that
cannot be applied is a non-match, never an exception — a misconfigured rule must not take
the caller's request down.

## Persistence

SQLite with WAL and a single connection guarded by a lock. Flag evaluation is a read
path measured in microseconds and the write path is a human clicking a toggle, so a
single serialised writer costs nothing while removing an entire class of "database is
locked" behaviour. A pooled connection would be the right move at a different scale.

Targeting documents are stored as JSON next to a small relational skeleton, so a rename
does not rewrite every environment's rules. Reads are cached in-process and the whole
cache is dropped on every write.

Counters are process-lifetime and in memory: writing a row per evaluation would make the
evaluate endpoint a disk-bound write path for a chart nobody reads at that resolution.

## Security

Keys are stored only as `sha256(pepper + key)`. The pepper lives in the environment, so
a stolen database file cannot be replayed against the API. Two scopes: `admin`
(everything, including key management) and `sdk` (evaluate and read flags). With no keys
configured the server runs in open development mode, which the log line and the UI badge
state explicitly.

CSP: `default-src 'self'`, no inline script, no third-party origin. The UI is one local
stylesheet and one local module, so a strict policy costs nothing.

CORS is closed unless `TOLLGATE_CORS_ORIGINS` names an origin.

## Frontend

A three-column layout: flag rail, stage, trace panel. Warm paper in light mode, deep
signal board in dark. System fonts only (a serif display face and a monospace for keys
and values), so nothing is fetched. Motion: 220ms transitions with a `cubic-bezier(.2,.7,.2,1)`
easing, staggered reveals via `--i`, skeletons with a shimmer. Keyboard-first: `j`/`k`
navigate, `/` searches, `t` toggles theme, `e` evaluates, `?` opens help, `Esc` closes.
`prefers-reduced-motion` disables animation. Usable at 360px with no horizontal
overflow.

## Research

- LaunchDarkly, "Percentage rollouts":
  https://launchdarkly.com/docs/home/releases/percentage-rollouts
- Unleash, "Stickiness":
  https://docs.getunleash.io/concepts/stickiness
- Flagsmith, "Rollout by percentage":
  https://docs.flagsmith.com/basic-features/managing-features#rollout-by-percentage
- Cloudflare Flagship, "Percentage rollouts":
  https://developers.cloudflare.com/flagship/targeting/percentage-rollouts
- MurmurHash3 (Austin Appleby): https://github.com/aappleby/smhasher
- FastAPI: https://fastapi.tiangolo.com
- Starlette middleware: https://www.starlette.io/middleware/
- SQLite WAL: https://www.sqlite.org/wal.html
- OWASP CSP: https://cheatsheetseries.owasp.org/cheatsheets/Content_Security_Policy_Cheat_Sheet.html
- web.dev, "prefers-reduced-motion": https://web.dev/prefers-reduced-motion/
