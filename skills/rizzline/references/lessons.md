# Lessons that already cost days

Every entry happened in a real factory. Each has a cause and a rule.

| What happened | Cause | Rule |
|---|---|---|
| A contract took 19 revisions; a lease took 14 | Each round fixed one instance of a class of edge cases | Fix the class; cap rounds; escalate, never wave through (`rounds.md`) |
| Fix rounds were opened as new PRs on new branches | "A clean branch per round" felt tidy | Same branch, same open PR; a slice's new branch has no lease |
| Every PR in a repo went red on the secret scan | One stale branch held a false positive, and the scan reads all branches | Allowlist with path **and** match conditions; delete stale branches only with the owner's yes |
| A review approved a head that changed a minute later | The base was merged after the review was requested | Merge the base and finish the fixes, then ask for one review at the final head |
| A throughput figure was reported wrong | Opened PRs were counted as merged | Recompute every number from the API before quoting it |
| A recovery dropped one record | Re-anchoring at the first key resumes *after* it | Rehearse on a copy, predict the numbers, and accept only 0 dropped / 0 duplicated |
| A slice couldn't pass lint because its frozen test was too complex | The RED wasn't linted before freezing | Lint REDs before freezing; exempt frozen tests by path, using trusted leases |
| A cheap exemption let a list exempt anything | Qualification was by membership in a list, not by what the file is | Qualify by intrinsic properties; read lists from trusted commits |
| A "succeeded" worker attempt delivered nothing | "Succeeded" meant the agent stopped, not that code landed | Bind each attempt to a deliverable: a branch head or a PR |
| The board showed 38 ready cards while nothing moved | No card had a contract or lease; the dispatcher refused silently | Track ready versus dispatchable; a refusal must be reported, not logged as "nothing to do" |
| The outside reviewer tried to post its own delegation | It wanted to save the owner a step | Never write your own grant; draft it, and the owner types it |
| A reformatted JSON schema produced a 2,000-line diff | `json.dumps` re-serialised the whole file | Edit structured files textually; keep diffs reviewable |
| A test passed at the RED for the wrong reason | Exit code 2 from "unknown option" matched the expected usage error | Assert what only the new behaviour produces |
| A machine reached 93% disk mid-rehearsal | Copies of a large ledger | Check the disk floor before copying, and delete rehearsal copies right after |
| A relayed owner line was rejected by the reviewer | The relayer and the owner post from the same account | Separate identities per role; relays name the time and the medium |
| A slice merged another approved contract's behaviour before that contract was leased (rizzline #7, deviation D-001) | Two contracts assigned the same file, the prototype implemented both, and the slice copied the whole file; the scope check verifies *files*, not *which contract's behaviour* | Copy only the code your own contract needs; before merging, run every other approved, unmerged contract's RED against the slice head, and investigate any that passes |
