# Concepts

The factory turns an owner's intent into merged code through a fixed chain:

```
card ─▶ contract ─▶ RED ─▶ owner line ─▶ freeze ─▶ lease PR ─▶ slice PR ─▶ merge
           │          │         │            │          │           │
         what &     failing   approval    hash +     branch +    code that
         how known  tests     typed by    manifest   scope on    turns RED
                    first     the owner   pinned     main        GREEN
```

Each link exists because skipping it once cost real time or real safety.

## Roles

| Role | Does | Never does |
|---|---|---|
| **Owner** | Approves contracts, policy, gates, deploys, deletions; decides escalations | Is impersonated, inferred or paraphrased |
| **Outside reviewer** (you) | Verifies everything; authors contracts, REDs and slices; merges within grants; drives the coordinator | Approves their own work; writes their own grants |
| **Coordinator** | Dispatches work to coding agents, freezes contracts, keeps the persistent store, requests independent reviews, runs host operations | Merges; decides policy |
| **Coding agents** ("workers") | Make a RED pass inside a lease | Touch frozen tests or files outside the lease |
| **Independent review host** | Reviews one PR at one exact head, from a model family different from the author's | Sees authority in PR text; merges |

One agent can hold more than one role over time, but never two roles on the same change. Whoever
authored a change is never its independent reviewer.

## Artifacts

**Card.** A unit of work on the board. A card is *ready* when its intent is clear. It is only
*dispatchable* when a frozen contract and a merged lease exist for it. Watch the gap between the
two: a full board with nothing dispatchable means the factory has stalled while looking busy.

**Contract.** A JSON document that says what will be true when the work is done:
- the outcome;
- acceptance criteria, each mapped to named tests;
- the interfaces that change;
- the scope (which files may change, which are frozen, which are prohibited);
- the base it builds on;
- the RED commit.

Its identity is its hash: the sha256 of the canonical JSON with the `review` block removed. Any
edit, however small, makes a new contract. See `contracts.md`.

**RED.** One commit, on its own branch, whose parent is the contract's declared base. It adds
only test files. At the RED, the tests for new behaviour fail and the regression guards pass.
Once the contract is approved, the RED's test files are frozen byte for byte.

**Owner line.** The approval text the owner types, naming the contract id, its hash, and the RED
commit and branch. It is stored verbatim in the contract's `review.approved_by` and in the
lease. See `authority.md`.

**Freeze.** The coordinator records the contract, with the owner line, in its persistent store.
It also records a manifest of the test ids collected at the RED. The gate later recomputes the
manifest. A test that was renamed, dropped or added breaks the pin.

**Lease.** A small JSON file, merged to the main branch through its own reviewed PR. It names
one branch, one contract hash and the contract's scope. It is what lets a slice PR on that
branch pass the gate. One lease names one branch, so a fix round on a new branch has no lease
and fails.

**Slice.** The PR that makes the RED pass. It lives on the leased branch and changes only the
lease's assigned files. Its test files are blob-identical to the RED's.

**Head.** The exact commit sha a PR points at right now. Reviews, checks and approvals attach to
a head. A new push makes every one of them stale.

## Where things live

The convention in every factory repository:

| Path | Holds |
|---|---|
| `.rizzline/config.json` | roles, repos, the channel, required checks (control repo only) |
| `.rizzline/contracts/<sha256>.json` | frozen contracts, named by their hash |
| `.rizzline/leases/<id>.json` | leases: `branch`, `contract_sha256`, `approved_by`, `scope` |
| `.rizzline/scripts/` | the pinned gate scripts the `rizzline-scope` workflow runs from the base |

## Gates

A *gate* is any required check that can refuse a merge. A healthy factory has at least these:

- **lease-tamper:** a slice may change only its lease's assigned files, its frozen tests must be
  unchanged, and its branch must match the lease. A non-slice PR (policy, docs, a lease landing,
  config) needs an independent APPROVE at its exact head instead.
- **secret scan** over full history.
- **lint ratchet:** new findings above a committed baseline fail.
- **the test suite,** including the frozen RED tests.
- **owner-held:** a label the owner can set to stop any PR.

You never weaken a gate to get a change through. When a gate is wrong, the fix is a contract or
a policy change, approved by the owner like any other.
