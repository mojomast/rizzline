# ADR-0001: Enforcement belongs to the platform, not to agents

**Status:** proposed (2026-12-04)

## Context

Every rizzline guarantee at `eb17b0f` depends on agent cooperation, or on a workflow that the PR
it judges can rewrite (audit A-3.1, B-02).

## Decision

The root of enforcement is GitHub:
- **repository rulesets:** required checks, code-owner review, dismiss stale approvals,
  require approval of the most recent push, block force-push and deletion;
- **CODEOWNERS** over the governance paths;
- **base-defined workflows.**

Agents and scripts produce verdicts. Only the platform refuses merges.

The deterministic scripts (the "core") are written so that the same code runs:
- in CI, from the base commit, as the enforced check;
- locally, as diagnostics for a cooperative agent.

## Alternatives considered

| Alternative | Why not (now) |
|---|---|
| An external verification service holding merge rights | More infrastructure, and a new credential to protect. Kept as the *strict* option (a dedicated GitHub App posting a pinned check), not the default. |
| Trusting agent self-reports | Contradicts the governing principle. |
| Org-level required workflows | Need an organization and a plan. Supported where available, not required. |

## Consequences

- Governed and strict profiles need the owner to configure rulesets. Rizzline documents exactly
  what to set, and the doctor verifies it, reporting UNKNOWN where the API can't see.
- Repository admins can always bypass. Agents must never hold admin or a bypass role.
