# Architecture audit: rizzline at `eb17b0f` (2026-12-04)

**Scope:** the whole repository at `main` `eb17b0f`:
- the skill text;
- five scripts plus `doctor.py` and `lease_check.py`;
- three workflow templates;
- the tests;
- the repository's own GitHub configuration.

There was one closed PR (#1) and no open issues.

**Method:** every finding from the external review was checked against the code before
anything was changed. `docs/audit/audit_probes.py` reproduces each one in throwaway git
repositories. Run it with `python3 docs/audit/audit_probes.py`.

The evidence type column says how strong each confirmation is:

- **executed:** the probe runs the real script and shows the bad outcome;
- **static:** confirmed by reading the code (for example "no pagination");
- **platform:** documented GitHub behaviour that can't be run offline. These are re-verified
  in a sandbox repository in Phase 2 (roadmap RZ-08), and only with the owner's
  authorization.

## Headline

**Today rizzline enforces nothing on its own.** Every guarantee in the skill depends on one of
three things:
- the agent following instructions;
- a workflow the PR under review can rewrite;
- an `approved_by` string any agent can type.

The scripts are useful verification aids for a cooperative agent. They aren't an enforcement
boundary. The repository itself has no ruleset or branch protection on `main` (the rules API
returns `[]`), so rizzline is currently developed without its own guarantees.

## Findings from the external review

| Id | Area | Finding | Evidence | Status | Severity |
|---|---|---|---|---|---|
| A-3.1a | CI trust | The scope workflow uses `pull_request`, so the PR's own copy of the workflow file runs. A PR can replace it with `exit 0`. | platform + static | **confirmed** | critical |
| A-3.1b | CI trust | Any workflow in a PR can emit a job named `rizzline-scope`. It comes from the same app (GitHub Actions), so a required check matched by name can be spoofed. | platform | **confirmed** | critical |
| A-3.1c | Bootstrap | If `.rizzline/scripts/` is missing on the base, the check exits 0. That holds forever, not only during setup. | executed (template text) | **confirmed** | high |
| A-3.2a | Leases | A branch with no lease passes as "not a slice". | executed | **confirmed** | high |
| A-3.2b | Leases | Leases are matched on branch name alone. A fork PR with the same branch name would match. | static | **confirmed** | high |
| A-3.2c | Leases | No expiry or revocation. | static | **confirmed** | medium |
| A-3.2d | Leases | Two leases granting overlapping files aren't detected. | static | **confirmed** | medium |
| A-3.2e | Leases | The lease's own `scope` is ignored (only the contract's scope is used). Expansion through the lease is impossible, but a lease that disagrees with its contract isn't detected. | static | **confirmed** | low |
| A-3.3a | Frozen tests | `frozen.blobs` skips any path containing `*`. Frozen tests named by a wildcard can be edited or deleted and still pass. | executed | **confirmed** | critical |
| A-3.3b | Frozen tests | Test configuration files (`pytest.ini`, `pyproject.toml`, `setup.cfg`, `tox.ini`, `conftest.py`) aren't protected by default. If the contract assigns one, a slice can deselect its frozen tests. | executed | **confirmed** | high |
| A-3.3c | Frozen tests | A new `conftest.py` that rewrites outcomes is caught only as an out-of-scope file, not as an oracle change. | executed | **confirmed** | medium |
| A-3.4a | Evidence | A frozen test that is *skipped* at the head passes the comparison. | executed | **confirmed** | critical |
| A-3.4b | Evidence | A frozen test *missing* at the head passes (it's printed, but exits 0). | executed | **confirmed** | critical |
| A-3.4c | Evidence | A duplicate test id, one copy failing and one passing, collapses to "failing", so it's caught by accident. Duplicates are still not reported as ambiguous. | executed | not reproduced (low) | low |
| A-3.4d | Evidence | No list of required test ids, and no provenance: any XML the author supplies is accepted. | static | **confirmed** | high |
| A-3.5 | Authorization | `lease_check` accepts `approved_by` if the lease and contract strings match. An agent can write both in the same PR: nothing authenticates who approved. | executed | **confirmed** | critical |
| A-3.6a | Channel | Instruction numbers are remembered even when posted by a role that may not issue instructions. A reply to such a self-issued instruction isn't flagged. | executed | **confirmed** | medium |
| A-3.6b | Channel | The JSON output has no `trusted` or authority field, and includes the bodies of posts from unknown logins. | executed | **confirmed** | medium |
| A-3.6c | Channel | A recognized role counts as authorized for any plain post. Authority isn't checked per operation (grants should come from the owner only). | static | **confirmed** | medium |
| A-3.7a | PR state | Reviews are fetched as a single page of 100. | static | **confirmed** | medium |
| A-3.7b | PR state | There's no list of required checks, so a required check that is missing isn't reported. | static | **confirmed** | high |
| A-3.7c | PR state | Check provenance (the app id) isn't verified. | static | **confirmed** | high |
| A-3.7d | PR state | Commit statuses (the legacy status API) are ignored. | static | **confirmed** | medium |
| A-3.7e | PR state | Re-run attempts aren't de-duplicated: older and newer runs of the same check both count. | static | **confirmed** | medium |
| A-3.8a | Contract identity | Duplicate JSON keys are accepted and the last one wins. Two different documents get one identity. | executed | **confirmed** | high |
| A-3.8b | Contract identity | `NaN` and `Infinity` are hashed, though they aren't valid JSON. | executed | **confirmed** | medium |
| A-3.8c | Contract identity | Floats canonicalize differently across languages (Python writes `1.0`; RFC 8785 writes `1`). | executed | **confirmed** | medium |
| A-3.8d | Contract identity | Non-ASCII keys sort differently by code point (Python) and by UTF-16 unit (JavaScript and RFC 8785). | executed | **confirmed** | low |
| A-3.8e | Contract identity | No schema validation: `{}` gets a hash. | executed | **confirmed** | high |

## Additional findings

| Id | Finding | Severity |
|---|---|---|
| B-01 | **Solo mode with a shared identity can't produce an authenticated owner approval.** GitHub doesn't let an account approve its own PR, and every agent action carries the owner's login. The onboarding presents solo-shared as a day-one setup without saying it is advisory only. | high |
| B-02 | **Every merge rule in `SKILL.md` is enforced only by the agent.** ("Merge only when …".) No mechanism refuses a merge the rules forbid. | critical (structural) |
| B-03 | **The rizzline repository has no ruleset.** Its own `main` can be pushed to directly, and its `test` check isn't required. | high |
| B-04 | **`verify_head` checks only `targets[0]`.** Contracts with several targets are verified for one repository only. | low |
| B-05 | **`doctor.py` reports an unreadable ruleset as FAIL "or it isn't readable".** It has no UNKNOWN or NOT APPLICABLE, so it can't tell "missing" from "can't see". It checks that configuration exists, not that it is enforceable: bypass actors, check sources, CODEOWNERS. | medium |
| B-06 | **`red.tests_only` allows only `scope.test_files`.** RED fixtures (data files, helpers) can't be declared, which pushes authors towards wildcards (see A-3.3a). | medium |
| B-07 | **`approved_by` sits in the contract's `review` block, which is outside the hash by design.** So it can never be the authority. Authority has to live in an authenticated GitHub object. | (design) |
| B-08 | **Required checks a job-level `if:` skips count as passing on GitHub.** A PR that controls the workflow can therefore skip a gate rather than fail it (follows from A-3.1a). | high (platform) |
| B-09 | **The bypass catalogue is prose only.** None of its 17 entries is a test. | medium |

## Guarantees: enforced or cooperative?

| Guarantee claimed in the skill | Enforced by today | After Phase 1 | After Phase 2 |
|---|---|---|---|
| Frozen tests unchanged | `verify_head` (bypassable: wildcards; the workflow runs from the PR) | script: complete and wildcard-safe | the base-defined workflow plus the ruleset |
| Slice stays inside its lease | `verify_head` (workflow runs from the PR) | script: strict profile, conflicts, forks | the base-defined workflow plus the ruleset |
| Owner approved the contract | nothing (a string) | script verifies an owner GitHub review via the API | the ruleset requires a code-owner review on `.rizzline/**` |
| Independent review at the exact head | agent convention | the `merge_gate` script | the ruleset: dismiss stale approvals, require approval of the last push |
| Merge only when eligible | agent convention | `merge_gate` gives a pinned verdict | the ruleset; agents keep no bypass |
| Contract identity is unambiguous | partly (Python-only) | canonical JSON v1 with schema validation | the same, plus a spec and test vectors (Phase 4) |
| Owner can halt work | the `owner-held` workflow (from the PR) | n/a | base-defined workflow, or a ruleset that requires it |

## Conclusion

The review was right on every substantive point, and the one finding that didn't reproduce is
low severity. The most important corrections are, in order:

1. **Move enforcement out of PR-controlled workflows.** Without this, nothing else holds
   (A-3.1).
2. **Make authority an authenticated GitHub object, not a string** (A-3.5, B-01, B-07).
3. **Make evidence fail closed** (A-3.3, A-3.4).

The roadmap orders work this way. Phase 1 makes the deterministic core correct and testable
offline. Phase 2 needs the owner to configure GitHub, because only the platform can enforce
against an agent holding write access.
