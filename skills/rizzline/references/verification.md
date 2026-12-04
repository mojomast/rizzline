# Verification recipes

Run these yourself at the exact head before you merge, approve a re-cut, or repeat a claim.
Report what you ran and what came out: commands, shas, counts, test ids. Never write "looks good".

## 1. Ancestry: is this head what it claims to be?

```sh
git fetch origin
git merge-base --is-ancestor OLD_HEAD NEW_HEAD   # exit 0 = fast-forward
git merge-base --is-ancestor RED NEW_HEAD        # the slice is built on its RED
git log --format='%h %p %s' OLD_HEAD..NEW_HEAD   # what arrived
```

A two-dot log of diverged heads still prints commits, so the log alone proves nothing. Only the
`--is-ancestor` exit code proves fast-forward.

## 2. RED provenance

For the RED commit named in the contract:

- **Parent:** `git rev-parse RED^` equals the contract's `base`, and RED has exactly one parent.
- **Tests only:** `git diff --name-status BASE RED` lists only test files, all of them in
  `scope.test_files`.
- **Same commit:** `source_rev` and `targets[].red` both equal RED.
- **Reachable:** the RED branch on the remote points at RED, or contains it.

## 3. Scope

Use two diffs, because they answer different questions:

| Diff | May contain |
|---|---|
| `BASE..HEAD` | the lease's `assigned_files` plus the frozen test files (which arrive with the RED) |
| `RED..HEAD`, excluding commits merged from the base | `assigned_files` only |

On top of that, the **frozen set** must hold. The frozen set is every path at the RED that
matches `scope.test_files` or `scope.test_support` (fnmatch, where `*` also matches `/`), with
its blob. It's a deterministic function of the RED commit and the contract, so any verifier
recomputes the same set. Wildcards are resolved at the RED, never at the head.

- **Unchanged:** every path in the frozen set exists at HEAD with the same blob. An edit, a
  deletion or a rename all fail.
- **Nothing added:** no new file at HEAD matches a frozen pattern.
- **Declared files exist:** every non-wildcard frozen path exists at the RED.
- **Oracle files untouched:** test-oracle files (`conftest.py` at any depth, `pytest.ini`,
  `tox.ini`, `setup.cfg`, `pyproject.toml`, plus `scope.oracle_files`) don't change unless the
  contract assigns them. Even when assigned, required-test evidence (`compare_junit.py
  --required`) must show the frozen tests still ran.
- **Prohibited files untouched:** nothing in `prohibited` or `read_only` changed.

Frozen-set integrity proves the oracle wasn't tampered with. It doesn't prove the
implementation is adequate.

`scripts/verify_head.py` runs sections 1–3 from a contract or lease file and exits non-zero on
any violation.

## 4. Contracts

- Recompute the hash (`scripts/contract_hash.py`). It must match the file name, the lease and the
  owner line.
- Compare `approved_by` byte for byte everywhere it appears: the contract's `review` block, the
  lease, the freeze record.
- For a revision, diff against the approved contract key by key, and list each changed key.

## 5. Tests: in a sandbox, then as sets

PR code is untrusted, and so are its tests. Run them:

- in a **disposable, credential-free runner** with no network beyond package mirrors, as an
  **unprivileged user** (root passes permission tests that fail for everyone else);
- with the base branch's lockfile and test configuration, not the PR's;
- with **separate reports** for the base and the head:
  ```sh
  python -m pytest -n 4 -p no:cacheprovider --junitxml=base.xml   # at BASE
  python -m pytest -n 4 -p no:cacheprovider --junitxml=head.xml   # at HEAD
  python scripts/compare_junit.py base.xml head.xml
  ```

`compare_junit.py` compares the **sets** of failing and erroring test ids, subtests included,
and reports new failures by id. A missing or malformed report is **unknown**, never "clean".
Environmental failures that appear in both sets are fine. A new id in the head set blocks.

Inspect the output before you quote it anywhere public: test output can echo secrets or paths.

If you can't get a sandbox, say so and don't run the PR's code. Ask the coordinator for its
sandboxed run instead, then verify the run's artefacts.

## 6. Behaviour the tests don't pin

Write a ten-line script that calls the changed function with the reviewer's exact case and the
obvious neighbours, and put its output in a table in the PR body:

| Input | Result |
|---|---|
| the reviewer's case | the refusals or output |
| the same, one field valid | … |
| the valid input | none |

This is the fastest way to answer a host finding, because the next review can read the table.

## 7. Mutants for guards

For a validator, guard or refusal, delete or weaken it in a scratch copy. Confirm that a named
test fails. Report which test kills which mutant. A guard no test notices is not protected.

## 8. Lint and secrets

Run the repository's own lint invocation exactly as CI runs it, and a secret scan on what you
stage (`gitleaks protect --staged`), before every push of yours.
