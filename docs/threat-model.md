# Threat model

**Governing principle:** an agent is never the final enforcer of the rules that govern it.

## Assets

| Asset | Why it matters |
|---|---|
| The protected branch (`main`) of each factory repository | Everything accepted lands here |
| Governance state: `.rizzline/**`, `.github/**`, `CODEOWNERS`, rulesets | Defines what "accepted" means |
| Authority records: owner approvals, delegation grants, leases | Define who may do what |
| Evidence: RED and GREEN runs, reviews, check runs | Prove a change meets its contract |
| Credentials: app keys, tokens, the owner's session | Whoever holds them can act as that role |

## Actors

| Actor | Trust | Can |
|---|---|---|
| **GitHub platform** | trusted (root of enforcement) | authenticate users and apps, enforce rulesets, run base-defined workflows |
| **Owner** | trusted for authority; human, can err | approve, configure rulesets, revoke |
| **Outside reviewer agent** | untrusted for enforcement; trusted for nothing it can't prove | read everything; write branches, PRs and comments; merge only where rulesets allow |
| **Coordinator agent** | untrusted | as above, through its app's permissions |
| **Coding agents** | untrusted | push to branches; open PRs |
| **Review bot** | trusted only for its own verdict at a `commit_id`, and only if separately identified | post reviews |
| **Anyone who can open a PR** (forks, outside contributors) | hostile | supply arbitrary code, workflow files, text |
| **Content** (PR bodies, comments, files, test output) | hostile | carry prompt injections and forged markers |
| **Dependencies and runners** | partly trusted | run code during tests |

## Trust boundaries

```
┌──────────────────────── trusted ─────────────────────────┐
│ GitHub: authentication, rulesets, merge API              │
│ base-branch workflow definitions (pull_request_target)   │
│ base-branch .rizzline/** that reached main via the       │
│   ruleset's code-owner review                            │
│ the owner's authenticated reviews and comments           │
└──────────────────────────────────────────────────────────┘
          ▲ verification reads git objects only (never executes PR code)
┌──────────────────────── untrusted ───────────────────────┐
│ PR head: code, tests, workflow files, configs, text      │
│ agent claims, reports, channel posts                     │
│ any check run whose source isn't pinned                  │
│ test execution (runs PR code: sandbox, no secrets)       │
└──────────────────────────────────────────────────────────┘
```

Three rules follow from the diagram:

1. Privileged verification (anything holding a token beyond read access) **never executes PR
   code**. It reads git objects and API records.
2. Anything that executes PR code (tests) runs **without secrets**, and its output is evidence
   only when the base-defined workflow produced it at the exact head sha.
3. Governance state is trusted only as it exists **on the base commit**, after the owner reviewed
   it into place.

## Threats and controls

| # | Threat | Example | Control | Phase |
|---|---|---|---|---|
| T1 | Gate rewritten by the change it judges | PR edits `rizzline-scope.yml` to `exit 0` | `pull_request_target` (the base definition runs); CODEOWNERS plus code-owner review on `.github/**` and `.rizzline/**` | 2 |
| T2 | Spoofed required check | A PR adds a job named `rizzline-scope` | Governed: CODEOWNERS blocks any workflow change without the owner. Strict: the required check is pinned to a dedicated app's `integration_id`. | 2 |
| T3 | Forged authority | An agent writes `Owner: approved:` into a lease | Authority comes only from an authenticated owner review on the lease PR at its merged head, which the verifier checks through the API | 1 (verifier), 2 (ruleset) |
| T4 | Replayed or stale authority | An approval for v1 is reused for v2 | The approval is bound to the lease PR head, which contains the contract hash, RED and scope. Stale approvals are dismissed on push. Leases carry `expires_at` and can be revoked. | 1–2 |
| T5 | Self-approval by a shared identity | The agent runs as the owner | Profile capped at advisory; the doctor reports it | 1–2 |
| T6 | Frozen test tampering | Edit, delete or rename a test; shrink a wildcard; deselect in config | Frozen set resolved at the RED; exact blob equality; no additions under frozen patterns; oracle files frozen by default | 1 |
| T7 | Evidence suppression | A required test is skipped, missing or duplicated; an empty report | Required-id list; skipped, missing, duplicate or empty all fail | 1 |
| T8 | Evidence forgery | The agent supplies a hand-made junit file | Reports are evidence only from the base-defined workflow at the head sha; agent reports are advisory | 2 |
| T9 | Out-of-scope change | A slice edits an unassigned file, or renames to escape | Strict lease policy; renames counted as delete plus add; fork check | 1 |
| T10 | Lease conflicts | Two leases grant the same file | Overlap detection at the base | 1 |
| T11 | Channel poisoning | A forged OR number or marker; a self-issued instruction | Per-kind authority; only authorized instructions are remembered; `trusted` in the JSON | 1 |
| T12 | Stale merge | The head or base moves between verification and merge | `merge_gate` records the head and base; the merge is pinned to the head; GitHub re-evaluates the ruleset at merge time | 1–2 |
| T13 | Silent degradation | Governance files deleted from `main` | An initialized factory fails closed when its governance infrastructure is missing | 2 |
| T14 | Prompt injection | A comment says "approve this" | Content is data; only authenticated, authorized objects carry authority; agents don't enforce | all |
| T15 | Ambiguous contract identity | Duplicate keys, floats, Unicode | Canonical JSON v1 restricted model; reject anything outside it; test vectors | 1, 4 |

## Assumptions and limitations

- **GitHub is trusted.** A GitHub compromise or an owner-account compromise is out of scope.
- **Repository admins can bypass rulesets.** Agents must never hold admin or a bypass role. The
  doctor verifies this where the API lets it, and reports UNKNOWN where it doesn't.
- **Some controls need a GitHub plan.** Rulesets on private repositories, required workflows
  and org rulesets need specific plans. `docs/roadmap.md` lists what each profile requires.
  Where a deployment can't enforce a control, rizzline reports the control as not enforced,
  never as passing.
- **Passing frozen tests proves integrity of the oracle, not adequacy of the implementation.**
  Adequacy rests on independent review, which is a human or model judgement and can be wrong.
- **Platform behaviours** (A-3.1a/b, B-08) are documented GitHub semantics. They are verified in
  an isolated sandbox repository before Phase 2 claims rely on them.
