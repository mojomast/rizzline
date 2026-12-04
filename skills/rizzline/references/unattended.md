# Running unattended

The goal of a rizzline factory is that the outside reviewer can be any agent, and that the line
keeps moving when nobody watches. Earn that in this order. Don't skip a step because the next one
looks close.

## 1. Find where work waits

Measure before you optimise. Using PR and board data, compare two windows:

- **Per stage:** card → contract, contract → owner line, line → lease merged, lease → slice
  opened, slice opened → merged. Report medians *and* p90s, with sample sizes.
- **Mix:** product slices per day versus lease, repair and housekeeping PRs. A rising share of
  non-product PRs means the factory is feeding itself.
- **Ready versus dispatchable:** cards whose intent is clear, versus cards with a frozen contract
  and a merged lease. If the second is 0, the bottleneck is contract authoring and owner lines,
  not workers or reviews.

Name the two biggest bottlenecks and fix those first. A faster review bot doesn't help a board
with nothing dispatchable.

## 2. Freshness and alerts

Every pipeline that feeds a decision needs a freshness alert that pages without an agent in the
loop:

| Alert | Fires when |
|---|---|
| ingest stale | the event ledger hasn't advanced in N minutes, or a source reports a gap |
| review host down | a review request has had no verdict within its expected time |
| cursor stuck | a source's resume cursor is unchanged across ticks while the source has data |
| beat silent | the dispatch beat hasn't logged in 2 intervals |
| lane silent | the merge lane hasn't logged a decision in its window |

Rate-limit each alert (for example, one post per alert per hour). Send alerts where the owner
actually looks; an alert nobody sees doesn't count.

## 3. Recovery that preserves the record

When a cursor or ledger breaks:

1. **Snapshot first.** Take a consistent copy (for a database, its backup API, not a file copy of
   a live write-ahead log), and never touch it afterwards.
2. **Rehearse on a copy,** against the same data, with a disk floor and cleanup afterwards.
   Predict the numbers: imported, duplicated and dropped.
3. **Accept only a lossless result:** 0 dropped, 0 duplicated, and every record that existed
   before is byte-identical after. A prediction the rehearsal disproves is information. Fix the
   method and rehearse again.
4. **Go live only after a clean rehearsal**, with a fresh snapshot first. Report the same numbers,
   and keep both snapshots until the next milestone.

## 4. Drills

Announce a window on the channel, then run each drill and record the result:

- a coordinator restart mid-dispatch;
- duplicate and delayed events delivered to the ingest;
- the review host unavailable;
- the GitHub API unavailable or rate-limited.

Each drill passes when work resumes without loss or duplication and the right alert fired.

## 5. The canary proposal

Only after steps 2–4 have been demonstrated, propose a bounded unattended canary for the owner's
typed approval. Use `templates/canary-proposal.md`, which must define:

- **eligible work:** which task classes and risk tiers; never gates, policy, deploys or
  secrets;
- **limits:** concurrency, spend, PRs per day;
- **permitted writes:** which repositories and branches, and which GitHub API calls;
- **stop conditions:** a red gate on main, an alert firing, a CHANGES verdict on a merged path,
  the owner's hold label;
- **rollback:** reverting PRs, restoring snapshots;
- **recording:** where every action is logged;
- **a 72-hour success definition** stated in numbers before it starts.

Deploys and owner-approval actions stay out of unattended execution, always.
