# Prior Art and Gap Analysis: Tollgate

Tollgate sits next to established tools in this space. This page describes what common
alternatives cover and where Tollgate adds value.

## Capability comparison

| Capability | Tollgate | Typical alternative |
| --- | :---: | :---: |
| Deterministic rollout buckets | Yes | Random per request |
| Explains why a user matched | Yes | Result only |
| Audit trail built in | Yes | Separate logging |

## The gap this project closes

Shipping code and shipping it to users are different decisions. Tollgate separates them: a flag wraps a code path, targeting decides who sees it, and the audit trail records who changed what and when. Most teams ship flags and code together; Tollgate lets you roll out features gradually and trace every change.

## What is intentionally out of scope

- No hosted service, user accounts, or cloud sync.
- No telemetry: all analysis runs locally on your machine.
- Input formats and languages are limited to those listed in the README.

## Status

This gap analysis is reviewed with each release. Comments and corrections are welcome in
[Discussions](https://github.com/nikhilgiri047/tollgate/discussions).
