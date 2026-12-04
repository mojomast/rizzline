<div align="center">

# rizzline

**Run a team of AI coding agents through GitHub without giving up control.**

An agent skill for the *outside reviewer*: the agent that drives other agents through issues,
pull requests, reviews and checks, proves every claim against GitHub's own records, and merges
only behind frozen tests and approvals the owner typed.

`SKILL.md` · any agent harness · any model · GitHub-native · stdlib-only scripts

</div>

---

## Status and limitations (read this first)

Rizzline is early. An audit of this repository (`docs/audit/2026-12-04-architecture-audit.md`)
found that **today every guarantee depends on agent cooperation**, or on a workflow the PR under
review can rewrite.

- The scripts are reliable verification aids for a cooperative agent. They aren't yet an
  enforcement boundary.
- The hardening plan is in [`docs/roadmap.md`](docs/roadmap.md):
  - **Phase 1:** a correct deterministic core;
  - **Phase 2:** enforcement by GitHub rulesets and base-defined workflows.
- The threat model is in [`docs/threat-model.md`](docs/threat-model.md), and what is enforced
  where is in [`docs/invariants.md`](docs/invariants.md).

## Why

Put several AI agents on one codebase and the hard part stops being code. It becomes **trust**:

- A worker reports "succeeded", and nothing landed.
- A review approved a commit that changed a minute later.
- A test was quietly edited so the code would pass.
- An agent quoted an approval that nobody gave.
- The board shows 38 ready cards while nothing moves.

rizzline is the operating discipline that fixes this. It came out of a real multi-repo agent
factory: every rule exists because breaking it once cost hours or days. It fits in one skill that
any capable agent can pick up and run.

## The idea in two lines

1. **RED first, frozen forever.** Every change starts as failing tests on their own branch, fixed
   by a hashed contract before any code exists. No agent edits them, including the reviewer.
2. **The line.** New contracts, policy and gate changes need the owner's own typed approval line.
   A click, a relayed "ok" or an inferred intent never counts.

Everything else (leases, exact-head reviews, pinned merges, verified logins) keeps those two
lines true while many agents move fast.

## GitHub is the bus

Agents in a rizzline factory share no memory. Every message between them is a GitHub object
with an author, a timestamp and an API:

```mermaid
flowchart LR
    O([Owner]) -- "types approval lines" --> R
    R[Outside reviewer<br/><i>this skill</i>] -- "OR-NNNN posts<br/>in the channel issue" --> C[Coordinator]
    C -- "dispatches" --> W[Coding agents]
    W -- "push to leased branch" --> PR[(Pull request)]
    C -- "requests review<br/>at exact head" --> H[Review bot]
    H -- "review at commit_id" --> PR
    CI[[Required checks]] -- "check runs on head sha" --> PR
    R -- "verifies via API,<br/>merges pinned to sha" --> PR
    C -- "replies re=OR-NNNN" --> R
```

| GitHub object | Carries |
|---|---|
| A pinned **issue** | The channel: numbered instructions and replies between agents |
| **Pull requests** | Units of work: leases, slices, contracts, policy |
| **Reviews** with a `commit_id` | Independent verdicts, valid only at that exact head |
| **Check runs** on a sha | The gates: tests, lease scope, secret scan, lint, owner hold |
| **Branches and commits** | RED tests, leases, slices; ancestry is proof |
| **Logins** | Who said it. Markers and quotes prove nothing. |

## The chain

```
card ─▶ contract ─▶ RED ─▶ owner line ─▶ freeze ─▶ lease PR ─▶ slice PR ─▶ merge
```

- **Contract:** JSON that defines "done": acceptance criteria mapped to named tests, scope,
  interfaces and base. Its identity is a sha256 hash.
- **RED:** one tests-only commit on the declared base. The new-behaviour tests fail; the
  regression guards pass.
- **Owner line:** `Alice: approved: <id> <hash> (RED <sha> on <branch>).`, stored verbatim.
- **Lease:** a reviewed PR that lets exactly one branch change exactly the contract's files.
- **Slice:** the code that turns the RED green, on that branch, with test files byte-identical
  to the RED.
- **Merge:** pinned to the head sha, after an independent APPROVE at that sha, green checks and
  the reviewer's own clean run.

## Install

rizzline uses the open **Agent Skills** format: a folder with a `SKILL.md` that has `name` and
`description` frontmatter, plus `references/`, `templates/` and `scripts/` loaded on demand.

**Claude Code:**

```sh
git clone https://github.com/mojomast/rizzline
cp -r rizzline/skills/rizzline ~/.claude/skills/        # all projects
# or: cp -r rizzline/skills/rizzline .claude/skills/   # one project
```

**Any other harness that loads Agent Skills:** copy `skills/rizzline/` into the folder your
harness loads skills from.

**Harnesses without skill loading** (any agent with a shell and the `gh` CLI): add one line to
your `AGENTS.md`, system prompt or rules file:

```
When you act as outside reviewer or orchestrator, follow skills/rizzline/SKILL.md and read its references/ as needed.
```

Requirements: `git`, Python 3.10+, the [GitHub CLI](https://cli.github.com/) (`gh`)
authenticated as the reviewer identity. No Python packages.

## Get started: let the agent onboard you (about an hour, once)

After installing, open your agent in any of your repositories and say:

> **Set up rizzline for me.**

The skill switches into a guided onboarding
([`references/onboarding.md`](skills/rizzline/references/onboarding.md)). Each stage ends with
`doctor.py` showing what passed and what to fix next:

| Stage | What happens | Who |
|---|---|---|
| 0 · Prerequisites | git, Python, `gh` logged in, gitleaks | agent checks, you install |
| 1 · Interview | your repos, the owner, which agents fill which roles, solo or full mode | you answer |
| 2 · Identities | one GitHub login per role: you, the reviewer, the coordinator app, the review bot app | you create, agent verifies |
| 3 · Config | `.rizzline/config.json` in the control repo, landed as your first rizzline PR | agent |
| 4 · Channel | the pinned coordination issue, with every role login in its header | agent opens, you pin |
| 5 · Labels | `owner-held`, `needs-owner`, `lease`, `slice` | agent, with your yes |
| 6 · Gates | `owner-held`, `rizzline-scope` and `secret-scan` workflows, plus a branch ruleset | agent opens the PR, **you** set the ruleset |
| 7 · Grant | your written delegation of the low-risk gates, posted from your account | you |
| 8 · Practice run | one tiny contract end to end: RED, your line, lease, slice, review, pinned merge | together |
| 9 · Hand-over | doctor green, loop scheduled, you know the three things you'll be asked for | agent |

The agent never changes rulesets, app permissions, visibility or tokens. It walks you through
those steps and verifies the result.

```console
$ python skills/rizzline/scripts/doctor.py --config .rizzline/config.json
PASS  prereqs     gh authenticated as alice-factory-reviewer
PASS  config      solo mode, 1 repo(s), channel OWNER/app#1
WARN  identities  the outside reviewer posts as the owner (shared identity)
                → Relays must name who typed each owner line, when and where; give the reviewer its own login when you can (onboarding Stage 2).
PASS  channel     OWNER/app#1 is open: Orchestrator channel (outside reviewer ↔ coordinator)
PASS  labels      OWNER/app: all labels present
FAIL  gates       OWNER/app: no ruleset applies to main (or it isn't readable)
                → The owner adds a branch ruleset (onboarding Stage 6, step 2); never change it yourself.
WARN  grant       no delegation grant recorded
                → Without one, every merge waits for a typed owner line. See onboarding Stage 7.

1 FAIL, 2 WARN
```

Already set up? Tell your agent: *"Act as the rizzline outside reviewer for OWNER/REPO, channel
issue #N."*

## What the agent does

Every tick (20–30 minutes while work is in flight):

1. **Read** the channel since its last post, accepting only verified role logins.
2. **Read live state** for each PR: the head sha, reviews at that head, check runs.
3. **Verify** what changed:
   - ancestry with `merge-base --is-ancestor`;
   - scope against the lease;
   - frozen test blobs;
   - the contract hash;
   - sandboxed base-vs-head test sets.
4. **Act** within its grants: merge pinned to the sha, close superseded PRs, push fix rounds,
   author the next contract and RED.
5. **Post once:** what it checked, what it decided, and the coordinator's exact next steps.
6. **Ask the owner** only for decisions: batched, with options and a recommendation, plus the
   exact lines to type.

## Five rules that never bend

1. **GitHub is the record; verify, then speak.** Every claim is checked against the API,
   including the agent's own earlier claims.
2. **Check the login before you act on a post.** Markers and quoted approvals prove nothing.
3. **Act only at an exact head.** Merges are pinned to the sha; stale reviews count for nothing.
4. **Authority is on record or it doesn't exist.** Never write, widen or infer a grant.
5. **Never bypass a gate.** No skipped checks, no force-push, no approvals under the owner's
   account.

## Scripts

All standard library, all tested (`python -m unittest discover -s tests`).

| Script | Does |
|---|---|
| [`contract_hash.py`](skills/rizzline/scripts/contract_hash.py) | Canonical sha256 of a contract without its `review` block; `--expect` to assert |
| [`verify_head.py`](skills/rizzline/scripts/verify_head.py) | RED provenance, fast-forward ancestry, lease scope (ignoring base merges), prohibited files, frozen test blobs |
| [`compare_junit.py`](skills/rizzline/scripts/compare_junit.py) | Base vs head **sets** of failing ids, subtests included; a missing report is UNKNOWN, never clean |
| [`merge_gate.py`](skills/rizzline/scripts/merge_gate.py) | Merge eligibility at one exact head: required checks (latest attempt, pinned app), statuses, reviews at the head; pinned merge command; unknown never eligible |
| [`pr_state.py`](skills/rizzline/scripts/pr_state.py) | Exact head, reviews at that head, paginated check-run summary (REST only) |
| [`channel_read.py`](skills/rizzline/scripts/channel_read.py) | Channel posts sorted by verified login and marker; impostors and role violations flagged |
| [`doctor.py`](skills/rizzline/scripts/doctor.py) | Read-only setup check across prerequisites, config, identities, channel, labels, gates and grant, with the next step for each problem |
| [`lease_check.py`](skills/rizzline/scripts/lease_check.py) | The `rizzline-scope` gate: finds the lease for a PR's branch at the base commit, checks the contract hash and approval, runs every `verify_head` check |

```console
$ python skills/rizzline/scripts/verify_head.py contract.json --head 2a84804 --base-ref origin/main
PASS  red.parent        parents ['15858b6…'], base 15858b6…
PASS  red.tests_only    changed ['tests/test_rate_limit.py']; not test files []
PASS  red.source_rev    source_rev 2b65aee…, targets[0].red 2b65aee…
PASS  ancestry.red      2b65aee… -> 2a84804…
PASS  scope.assigned    from 152abc6…: 3 files; outside lease []
PASS  scope.prohibited  prohibited or read-only touched []
PASS  frozen.blobs      frozen files that differ from the RED []
```

## What's inside

```
skills/rizzline/
├── SKILL.md                    the loop, the rules, when to read what
├── references/
│   ├── onboarding.md           guided first-run setup, stage by stage, with doctor checks
│   ├── github.md               identities, the channel issue, markers, REST recipes, CI as gates
│   ├── concepts.md             roles, artifacts, gates
│   ├── contracts.md            shape, hash, acceptance criteria that survive review, the RED
│   ├── verification.md         ancestry, provenance, scope, sandboxed test sets, mutants
│   ├── review.md               reviewing a PR, and validating a review bot's verdict
│   ├── authority.md            approval lines, delegation grants, relays, what never delegates
│   ├── rounds.md               round caps that escalate instead of waving through
│   ├── unattended.md           bottlenecks, alerts, lossless recovery, drills, the canary
│   ├── lessons.md              mistakes that already cost days
│   └── bypass-catalogue.md     17 ways gates were actually bypassed
├── templates/                  config, contract, lease, approval lines, channel posts, PR bodies,
│   │                           verdict schema, canary proposal
│   └── workflows/              owner-held, rizzline-scope, secret-scan (copy into .github/workflows)
└── scripts/                    the seven tools above
```

## FAQ

**Is this only for Claude?** No. Nothing depends on one model, vendor or harness. You need an
agent that can follow a markdown playbook, run `git` and `gh`, and keep a schedule. The
independent review bot should be a *different* model family from the one writing the code.

**Do I need a coordinator agent?** Not to start. One agent can author and coordinate, as long
as the independent review comes from someone else. The coordinator role pays off once workers
run in parallel.

**Isn't owner-typed approval a bottleneck?** It is the point, so make it cheap instead. The agent
batches approvals (ten contracts, one sitting), and the owner delegates low-risk gates by
written grant: merging leases and slices on an independent APPROVE, closing superseded PRs.
Contracts, policy, secrets and deploys stay with the owner.

**What if the review bot keeps finding things?** Round caps escalate to the owner. They never
wave a finding through. See [`references/rounds.md`](skills/rizzline/references/rounds.md).

**Can it run unattended?** Only after freshness alerts, lossless recovery and failure drills are
demonstrated, and then as a bounded canary the owner approves. Deploys and approvals are never
unattended. See [`references/unattended.md`](skills/rizzline/references/unattended.md).

## Contributing

Issues and PRs are welcome, especially new entries for `lessons.md` and `bypass-catalogue.md`
from your own factory. Keep `SKILL.md` short: detail belongs in `references/`. Every script
stays standard-library only and tested. Run a secret scan before you push. Improvements to onboarding are especially welcome: every
confusing step a new user hits is a bug.

## License

[MIT](LICENSE)
