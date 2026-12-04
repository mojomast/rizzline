#!/usr/bin/env python3
"""Decide whether a PR is eligible to merge at its exact head, from complete evidence.

Usage:
    merge_gate.py OWNER/REPO NUMBER (--policy-json JSON | --config .rizzline/config.json) [--json]

The policy names:
- `required_checks`: names, or `{"name", "app_id"}` objects. An app id pins the check to the
  app that must report it.
- `reviewers`: the logins whose review counts.
- `verdict_line` (optional): the reviewer posts COMMENTED reviews whose first line is the
  verdict, e.g. `APPROVE (...) at <head sha>`.

With `--config`, `merge_policy` is read from the config file.

Rules (each failure is a reason code):

Checks:
- `check.missing:<name>`: no run of that name from the pinned app, and no commit status of that
  context.
- `check.ambiguous:<name>`: the check isn't pinned, and more than one app reports a run of that
  name.
- `check.not_success:<name>=<state>`: the latest attempt (the highest id) isn't a completed
  success. Skipped, neutral, cancelled, timed out and pending all fail.

Reviews (each reviewer login's latest review counts):
- `review.changes_requested`: a reviewer's latest review at the head requests changes.
- `review.stale`: the latest approval is at an older commit.
- `review.missing`: there is no approval at the head. Dismissed reviews don't count.

PR state:
- `pr.not_open` and `pr.draft`.
- `api.error`: the evidence couldn't be read. The verdict is unknown, which never means
  eligible.

Everything is paginated. The verdict records the head and base it was computed at, and gives a
merge command pinned to that head. GitHub refuses a pinned merge if the head moved. Re-run the
gate if the base moved, because the ruleset is evaluated again at merge time.

Exit status: 0 eligible, 1 not eligible, 2 unknown.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

OK_CONCLUSION = "success"


def gh_api(path: str):
    result = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip()[:200])
    return json.loads(result.stdout or "null")


def _pages(api, path: str, key: str | None = None) -> list:
    items, page = [], 1
    while True:
        body = api(f"{path}?per_page=100&page={page}")
        batch = (body or {}).get(key, []) if key else (body or [])
        items.extend(batch)
        if len(batch) < 100:
            return items
        page += 1


def _required(policy: dict) -> list[tuple[str, int | None]]:
    out = []
    for item in policy.get("required_checks") or []:
        if isinstance(item, str):
            out.append((item, None))
        else:
            out.append((item["name"], item.get("app_id")))
    return out


def _check_reasons(runs: list, statuses: list, policy: dict) -> list[str]:
    reasons = []
    for name, app_id in _required(policy):
        same = [run for run in runs if run.get("name") == name]
        apps = {(run.get("app") or {}).get("id") for run in same}
        if app_id is None and len(apps) > 1:
            reasons.append(f"check.ambiguous:{name} reported by apps {sorted(apps)}; pin app_id")
            continue
        if app_id is not None:
            same = [run for run in same if (run.get("app") or {}).get("id") == app_id]
        if same:
            latest = max(same, key=lambda run: run["id"])
            state = latest.get("conclusion") if latest.get("status") == "completed" else latest.get("status")
            if state != OK_CONCLUSION:
                reasons.append(f"check.not_success:{name}={state}")
            continue
        contexts = [status for status in statuses if status.get("context") == name]
        if contexts and app_id is None:
            latest = max(contexts, key=lambda status: status["id"])
            if latest.get("state") != OK_CONCLUSION:
                reasons.append(f"check.not_success:{name}={latest.get('state')}")
            continue
        reasons.append(f"check.missing:{name}")
    return reasons


def _verdict_of(review: dict, head: str, verdict_line: bool) -> str:
    state = review.get("state")
    if state in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
        return state
    if verdict_line and state == "COMMENTED":
        first = (review.get("body") or "").strip().splitlines()[:1]
        line = first[0] if first else ""
        if line.startswith("APPROVE") and head in line:
            return "APPROVED"
        if line.startswith("CHANGES") and head in line:
            return "CHANGES_REQUESTED"
    return "COMMENTED"


def _review_reasons(reviews: list, head: str, policy: dict) -> list[str]:
    reviewers = set(policy.get("reviewers") or [])
    verdict_line = bool(policy.get("verdict_line"))
    latest: dict[str, dict] = {}
    for review in sorted(reviews, key=lambda r: r["id"]):
        login = (review.get("user") or {}).get("login")
        if login in reviewers and _verdict_of(review, head, verdict_line) != "COMMENTED":
            latest[login] = review
    verdicts = {login: (_verdict_of(r, head, verdict_line), r.get("commit_id")) for login, r in latest.items()}
    if any(v == "CHANGES_REQUESTED" and c == head for v, c in verdicts.values()):
        return ["review.changes_requested at the head"]
    if any(v == "APPROVED" and c == head for v, c in verdicts.values()):
        return []
    if any(v == "APPROVED" for v, _ in verdicts.values()):
        return ["review.stale: the approval is at an older commit"]
    return ["review.missing: no approval at the head from " + ", ".join(sorted(reviewers) or ["(no reviewers)"])]


def evaluate(repo: str, number: int, policy: dict, api=gh_api) -> dict:
    verdict = {"repo": repo, "number": number, "eligible": False, "unknown": False, "head": None,
               "base_sha": None, "reasons": [], "merge_command": None}
    try:
        pr = api(f"repos/{repo}/pulls/{number}")
        head, base = pr["head"]["sha"], pr["base"]["sha"]
        verdict.update(head=head, base_sha=base)
        reasons = []
        if pr.get("state") != "open":
            reasons.append("pr.not_open")
        if pr.get("draft"):
            reasons.append("pr.draft")
        runs = _pages(api, f"repos/{repo}/commits/{head}/check-runs", "check_runs")
        statuses = _pages(api, f"repos/{repo}/commits/{head}/statuses")
        reasons += _check_reasons(runs, statuses, policy)
        reasons += _review_reasons(_pages(api, f"repos/{repo}/pulls/{number}/reviews"), head, policy)
    except Exception as exc:  # noqa: BLE001 - unreadable evidence is unknown, never eligible
        verdict["unknown"] = True
        verdict["reasons"] = [f"api.error: {type(exc).__name__}: {exc}"]
        return verdict
    verdict["reasons"] = reasons
    verdict["eligible"] = not reasons
    if not reasons:
        verdict["merge_command"] = (f"gh api -X PUT repos/{repo}/pulls/{number}/merge "
                                    f"-f merge_method=squash -f sha={head}")
    return verdict


def main(argv: list[str] | None = None, api=gh_api) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo")
    parser.add_argument("number", type=int)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--policy-json")
    source.add_argument("--config")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.policy_json:
            policy = json.loads(args.policy_json)
        else:
            with open(args.config, encoding="utf-8") as handle:
                policy = json.load(handle).get("merge_policy") or {}
    except (OSError, ValueError) as exc:
        print(f"merge_gate: bad policy: {exc}", file=sys.stderr)
        return 2
    verdict = evaluate(args.repo, args.number, policy, api)
    if args.json:
        print(json.dumps(verdict, indent=2))
    else:
        state = "UNKNOWN" if verdict["unknown"] else ("ELIGIBLE" if verdict["eligible"] else "NOT ELIGIBLE")
        print(f"{state}  {args.repo}#{args.number} head {verdict['head']} base {verdict['base_sha']}")
        for reason in verdict["reasons"]:
            print(f"  - {reason}")
        if verdict["merge_command"]:
            print(f"  merge: {verdict['merge_command']}")
    if verdict["unknown"]:
        return 2
    return 0 if verdict["eligible"] else 1


if __name__ == "__main__":
    sys.exit(main())
