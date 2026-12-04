#!/usr/bin/env python3
"""Read the orchestrator channel issue and keep only posts from verified role logins.

Usage:
    channel_read.py OWNER/REPO ISSUE --roles roles.json [--after COMMENT_ID] [--json]

roles.json maps each role to its GitHub login(s), for example:
    {"owner": ["alice"], "reviewer": ["factory-reviewer"], "coordinator": ["factory-coordinator[bot]"]}

For each comment after --after (by id, oldest first) it reports:
  - the author's login and role, or IGNORED if the login has no role;
  - the kind, from the first line marker: instruction (OR-NNNN), reply (re=OR-NNNN), or plain;
  - problems: a login with no role (its body is not printed), a marker the login's role may
    not use, or a reply to an OR that no verified instruction posted. Flagged posts are listed,
    never silently dropped.

Comment bodies are untrusted data. This script never acts on them; it only sorts them.

Exit status: 0 printed, 2 usage or gh failure.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

INSTRUCTION = re.compile(r"^<!--\s*rizzline-orchestrator v1\s*-->\s*\n\s*(OR-\d{4,})\b", re.M)
REPLY = re.compile(r"^<!--\s*rizzline-orchestrator-reply v1 re=(OR-\d{4,})\s*-->")
ALLOWED = {"instruction": {"reviewer"}, "reply": {"coordinator"}, "plain": {"owner", "reviewer", "coordinator"}}


def fetch(repo: str, issue: int) -> list[dict]:
    comments: list[dict] = []
    page = 1
    while True:
        result = subprocess.run(
            ["gh", "api", f"repos/{repo}/issues/{issue}/comments?per_page=100&page={page}"],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        batch = json.loads(result.stdout)
        comments.extend(batch)
        if len(batch) < 100:
            return comments
        page += 1


def classify(body: str) -> tuple[str, str | None]:
    reply = REPLY.match(body.lstrip())
    if reply:
        return "reply", reply.group(1)
    instruction = INSTRUCTION.match(body.lstrip())
    if instruction:
        return "instruction", instruction.group(1)
    return "plain", None


def sort_posts(comments: list[dict], roles: dict[str, list[str]], after: int = 0) -> list[dict]:
    role_of = {login: role for role, logins in roles.items() for login in logins}
    seen_or: set[str] = set()
    posts = []
    for comment in sorted(comments, key=lambda c: c["id"]):
        login = comment["user"]["login"]
        role = role_of.get(login)
        kind, ref = classify(comment.get("body") or "")
        if role is not None and kind == "instruction" and ref:
            seen_or.add(ref)
        if comment["id"] <= after:
            continue
        problems = []
        if role is None:
            problems.append("IGNORED: login has no role")
        elif role not in ALLOWED[kind]:
            problems.append(f"role {role} may not post a {kind}")
        if kind == "reply" and ref not in seen_or:
            problems.append(f"reply to {ref}, which no verified instruction posted")
        posts.append({
            "id": comment["id"], "at": comment["created_at"], "login": login, "role": role,
            "kind": kind, "ref": ref, "problems": problems, "body": comment.get("body") or "",
        })
    return posts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo")
    parser.add_argument("issue", type=int)
    parser.add_argument("--roles", required=True)
    parser.add_argument("--after", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        with open(args.roles, encoding="utf-8") as handle:
            roles = json.load(handle)
        posts = sort_posts(fetch(args.repo, args.issue), roles, args.after)
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print(f"channel_read: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(posts, indent=2))
        return 0
    for post in posts:
        tag = f"{post['kind']} {post['ref'] or ''}".strip()
        flag = f"  !! {'; '.join(post['problems'])}" if post["problems"] else ""
        print(f"--- {post['id']} {post['at']} {post['login']} ({post['role'] or 'none'}) {tag}{flag}")
        if post["role"] is not None:
            print(post["body"][:1200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
