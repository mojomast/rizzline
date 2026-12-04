# ADR-0004: Advisory, governed and strict are policy profiles, not separate modes

**Status:** proposed (2026-12-04)

## Decision

One codebase. `.rizzline/config.json` names a `profile`. Each check has defined behaviour per
profile, and profiles only get stricter:

| | advisory | governed | strict |
|---|---|---|---|
| Identities | may be shared; **no independent authorization is claimed** | separate logins per role | separate, plus scoped credentials, verified |
| Unleased implementation PR | warn | fail | fail |
| Authorization | channel lines (records only) | owner review on the lease PR (ADR-0002) | the same, plus expiry required |
| Gates | scripts, run as diagnostics | base-defined workflows, ruleset, CODEOWNERS | also a check pinned to its source app; no bypass actors |
| Evidence | agent-run reports are advisory | CI-run, required ids | CI-run, required ids, provenance verified |
| Unknown security state | warn | fail | fail |
| Unattended operation | no | bounded, owner-approved canary | after readiness is verified |

Solo with a shared identity is advisory only, and every tool says so.

## Why not separate modes

Separate code paths duplicate logic and drift apart. Profiles keep one verifier, with
thresholds.
