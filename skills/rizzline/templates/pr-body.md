# PR body templates

## Slice

```markdown
Makes the RED of **<contract-id>** pass (contract `<sha256>`, RED `<red-sha>` on `<red-branch>`,
lease `<lease file>` on main).

**Changes**, all inside `scope.assigned_files`:
- `<path>`: <what and why>

**Evidence at `<head-sha>`:**
- RED tests: `N passed` (`<command>`).
- Full suite, unprivileged in a sandbox, compared with the base: 0 new failing ids
  (`compare_junit.py`: base X failing, head X failing, new []).
- Frozen tests are blob-identical to the RED; the scope check is clean (`verify_head.py`).
- Lint and secret scan are clean.

**What the reviewer can't see:** CI runs, the RED commit and the sandbox run. Each was verified
as above.
```

## Fix round (append; never rewrite history)

```markdown
### Fix round N (`<new-head-sha>`), answering review <review-id>

**<finding 1, quoted briefly>:** <what changed and where>.

Hand-run at `<new-head-sha>`:

| Case | Result |
|---|---|
| the reviewer's exact case | <result> |
| <neighbour> | <result> |
| valid input | none |

**Runs:** <tests>, <full suite>, lint, secret scan.
```

## Close as superseded

```markdown
Superseded by #<new> (<one line on why>), <merged as `<sha>` | open at `<sha>`>.
Closing under the owner's grant (<channel> OR-NNNN item 5). The branch is left in place.
```
