# ADR-0002: Authority is an authenticated GitHub object, bound to an exact head

**Status:** proposed (2026-12-04)

## Context

`approved_by` strings are typed by agents and stored in files the agents write (audit A-3.5).
The `review` block is deliberately outside the contract hash (B-07), so it can never carry
authority.

## Decision

A contract and lease are **authorized** exactly when the lease file reached the base branch
through a merged PR on which:

1. a login listed as **owner** in the base-branch config posted an `APPROVED` review;
2. that review's `commit_id` equals the PR's final head (the head that was merged);
3. the review wasn't dismissed;
4. the PR author is not that owner login (no self-approval). GitHub also forbids this.

The verifier, `lease_check`, establishes this through the API with a read-only token:
- the commit on the base that last changed the lease file;
- the PR associated with that commit;
- that PR's reviews.

The ruleset makes the same rule mandatory at merge time:
- require code-owner review for `.rizzline/**`;
- dismiss stale approvals;
- require approval of the most recent push.

The lease PR's head contains the contract (named by its hash, so it includes the RED and the
scope), the lease (repository, branch, expiry) and nothing else. Approving that head approves
exactly that operation.

**Invalidation:**
- **A change to the contract or lease:** a new file or edit, which needs a new PR and a new
  approval.
- **Expiry:** `expires_at` has passed.
- **Revocation:** the lease is deleted, or `"revoked": true` lands on the base through an owner
  approval.
- **Fork mismatch:** the PR's head repository isn't the base repository.

Owner lines typed in chat or posted in the channel stay as **coordination records**: useful
intent, not authority.

## Alternatives considered

| Alternative | Why not |
|---|---|
| Owner signs approval lines with SSH or GPG | Strong, but adds key management for the owner and a verifier for signatures. Reconsider for strict cross-platform use in Phase 4. |
| Owner comment in the channel naming the hash | Authenticated, but not bound to the head that lands the lease. Usable as a fallback where the plan can't require code-owner review. |
| Keep the string, plus convention | That is the vulnerability. |

## Consequences

- **The agent must run under its own login.** Shared-identity solo setups can't produce
  authorization, so they're capped at the advisory profile (B-01).
- **Verification needs read API access in CI.** The default `GITHUB_TOKEN` with
  `pull-requests: read` is enough.
