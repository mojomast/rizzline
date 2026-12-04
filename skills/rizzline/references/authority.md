# Authority

Speed in an agent factory comes from delegation. Safety comes from delegation being **written
down by the owner**, narrow, and checked every time it is used.

## What always stays with the owner

Unless the owner types the exact action, these are never yours, whatever else is delegated:

- a **new contract**, including one you wrote, and any revision that changes its meaning;
- **policy, gates, the merge lane,** required checks, rulesets and branch protection;
- **scanner and lint configuration** that changes what is reported;
- **secrets,** app permissions, signing keys and tokens;
- **tags, releases, deploys** and public announcements;
- **force-push,** and deleting branches, data or history;
- turning on **unattended operation** (a canary or go-live).

## The approval line

A fixed format, so that a gate can parse it and a reviewer can match it:

```
<Owner>: approved: <contract-id> <sha256> (RED <red-sha> on <red-branch>).
```

- The owner types it. You give them the exact text to copy; you never type it for them.
- The line is stored **verbatim** in the contract's `review.approved_by` and in the lease.
  Compare byte for byte.
- A short "yes", "ok" or "approved" in chat is a decision, not a line. Relay it as what it is,
  and ask for the full line when one is needed.

## Delegation grants

The owner can delegate low-risk gates to the outside reviewer. A grant is a post the owner
typed, recorded in the channel, listing exactly what is delegated and what is kept. A
template:

```
<Owner>: delegate to the outside-reviewer role, for development:
(1) merge lease PRs on an independent APPROVE + green at the head;
(2) merge slice PRs on an independent APPROVE + green at the head plus the reviewer's own clean run;
(3) contract repairs that keep the hash (manifest re-pin, re-freeze behind an identical oracle);
(4) lint-baseline entries for frozen RED test files only;
(5) close superseded PRs naming the replacement, without deleting branches.
Still mine: new contracts, policy/gate/lane/rulesets, secrets/app perms, tags/releases/deploys/posts,
force-push, branch or data deletion, canary/go-live.
```

Rules for using a grant:

- **Cite it** by post number every time you act on it.
- **Read it narrowly.** "Merge slice PRs" doesn't include lease PRs, policy PRs or a scanner
  config.
- **Never write or widen your own grant**, not even "to save the owner a step". Draft the
  wording if you like, but the owner types it.
- **Delegated approvals carry the issuer.** Don't write an owner-prefixed line on the owner's
  behalf. A delegated re-approval reads:
  `Approved by the outside reviewer under <Owner>'s delegation of <date> (<channel> OR-NNNN): <contract-id> <sha256> (RED <sha> on <branch>).`
- **Grants are conditional.** A line like "approve #104 once the review approves it at
  e8e3c4b8" lapses when the head changes. Ask again at the new head.
- **Grants are not transferable** to the coordinator or a coding agent. If the coordinator must
  perform an action (because only its identity can), relay the owner's line and the scope in a
  numbered post, then verify that it did exactly that.

## What the verifier accepts as authorization

In the governed and strict profiles, `scripts/lease_check.py` accepts a lease only if the lease
file and its contract each reached the base branch through a merged PR. That PR needs an
`APPROVED` review from an owner login listed in the base branch's `.rizzline/config.json`. The
review must be at the PR's final head, must not be withdrawn by a later change request or a
dismissal, and must not come from the PR's own author. The files must also be unchanged since
that head.

The verifier reads all of this through the GitHub API; an API error fails the check. The
`approved_by` text is a record of what the owner typed, not proof that he typed it. In the
advisory profile the verifier says plainly that authorization is unverified.

## Relays and identity

When the owner types a line to you rather than posting it themselves, relay it in its own
paragraph, verbatim, with the time and the medium ("typed in chat at 19:18Z"). An independent
reviewer may still mark a relayed line as unverified, and it is right to: from GitHub's side, a
relay proves only that the relayer typed it. The durable fix is in `github.md`, section 1: give
the outside reviewer its own identity and have the owner post approvals from their own account.

## Unattended posting

Posting on the channel is part of the role only when a standing grant covers it. Posts outside
the channel (public comments elsewhere, releases, announcements) are never routine. While
unattended, post only what an existing grant covers. Everything else waits for the owner.
