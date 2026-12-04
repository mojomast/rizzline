# Review rounds

An independent reviewer that keeps finding real edge cases is doing its job. A factory where one
contract takes 19 revisions is still stuck. Rounds are bounded, but **a cap never clears a
finding; it only escalates.**

## The caps

- **Contracts:** at most 3 independent review rounds per contract id, then escalate.
- **Slices:** one fix round, then escalate.

## What escalation means

When the cap is reached, the open findings go to the owner in one channel post and one
message. For each finding, include:
- the finding, quoted with its review id;
- why you believe it is, or isn't, in scope;
- a proposed follow-up card if it is out of scope.

The owner decides each one with one line: **revise**, or **out of scope** (the follow-up card is
recorded). Until the owner decides, the finding stands. Record the decision in the PR before
any further review is requested.

A CHANGES verdict is **never** turned into an approval. The gate still needs a real APPROVE at
the head.

## Never subject to the cap

These always block, however many rounds it takes:

- any change to a frozen test or RED file;
- any path outside the lease's `assigned_files`;
- a scope, authority or lease violation;
- a credential or secret finding;
- a failing required check.

## Making rounds converge

- **Fix the class, not the instance.** If the reviewer found one malformed input you accept,
  find every input of that kind and refuse them all in one round.
- **Answer with a table.** Run the reviewer's exact case and its neighbours, and put the results
  in the PR body.
- **Same branch, same open PR.** Fix rounds are fast-forward commits on the open PR's own branch:
  the leased branch for slices, the PR's own branch otherwise. A new branch or PR per round
  loses the review history, and for slices it has no lease.
- **One review at the final head.** Merge the base and finish every fix commit, then ask once. A
  review at a head that is about to change is wasted.
- **When rounds keep finding the same class,** the design is wrong, not the code. Propose the
  structural alternative: an allowlist instead of a denylist, trusted data instead of a smarter
  parser, fail-closed defaults.
