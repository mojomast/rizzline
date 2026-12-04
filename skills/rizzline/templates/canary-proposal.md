# Unattended canary proposal

Fill in every section before asking the owner. Leave nothing implied. The owner approves with a
typed line that names this document's commit.

## Preconditions shown

| Precondition | Evidence (link, timestamp, numbers) |
|---|---|
| Freshness: every feed advances, and each one has a stale alert | |
| Alerting reaches the owner where they look | |
| Lossless recovery rehearsed and done live | |
| Drills: restart, duplicate and delayed events, review host down, GitHub down | |

## Eligible work

- **Task classes:** <for example, slices of contracts the owner already approved, risk tier low>
- **Never eligible:** gates, CI workflows, scanners, policy, secrets, deploys, releases, anything
  that needs an owner line.

## Limits

| Limit | Value |
|---|---|
| concurrent workers | |
| PRs merged per day | |
| model spend per day | |
| repositories | |

## Permitted writes

- **Branches:** leased branches only.
- **GitHub API calls:** <list, for example the pinned merge PUT and PR body PATCH>.
- **Never:** force-push, delete, ruleset or protection changes, app permissions.

## Stop conditions (any one stops all work)

- a required check red on `main`;
- any alert firing for longer than <N> minutes;
- a CHANGES verdict on a merged path;
- the `owner-held` label on any PR;
- spend or rate over its limit.

## Rollback

- Revert PRs for merged slices.
- Restore snapshots for ledgers.
- Who runs each, and how long it takes.

## Recording

Where every action and decision is logged, and how the owner reads it in one place.

## 72-hour success definition

| Measure | Target |
|---|---|
| slices merged | |
| p90 card → merged | |
| gate bypasses | 0 |
| lost or duplicated records | 0 |
| owner interventions needed | |

Deploys and owner-approval actions stay out of unattended execution.
