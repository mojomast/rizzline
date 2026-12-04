# Governance invariant register

Each invariant is a property that must hold for every accepted change, whatever any agent
believes, remembers or is told.

**Enforcement levels:**
- **agent:** the agent follows instructions;
- **script:** deterministic code that a cooperative agent or CI runs;
- **platform:** GitHub refuses the merge, whatever the agent does.

The "now" column is the state at `eb17b0f`. "Target" is the lowest level that still holds when
every agent misbehaves.

| Id | Invariant | Now | Target | Contract | Tests |
|---|---|---|---|---|---|
| INV-01 | A contract has exactly one identity, and every conforming implementation computes it the same way. | script (ambiguous) | script + spec vectors | RZ-01 | `tests/test_rz01_*` |
| INV-02 | A contract that fails the schema, or is outside the canonical data model, has no identity. | none | script | RZ-01 | `tests/test_rz01_*` |
| INV-03 | Every file in the frozen set (the test files resolved at the RED, plus oracle files) is byte-identical at the head, and nothing is added under a frozen pattern. | script (wildcards bypass) | platform-run script | RZ-02, RZ-08 | `tests/test_rz02_*` |
| INV-04 | Every required test id ran and passed at the head: none missing, skipped, duplicated or failing. | none | platform-run script | RZ-03, RZ-08 | `tests/test_rz03_*` |
| INV-05 | Every implementation PR is covered by exactly one valid, unexpired, unrevoked lease for its own repository and branch. Otherwise it is a governance or administrative PR on the explicitly authorized path. | script (unleased passes) | platform-run script | RZ-04, RZ-08 | `tests/test_rz04_*` |
| INV-06 | A slice changes only its lease's assigned files, including renames, deletions and additions. | script | platform-run script | RZ-04, RZ-08 | `tests/test_rz04_*` |
| INV-07 | No two active leases grant the same file. | none | platform-run script | RZ-04 | `tests/test_rz04_*` |
| INV-08 | A lease is authorized only if it reached the base through a PR that an owner login approved at that PR's final head. | none (string match) | script + platform | RZ-05, RZ-08 | `tests/test_rz05_*` |
| INV-09 | Authorization is invalid when its contract, RED, scope, branch, repository or expiry changes, or when it is revoked. | none | script + platform | RZ-04, RZ-05 | `tests/test_rz04_*`, `tests/test_rz05_*` |
| INV-10 | No identity can approve its own work, and a shared owner identity never counts as independent authorization. | agent | platform + doctor | RZ-05, RZ-09 | `tests/test_rz05_*` |
| INV-11 | Only authorized logins can issue each kind of channel message, and unauthorized messages can't create or alter trusted state. | agent | script | RZ-06 | `tests/test_rz06_*` |
| INV-12 | A merge happens only at a head whose required checks all passed, each latest attempt from the expected source, with an independent APPROVE at that head and no blocking review. | agent | platform (ruleset) + script verdict | RZ-07, RZ-08 | `tests/test_rz07_*` |
| INV-13 | Verification policy can't be changed by the change it evaluates. | none | platform | RZ-08 | sandbox drill |
| INV-14 | An initialized factory with missing or broken governance infrastructure fails closed. | none (exit 0) | platform-run script | RZ-08 | `tests/test_rz08_*` |
| INV-15 | Unknown security-critical state is never reported as passing. | partial | script (doctor) | RZ-09 | `tests/test_rz09_*` |
| INV-17 | A slice implements only its own contract: no other approved, unmerged contract's RED goes from failing to passing because of it. | none (D-001 happened) | platform-run script | RZ-15 | to be written |
| INV-16 | A risk class can only raise requirements, never lower them, and agents can't set it. | n/a | script + platform | RZ-10 | `tests/test_rz10_*` |

## Rules for this register

- **A new failure pattern** gets a row here, a bypass-catalogue entry and a regression test
  before its fix merges.
- **An invariant isn't "enforced"** until a negative test shows the violating change being
  rejected at the stated level.
- **Platform-level claims** are demonstrated in an isolated sandbox repository and recorded
  with links. They're never assumed from documentation alone.
