#!/usr/bin/env python3
"""Read the orchestrator channel issue and keep only posts from verified role logins.

Usage:
    channel_read.py OWNER/REPO ISSUE --roles roles.json [--after COMMENT_ID] [--json]

roles.json maps each role to its GitHub login(s), for example:
    {"owner": ["alice"], "reviewer": ["factory-reviewer"], "coordinator": ["factory-coordinator[bot]"]}

Authenticity and authority are separate. A post is *authenticated* when its login has a role.
It carries *authority* only when that role may issue its kind:
- an instruction (`OR-NNNN`) comes from the reviewer;
- a reply (`re=OR-NNNN`) comes from the coordinator, answering an instruction already issued;
- a grant (`<!-- rizzline-grant v1 -->`) comes from the owner.

Plain posts carry no authority. Only authorized instructions are remembered, so an
unauthorized or unknown login can't create an instruction number for a reply to cite.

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

INSTRUCTION = re.compile(r"^<!--\s*rizzline-orchestrator v1\s*-->\s*\n\s*(OR-\d{4,})\b")
REPLY = re.compile(r"^<!--\s*rizzline-orchestrator-reply v1 re=(OR-\d{4,})\s*-->")
GRANT = re.compile(r"^<!--\s*rizzline-grant v1\s*-->")
# Which role may carry which authority. Plain posts are authentic at most; they carry none.
AUTHORITY = {"instruction": {"reviewer"}, "reply": {"coordinator"}, "grant": {"owner"},
             "plain": {"owner", "reviewer", "coordinator"}}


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
    """The kind from the first line only; a marker anywhere else is plain text."""
    text = body.lstrip()
    reply = REPLY.match(text)
    if reply:
        return "reply", reply.group(1)
    instruction = INSTRUCTION.match(text)
    if instruction:
        return "instruction", instruction.group(1)
    if GRANT.match(text):
        return "grant", None
    return "plain", None


def _assess(kind: str, ref: str | None, role: str | None, issued: set[str]) -> tuple[str, list[str]]:
    """Return (authority, problems) for one post, given the instruction numbers issued so far."""
    problems: list[str] = []
    if role is None:
        return "none", ["IGNORED: login has no role"]
    if role not in AUTHORITY[kind]:
        problems.append(f"role {role} may not post a {kind}")
        if kind == "grant":
            problems.append("only the owner can issue a grant")
        return "none", problems
    if kind == "instruction" and ref in issued:
        return "none", [f"duplicate OR number {ref}: numbers only go up"]
    if kind == "reply" and ref not in issued:
        return "none", [f"reply to {ref}: no verified instruction with that number (no authorized instruction)"]
    return ("none" if kind == "plain" else kind), problems


def sort_posts(comments: list[dict], roles: dict[str, list[str]], after: int = 0,
               include_untrusted: bool = False) -> list[dict]:
    """Classify channel comments. Only authorized instructions are remembered as issued numbers."""
    role_of = {login: role for role, logins in roles.items() for login in logins}
    issued: set[str] = set()
    posts = []
    for comment in sorted(comments, key=lambda c: c["id"]):
        login = comment["user"]["login"]
        role = role_of.get(login)
        body = comment.get("body") or ""
        kind, ref = classify(body)
        authority, problems = _assess(kind, ref, role, issued)
        if authority == "instruction":
            issued.add(ref)
        edited = bool(comment.get("updated_at")) and comment.get("updated_at") != comment.get("created_at")
        if edited:
            problems.append("edited after posting: compare with what was acted on")
        if comment["id"] <= after:
            continue
        withhold = role is None and not include_untrusted
        posts.append({
            "id": comment["id"], "at": comment.get("created_at"), "login": login, "role": role,
            "kind": kind, "ref": ref, "authenticated": role is not None, "authority": authority,
            "edited": edited, "problems": problems,
            "body": None if withhold else body, "body_withheld": withhold,
        })
    return posts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo")
    parser.add_argument("issue", type=int)
    parser.add_argument("--roles", required=True)
    parser.add_argument("--after", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--include-untrusted", action="store_true",
                        help="show bodies from logins with no role (untrusted data)")
    args = parser.parse_args(argv)
    try:
        with open(args.roles, encoding="utf-8") as handle:
            roles = json.load(handle)
        posts = sort_posts(fetch(args.repo, args.issue), roles, args.after, args.include_untrusted)
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print(f"channel_read: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(posts, indent=2))
        return 0
    for post in posts:
        tag = f"{post['kind']} {post['ref'] or ''}".strip()
        flag = f"  !! {'; '.join(post['problems'])}" if post["problems"] else ""
        print(f"--- {post['id']} {post['at']} {post['login']} ({post['role'] or 'none'}) {tag} "
              f"authority={post['authority']}{flag}")
        if post["body"] is not None:
            print(post["body"][:1200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
