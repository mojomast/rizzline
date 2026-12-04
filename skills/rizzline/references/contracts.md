# Contracts

A contract is the only place where "done" is defined. Write it so that a coding agent that has
never seen the conversation can make it pass, and a reviewer can check every claim in it
mechanically.

## Shape

`templates/contract.example.json` is a complete example. The fields:

| Field | Purpose |
|---|---|
| `id` | Stable kebab-case name. A new revision of the same work keeps the id and gets a new hash. |
| `title` | One line: what changes. |
| `contract_version` | The schema version your validator enforces. |
| `outcome.summary` | Why this exists and what is true afterwards, in a paragraph. |
| `outcome.observable_behavior` | What a user or operator can observe afterwards, one item each. |
| `acceptance_criteria[]` | `id` (`AC-001`…), `statement`, `tests[]` (node ids), `verification` (`test`), and optionally `regression: true`. |
| `interfaces[]` | Each function, CLI, file or schema that is added or modified, with notes precise enough to implement from. |
| `scope.assigned_files` | The only files the slice may change. Concrete paths, no globs. |
| `scope.test_files` | The frozen RED test files. |
| `scope.prohibited` | Files the slice must not touch even if they look related. This list wins over `assigned_files`, so never put the same path in both. |
| `scope.read_only` | Files the slice may read but not change. |
| `targets[]` | `repo`, `base` (full sha), `red` (full sha), `red_branch`. |
| `source_rev` | The RED sha again, which the freeze and the gate compare. |
| `supersedes[]` | The hashes of earlier revisions this replaces. |
| `risk` | `tier`, `blast_radius`, `reasons[]`. |
| `authorization` | `human_gates` (actions only the owner performs) and `not_authorized` (actions the slice may never take). |
| `verification.commands` | The exact commands that prove it, runnable from the repository root. |
| `notes` | Provenance: the owner decision behind it, what it supersedes and why, how many tests fail at the RED, and what is deliberately left out. |
| `review` | `approved_by` (the owner line, verbatim) and status. **Excluded from the hash.** |

## The hash

```
sha256( canonical_bytes(contract_without_review) )
```

The canonical bytes are **canonical JSON v1** (`docs/adr/0003-canonical-json-v1.md`): sorted keys, no
whitespace, separators `,` and `:`, and non-ASCII text escaped as `\uXXXX`. That's the same as
Python's `json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=True)`, but over a
restricted data model, so every implementation agrees:

- **Allowed:** unique printable-ASCII keys, strings, integers within ±(2^53 − 1), `true`,
  `false` and `null`.
- **Refused:** floats (even `1.0`), NaN and the infinities, duplicate keys, non-ASCII keys, a
  byte-order mark, and a top level that isn't an object.

A contract must also pass the `rizzline/1` schema (`scripts/contract_schema.py`; `acdd/1` is
accepted as an alias). Otherwise it has no identity at all.

`scripts/contract_hash.py FILE` parses strictly, validates, and computes the hash, or exits 2
with the reason. The file name, the lease's `contract_sha256`, the
owner line and the freeze record must all show the same value. Recompute it yourself every time;
never copy it from a message.

## Writing acceptance criteria

- **One behaviour per criterion,** stated so that a failing test name tells you which promise
  broke.
- **Every criterion names its tests.** A criterion without a test is a wish.
- **Mark guards honestly.** A criterion whose tests already pass at the RED is
  `regression: true`. Every other criterion must have at least one test that fails at the RED.
- **Test the edges the reviewer will ask about.** Write the refusal cases yourself: malformed
  input, missing fields, wrong types, paths outside the tree, untrusted sources. A host review
  that finds an edge case you didn't pin costs a full round.
- **Avoid vacuous passes.** A test that asserts "exit code 2 and the option name in stderr"
  passes at the RED when the option doesn't exist yet, because the parser's own error has the same shape. Assert
  the thing only the new behaviour produces: here, that stderr does not say
  "unrecognized".
- **Qualify by intrinsic properties, not by labels.** If "test files are exempt", the file must
  *be* a test file by its path, not merely be *called* one by some list. A reviewer will find the
  case where the list names a product file.
- **Say where trust comes from.** If behaviour depends on data (a lease, a config, a manifest),
  name the trusted source. For example: committed on the base the change merges into, never the
  working tree or the change itself. Then add a test proving that untrusted data changes nothing.

## The RED

1. Branch from the exact base sha the contract declares.
2. Add only test files, in one commit. Its parent must be the base.
3. Run it. Record how many tests fail and how many pass, and which criteria the passing ones
   belong to: those are the `regression: true` criteria.
4. Write a prototype on a scratch copy that makes every RED test pass, and run the full suite
   with it. If you can't make the contract pass, a coding agent can't either.
5. Lint the test file with the repository's own linters. A frozen test file can't be fixed later.
6. Run a secret scan, then push the RED branch.

## Revisions

Every edit is a new hash, and a new hash needs a new owner line. Before you ask for one:

- **Diff the new contract against the approved one, key by key,** and list every changed key in
  the request. A re-pin (the same tests, a new manifest), or a re-freeze behind a byte-identical
  oracle, keeps the meaning. Anything else changes it.
- **Supersede explicitly.** Put the old hash in `supersedes` and explain in `notes` which review
  finding forced the revision.
- **Close superseded lease PRs** only after the replacement exists, and name it in the closing
  comment.

## Common failures

| Symptom | Cause | Fix |
|---|---|---|
| Hash mismatch between file and lease | Something reformatted the JSON or edited the `review` block's siblings | Recompute from the file; never hand-edit a frozen contract |
| Gate can't recompute the test manifest | Tests were renamed, or the collection was lost | Re-pin the manifest behind an identical oracle (a repair, not a new contract) |
| Slice fails lint on its frozen test file | The RED wasn't linted before freezing | Lint REDs before freezing; use a trusted, path-qualified exemption for complexity in frozen tests |
| Reviewer finds criteria that contradict each other | Two criteria decide the same case differently | Make one criterion own each decision; add a test for the boundary |
