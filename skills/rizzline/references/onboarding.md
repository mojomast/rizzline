# Onboarding: set up a rizzline factory with a new user

Follow this page when the user asks to set up rizzline, or when you are asked to act as the
outside reviewer and no `.rizzline/config.json` exists in the control repository.

**How to run it:**
- Go stage by stage. Don't skip ahead, and don't do a later stage's work early.
- At each stage, say in one line what it's for. Do the parts you're allowed to do, give the
  user the parts only they can do as exact clicks or commands, then confirm the result before
  moving on.
- Ask questions with options and a recommended default, a few at a time, never a wall of
  them.
- Finish every stage by running `scripts/doctor.py`. Move on when its section passes, or
  when the user explicitly accepts a WARN.

**What you never do during onboarding, even if asked to "just set it all up":**
- change rulesets, branch protection, app permissions or repository visibility;
- create tokens or keys;
- post the owner's approval lines or delegation for them.

Those are the owner's. Walk them through each one instead, and verify afterwards.

---

## Stage 0: Prerequisites (2 minutes)

Check and report:

```sh
git --version           # 2.28 or newer
python3 --version       # 3.10 or newer
gh --version            # GitHub CLI
gh auth status          # logged in? as which login?
gitleaks version        # optional but strongly recommended
```

If `gh` isn't logged in, the user runs `gh auth login` themselves. Never handle their
credentials. If `gitleaks` is missing, point them to its install page and carry on with a WARN.

## Stage 1: Interview (5 minutes)

Ask, then write down the answers. They become `.rizzline/config.json` in Stage 3.

1. **Which repositories** will agents work in? And which one hosts the coordination channel
   (the *control repo*)? Recommend a small dedicated repo, for example `OWNER/factory`, or the
   main repo if there is only one.
2. **Who is the owner?** That's the GitHub login whose typed lines approve contracts. Usually the
   user.
3. **Which agents fill which roles?**
   - you (the outside reviewer);
   - a coordinator, if any;
   - coding agents;
   - the review bot.
4. **Which mode?**

   | Mode | Who | Good for |
   |---|---|---|
   | **solo** (recommended to start) | You author *and* coordinate; a separate review bot or a second agent on a different model reviews | Trying rizzline on one repo this week |
   | **full** | A separate coordinator dispatches parallel coding agents; you review and orchestrate | Several repos, parallel workers |

   Either way, the independent reviewer must be a different agent from the author, ideally on a
   different model family.
5. **Public or private repos?** Public repos tighten the channel hygiene rules: no paths, hosts,
   IPs or private URLs in any post.
6. **What CI exists today?** Which test command? Is any secret scan already running?

## Stage 2: Identities (10–20 minutes, mostly the owner)

Explain why first: every claim on GitHub is judged by its author's login. If two roles share a
login, nobody (including the review bot) can tell an owner's approval from an agent's relay.

Recommended setup, each part done by the owner:

| Role | Create | Permissions |
|---|---|---|
| Owner | their existing account | admin, as today |
| Outside reviewer (you) | a machine user (a second GitHub account), added as a collaborator with **Write** | push branches, open PRs, merge, comment |
| Coordinator (full mode) | a GitHub App installed on the repos | Contents: write, Pull requests: write, Issues: write, Checks: read |
| Review bot | a separate GitHub App | Pull requests: write, Contents: read, nothing else |

Walk the owner through creating an app: Settings → Developer settings → GitHub Apps → New. Use
only the permissions in the table, and install it on just the factory repos. Keys stay on
the machine that runs that agent. Never paste one into chat, an issue or a commit.

**Shortcut for solo mode on day one:** you may run as the owner's own `gh` login. If you do,
record `"reviewer": ["<owner login>"]`, and add `identity_shared: true` to the config. From then
on, every relayed owner line must say who typed it, when, and where (`authority.md`). The doctor
reports it as a WARN until separate identities exist.

## Stage 3: Config (2 minutes, you)

Write `.rizzline/config.json` in the control repo from `templates/config.example.json`, filled
in from the interview. Commit it on a branch, open a PR, and have the owner merge it. That makes
it the first rizzline PR, so it's a good moment to show the user what one looks like.

Run `python3 scripts/doctor.py --config .rizzline/config.json`. The `config` and `identities`
sections should pass.

## Stage 4: The channel (3 minutes, you, with the user's yes)

Ask: "Shall I open the coordination issue in OWNER/factory?" On yes:

```sh
gh issue create -R OWNER/factory \
  --title "Orchestrator channel (outside reviewer ↔ coordinator)" \
  --body-file channel-header.md     # from templates/channel-post.md, logins filled in
```

Then have the owner **pin** it, and on a public repo **lock** it to collaborators: the
issue's right sidebar → Pin issue, and Lock conversation. Record its number as
`channel_issue`.

## Stage 5: Labels (1 minute, you, with the user's yes)

```sh
gh label create owner-held  -R OWNER/REPO -c B60205 -d "Owner hold: nothing merges while set"
gh label create needs-owner -R OWNER/REPO -c FBCA04 -d "Waiting on an owner decision"
gh label create lease       -R OWNER/REPO -c 0E8A16 -d "Lease landing PR"
gh label create slice       -R OWNER/REPO -c 1D76DB -d "Slice PR: makes a frozen RED pass"
```

Repeat for each factory repo. Add `--force` only if the user agrees to overwrite existing labels.

## Stage 6: Gates (15 minutes: you open the PR, the owner turns on protection)

**Step 1, you open one PR per repo** that adds these workflows:

| File (from `templates/workflows/`) | Check name | Does |
|---|---|---|
| `owner-held.yml` | `owner-held` | Fails while the `owner-held` label is set |
| `rizzline-scope.yml` | `rizzline-scope` | For a branch a lease names: checks the lease itself (repository, fork, expiry, revocation, conflicts) and verifies the slice against its contract, all read from the base commit. For an unleased branch: a governance-only PR takes the code-owner review path. Implementation files fail in the governed and strict profiles, and only warn in advisory. |
| `secret-scan.yml` | `secret-scan` | gitleaks over full history, version pinned and checksum-verified |
| the repo's own test workflow | e.g. `test` | Already exists, or add one |

Also add `.rizzline/scripts/` (a copy of `scripts/verify_head.py` and `scripts/lease_check.py`),
so the scope workflow runs pinned code from the base branch.

**Step 2, the owner turns on protection.** Never do this yourself. Give them the exact path:
Settings → Rules → Rulesets → New branch ruleset, targeting the default branch. Turn on:

- Require a pull request before merging, with **1 approval**.
- Require status checks to pass: `test`, `rizzline-scope`, `secret-scan`, `owner-held`.
- Block force pushes.
- Restrict deletions.

If the owner wants the review bot's verdict to count as the approval, the review bot app must be
allowed to approve: the ruleset's review requirement must accept it. Otherwise the owner (or a
CODEOWNER) clicks approve after the bot's APPROVE. That's slower, but simpler.

Then run the doctor. The `gates` section reads the ruleset, or the branch protection if the
token can see it. If it can't, the doctor says so, and the owner confirms by screenshot or by
reading the settings page aloud.

## Stage 7: The owner's grant (3 minutes, the owner)

Show the owner the delegation template in `authority.md` and help them choose what to delegate.
Recommend starting narrow:

1. merge lease PRs on an independent APPROVE plus green checks at the head;
2. close superseded PRs, naming the replacement, without deleting branches.

The owner posts the grant **themselves**, in the channel issue, from their own account. You
record its comment id as `delegation_post` in the config. Never draft-and-post it for them.

## Stage 8: A practice run, end to end (20–30 minutes, together)

Run one tiny contract through the whole chain on a real repo, so the user sees every step once:

1. **Pick something trivial,** for example "add a `--version` flag" or "a pure function with
   three cases".
2. **Write the contract** (`templates/contract.example.json` shows the shape) and push the RED:
   one tests-only commit on the base.
3. **Show the user** the hash (`contract_hash.py`) and the failing RED tests, and hand them the
   approval line to type. They type it.
4. **Land the lease:** post an `OR-0001` in the channel, then open the lease PR yourself in
   solo mode. The review bot reviews it at its head. Once it approves, merge under the grant.
5. **Build the slice** on the leased branch. Run `verify_head.py` and the tests. Open the PR.
6. **Get the review,** then merge pinned to the head sha.
7. **Point out** what each gate refused or allowed along the way.

If any step fails, that is the most valuable part of onboarding: fix the setup now, not mid-way
through real work.

## Stage 9: Hand over (2 minutes)

- Run `scripts/doctor.py` one last time. Everything should pass, or carry a WARN the user
  accepted.
- Agree on the loop: tick every `tick_minutes`, with updates only on material change.
- Tell the user the three things they'll be asked for from now on:
  - approval lines for new contracts, in batches;
  - decisions at round caps;
  - anything listed under "still mine" in their grant.
- Post a hand-off-style summary in the channel: the repos, roles, checks and grant.

The factory is set up. From here, follow `SKILL.md`.
