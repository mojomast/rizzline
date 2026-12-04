# Roadmap

Phases are ordered by dependency. A phase starts only when the security-critical work before it
has been demonstrated: not because a date arrived.

Every item is one contract: a hashed contract, a tests-only RED, the owner's typed line, a lease,
a slice, an independent review, and a merge pinned to the head.

## Phase 0: Audit and bootstrap (this PR)

- The audit, threat model, invariant register, this roadmap and the ADRs.
- **Bootstrap exception (needs the owner's line):** until RZ-08 lands and the owner configures
  the ruleset, rizzline is developed in the *advisory* profile. The protocol is followed by
  convention: contracts, REDs, owner lines, independent review and pinned merges.
- The exception ends automatically when RZ-08 merges: the doctor then fails while the ruleset
  is missing.

## Phase 1: A correct deterministic core

All of it is testable offline in temporary git repositories. None of it needs GitHub settings.

| Id | Contract | Protects | Acceptance (summary) |
|---|---|---|---|
| RZ-01 | `canonical-contract-v1`: strict parsing, a restricted data model, schema validation | INV-01, INV-02 | Duplicate keys, NaN, floats, non-ASCII keys, unknown versions and schema violations are refused with a diagnostic. Valid contracts keep today's hash. |
| RZ-02 | `frozen-set-integrity`: wildcards resolved at the RED, oracle files, no additions | INV-03 | Edits, deletions, renames and additions under frozen patterns all fail. Oracle files are frozen by default. RED fixtures are declarable. |
| RZ-03 | `required-test-evidence`: `compare_junit --required` | INV-04 | Missing, skipped, duplicate, empty, malformed and failing required ids each fail with a distinct reason. Optional ids keep today's behaviour. |
| RZ-04 | `strict-lease-policy`: profiles, forks, expiry, revocation, conflicts | INV-05, 06, 07, 09 | In strict, an unleased implementation PR fails. A governance-only PR follows its declared path. Fork, expired, revoked and overlapping leases fail with diagnostics. |
| RZ-05 | `authenticated-authorization`: owner review at the lease PR's merged head | INV-08, 09, 10 | A lease authored by an agent, approved at a different head, approved by a non-owner, or self-approved, fails. An owner-approved lease passes. |
| RZ-06 | `channel-trust`: per-kind authority, no poisoning, trust fields | INV-11 | Unauthorized instructions aren't remembered. The JSON carries `trusted` and `authority`. Untrusted bodies are withheld by default. Only the owner can issue grants. |
| RZ-07 | `merge-eligibility`: `merge_gate.py` | INV-12 | It paginates reviews and checks, uses each check's latest attempt and its source app, and includes statuses. A missing, skipped, cancelled, stale or spoofed required check fails, as does a dismissed or stale approval. Its verdict records the head and base. |

### Phase 1 contracts (drafted 2026-12-04, awaiting the owner's lines)

| Id | Contract | sha256 | RED |
|---|---|---|---|
| RZ-01 | `rz-01-canonical-contract-v1` | `da50202693dde48353b79eca3abe53458e8fb26c008294b20b5b86deec4138b4` | `ccf9d77c64eddd3f2b7964aea4c123cd3a854afc` on `red/rz-01-canonical-contract-v1` |
| RZ-02 | `rz-02-frozen-set-integrity` | `73d2089a75353f3143fd48972cf4d3bda9515534d81b203360e243f2a0b9ea19` | `6803d03d59546520de7315032d4231af1f903da2` on `red/rz-02-frozen-set-integrity` |
| RZ-03 | `rz-03-required-test-evidence` | `3d9482a61a8e96dcc333df09d0a510326570dca885f79356625fc4161ee72136` | `ef6515e29858e79b1c013590d51fde39830718fd` on `red/rz-03-required-test-evidence` |
| RZ-04 | `rz-04-strict-lease-policy` | `4945f188048922c1d21f9d320a1fcd11c0da1b7c1e9e5013965ca06cd8468099` | `95434578cbf91d75461b4f0a195db1452017de56` on `red/rz-04-strict-lease-policy` |
| RZ-05 | `rz-05-authenticated-authorization` | `1d34e3b921a591350b3033c223e2eb0f677beda250865e76ad88e9e44ddf947e` | `1469464200e20f4ab5c5b14e48512bde3cd2bbfb` on `red/rz-05-authenticated-authorization` |
| RZ-06 | `rz-06-channel-trust` | `5a722d48bcecc9a7dea8166142f90e1f4a745d8b7613a82b5b73bb2e0f4b3b5e` | `35560dd1e887e45ddac47a34588c719015e14585` on `red/rz-06-channel-trust` |
| RZ-07 | `rz-07-merge-eligibility` | `383607aa58a1d3de354944fcd5dcd40b762410923c6ad3ea038c1363366d5567` | `29bc04509279f56b8e1f2131ac12c106130de430` on `red/rz-07-merge-eligibility` |

- The contract files are on the carrier branch `draft/phase-1-contracts`.
- Throwaway prototypes that pass all 136 tests are on `proto/phase-1`. They prove each contract
  can be met; they are not the slices.
- RZ-04 and RZ-05 both assign `lease_check.py`, so their leases run one after the other.

## Phase 2: Enforcement by the platform

These items need the owner to configure GitHub. Nothing here is claimed until a sandbox drill
demonstrates it.

| Id | Contract | Protects |
|---|---|---|
| RZ-08 | `trusted-enforcement`: `pull_request_target` gate workflows that never execute PR code; CODEOWNERS for `.github/**`, `.rizzline/**` and `CODEOWNERS`; a ruleset recipe (code-owner review, dismiss stale approvals, require approval of the last push, required checks, no bypass for agents); an `initialized` flag that turns missing infrastructure into a failure; a sandbox drill for each platform claim | INV-03–06, 12, 13, 14 |
| RZ-09 | `profiles-and-doctor-v2`: the advisory, governed and strict profiles; doctor statuses PASS, FAIL, WARN, UNKNOWN and N/A; enforceability checks (bypass actors, check sources, CODEOWNERS, rulesets); `--json` | INV-10, 15 |
| RZ-10 | `risk-classes`: path-based risk classes defined in base-branch policy that can only raise requirements (more reviewers, the owner's review, the strict profile) | INV-16 |

**Plan requirements to verify in Phase 2:**
- Rulesets on private repositories need a paid plan.
- A required check pinned to an app's source needs that app.
- Org-level required workflows need an organization.

Each profile lists what it needs, and the doctor reports a missing capability as not enforced.

- **RZ-15 `cross-contract-red-check`:** before a slice merges, run every approved, unmerged contract's RED at the base and at the slice head. Fail if any RED changes from failing to passing. This comes from deviation D-001 (#7) and protects INV-17. Lands with or after RZ-08, so that CI can run it from the base.

## Phase 3: Adversarial validation

- **RZ-11 `executable-bypass-catalogue`:** every catalogue entry and every audit finding becomes
  a regression test. Each test records: id, violated invariant, preconditions, the expected
  protective behaviour, mitigation and residual risk.
- **Platform drills** run in a sandbox repository the owner authorizes:
  - workflow rewrite;
  - check spoofing;
  - a stale approval;
  - deleted governance files;
  - an interrupted agent;
  - a revoked lease.

## Phase 4: The protocol

- **RZ-12 `protocol-spec-v1`:** a normative specification (MUST, SHOULD, MAY) covering:
  - actors and trust boundaries;
  - contract schema, identity and canonicalization, with test vectors;
  - lease and authorization lifecycles;
  - evidence;
  - merge eligibility;
  - state transitions and invalid transitions;
  - recovery;
  - compatibility.

  The reference implementation is kept separate from the spec.
- **Logical layers:**
  - *skill:* instructions;
  - *core:* the deterministic scripts;
  - *control plane:* optional integrations.

  These are directories and documentation, not new services.

## Phase 5: Demonstration and measurement

- **RZ-13 `reference-factory`:** a small, real application developed under rizzline by several
  agents. It demonstrates rejected changes, recovery and revocation. A new repository needs the
  owner's authorization.
- **RZ-14 `metrics-v1`:** a privacy-conscious, machine-readable event schema and its counters,
  with measured and estimated values kept separate.

## Acceptance for each phase

| Phase | Done when |
|---|---|
| 0 | The owner has the audit and roadmap, and has typed the bootstrap line |
| 1 | RZ-01 to RZ-07 are merged under the protocol, every Phase 1 invariant has a negative test, and the audit probes report the corresponding findings as fixed |
| 2 | Each platform claim is demonstrated by a sandbox drill, and the doctor reports strict readiness accurately on the rizzline repository |
| 3 | Every catalogue entry is executable, and the drills are recorded |
| 4 | The spec is versioned, and a second implementation (even partial) matches the hash test vectors |
| 5 | The reference factory runs a published 72-hour bounded window with metrics |
