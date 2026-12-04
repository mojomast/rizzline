# Approval lines

Give the owner the exact text to copy. Never type it for them.

## New contract, or a revision that changes meaning

```
<Owner>: approved: <contract-id> <sha256> (RED <red-sha> on <red-branch>).
```

Example of the request you send:

> **api-rate-limit:** an opt-in, in-memory limiter. Callers that don't opt in see no change.
> There are 3 criteria and 4 tests: 3 fail at the RED and 1 guards existing behaviour. A
> prototype passes all 4 and the full suite. Out of scope: persistence across processes.
>
> `Alice: approved: api-rate-limit 3a96c712…(full hash) (RED 2b65aeea…(full sha) on red/api-rate-limit).`

## A batch

List up to ten, each with its own paragraph and its own line. The owner types the lines they
approve and leaves out the rest. Each line stands alone; never ask for "approve all".

## Delegated re-approval (only under a recorded grant)

```
Approved by the outside reviewer under <Owner>'s delegation of <date time> (<channel> OR-NNNN): <contract-id> <sha256> (RED <red-sha> on <red-branch>).
```

The issuer is named in the line itself. Never write `<Owner>: approved:` on the owner's behalf.

## Other owner-only actions

Ask for the action itself, with the exact objects:

```
<Owner>: merge OWNER/REPO#N at <head-sha>.
<Owner>: close OWNER/REPO#N and delete branch <branch>.
<Owner>: approve the policy change OWNER/REPO#N at <head-sha>.
```

A line pinned to a head lapses when the head changes. Ask again at the new head.
