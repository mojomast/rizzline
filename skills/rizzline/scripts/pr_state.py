#!/usr/bin/env python3
"""Print a PR's exact head, the reviews at that head, and its check runs, via the gh CLI.

Usage:
    pr_state.py OWNER/REPO NUMBER [--reviewer LOGIN] [--json]

Uses REST only (some automation tokens cannot use GraphQL). Pages through check runs.
--reviewer limits the reviews shown to one login, e.g. your review bot.

Exit status: 0 printed, 2 gh failed.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter


def gh_json(path: str):
    result = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"gh api {path}: {result.stderr.strip()}")
    return json.loads(result.stdout)


def check_runs(repo: str, sha: str) -> list[dict]:
    runs: list[dict] = []
    page = 1
    while True:
        body = gh_json(f"repos/{repo}/commits/{sha}/check-runs?per_page=100&page={page}")
        runs.extend(body.get("check_runs", []))
        if len(runs) >= body.get("total_count", 0) or not body.get("check_runs"):
            return runs
        page += 1


def first_line(text: str | None) -> str:
    return (text or "").strip().splitlines()[0][:160] if (text or "").strip() else ""


def state(repo: str, number: int, reviewer: str | None) -> dict:
    pr = gh_json(f"repos/{repo}/pulls/{number}")
    head = pr["head"]["sha"]
    reviews = [
        {"id": r["id"], "login": r["user"]["login"], "state": r["state"], "verdict_line": first_line(r.get("body"))}
        for r in gh_json(f"repos/{repo}/pulls/{number}/reviews?per_page=100")
        if r.get("commit_id") == head and (reviewer is None or r["user"]["login"] == reviewer)
    ]
    runs = check_runs(repo, head)
    summary = Counter((run.get("conclusion") or run.get("status") or "unknown") for run in runs)
    not_green = sorted(f"{run['name']}: {run.get('conclusion') or run.get('status')}"
                       for run in runs if run.get("conclusion") not in ("success", "skipped", "neutral"))
    return {
        "repo": repo, "number": number, "state": pr["state"], "merged": pr.get("merged", False),
        "head": head, "head_ref": pr["head"]["ref"], "base_ref": pr["base"]["ref"],
        "mergeable_state": pr.get("mergeable_state"),
        "reviews_at_head": reviews, "checks": dict(summary), "not_green": not_green,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo")
    parser.add_argument("number", type=int)
    parser.add_argument("--reviewer")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = state(args.repo, args.number, args.reviewer)
    except (RuntimeError, ValueError, KeyError) as exc:
        print(f"pr_state: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    print(f"{result['repo']}#{result['number']} {result['state']} head {result['head']} "
          f"({result['head_ref']} -> {result['base_ref']}) mergeable_state={result['mergeable_state']}")
    print(f"checks: {result['checks']}")
    for line in result["not_green"]:
        print(f"  not green: {line}")
    if not result["reviews_at_head"]:
        print("reviews at head: none")
    for review in result["reviews_at_head"]:
        print(f"review {review['id']} {review['login']} {review['state']}: {review['verdict_line']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
