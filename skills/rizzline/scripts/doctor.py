#!/usr/bin/env python3
"""Check a rizzline setup end to end and say exactly what to fix next.

Usage:
    doctor.py [--config .rizzline/config.json] [--only SECTION ...] [--json]

Sections, in onboarding order: prereqs, config, identities, channel, labels, gates, grant.
Without a config only prereqs runs, and the doctor tells you to start onboarding.

Each line is PASS, WARN or FAIL, followed by the next step when it isn't PASS. Read-only: the
doctor never creates, edits or deletes anything. Uses git, python and the gh CLI (REST only).

Exit status: 0 no FAIL, 1 at least one FAIL, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.parse
from dataclasses import asdict, dataclass

SECTIONS = ("prereqs", "config", "identities", "channel", "labels", "gates", "grant")
SCOPE_WORKFLOW = "rizzline-scope.yml"
OWNER_HELD_WORKFLOW = "owner-held.yml"


@dataclass
class Result:
    section: str
    status: str
    message: str
    fix: str = ""


class GhError(Exception):
    def __init__(self, path: str, status: int | None, message: str):
        super().__init__(f"{path}: {message}")
        self.status = status


def _run(cmd: list[str]) -> tuple[int, str, str]:
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, "", str(exc)
    return done.returncode, done.stdout, done.stderr


def gh_api(path: str):
    code, out, err = _run(["gh", "api", path])
    if code != 0:
        match = re.search(r"HTTP (\d{3})", err)
        raise GhError(path, int(match.group(1)) if match else None, err.strip()[:200])
    return json.loads(out) if out.strip() else None


def _version(text: str) -> tuple[int, ...]:
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    return tuple(int(part or 0) for part in match.groups()) if match else ()


class Doctor:
    def __init__(self, config: dict | None, api=gh_api, run=_run, which=shutil.which):
        self.config = config or {}
        self.api = api
        self.run = run
        self.which = which
        self.results: list[Result] = []
        self.login: str | None = None

    def add(self, section: str, status: str, message: str, fix: str = "") -> None:
        self.results.append(Result(section, status, message, fix))

    # -- prereqs ---------------------------------------------------------------------------
    def prereqs(self) -> None:
        code, out, _ = self.run(["git", "--version"])
        ok = code == 0 and _version(out) >= (2, 28)
        self.add("prereqs", "PASS" if ok else "FAIL", out.strip() or "git missing",
                 "" if ok else "Install git 2.28 or newer.")
        ok = sys.version_info >= (3, 10)
        self.add("prereqs", "PASS" if ok else "FAIL", f"python {sys.version.split()[0]}",
                 "" if ok else "Use Python 3.10 or newer.")
        if not self.which("gh"):
            self.add("prereqs", "FAIL", "gh CLI missing", "Install the GitHub CLI: https://cli.github.com/")
        else:
            try:
                self.login = (self.api("user") or {}).get("login")
                self.add("prereqs", "PASS", f"gh authenticated as {self.login}")
            except GhError as exc:
                self.add("prereqs", "FAIL", f"gh is not authenticated ({exc})",
                         "The user runs `gh auth login` themselves; never handle their credentials.")
        if self.which("gitleaks"):
            self.add("prereqs", "PASS", "gitleaks installed")
        else:
            self.add("prereqs", "WARN", "gitleaks not installed",
                     "Install gitleaks so you can scan before every push.")

    # -- config ----------------------------------------------------------------------------
    def config_check(self) -> bool:
        c = self.config
        problems = []
        if c.get("schema") != "rizzline.config/1":
            problems.append("schema must be rizzline.config/1")
        if c.get("mode") not in ("solo", "full"):
            problems.append("mode must be solo or full")
        for key in ("control_repo", "channel_issue", "repos", "roles", "required_checks"):
            if not c.get(key):
                problems.append(f"{key} is missing")
        repos = c.get("repos") or []
        if not all(isinstance(r, str) and re.fullmatch(r"[\w.-]+/[\w.-]+", r) for r in repos):
            problems.append("repos must be OWNER/REPO strings")
        roles = c.get("roles") or {}
        needed = ("owner", "reviewer", "review_bot") + (("coordinator",) if c.get("mode") == "full" else ())
        for role in needed:
            if not roles.get(role):
                problems.append(f"roles.{role} is missing")
        if problems:
            self.add("config", "FAIL", "; ".join(problems),
                     "Fill .rizzline/config.json from templates/config.example.json (onboarding Stage 3).")
            return False
        self.add("config", "PASS", f"{c['mode']} mode, {len(repos)} repo(s), channel "
                 f"{c['control_repo']}#{c['channel_issue']}")
        return True

    # -- identities ------------------------------------------------------------------------
    def identities(self) -> None:
        roles = self.config["roles"]
        for role, logins in roles.items():
            for login in logins:
                try:
                    self.api(f"users/{urllib.parse.quote(login)}")
                    self.add("identities", "PASS", f"{role}: {login} exists")
                except GhError as exc:
                    if exc.status == 404:
                        self.add("identities", "FAIL", f"{role}: {login} not found on GitHub",
                                 "Check the spelling; app bot logins end in [bot].")
                    else:
                        self.add("identities", "WARN", f"{role}: could not look up {login} (HTTP {exc.status})",
                                 "This token can't read user profiles; confirm the login by hand.")
        owner, reviewer = set(roles.get("owner", [])), set(roles.get("reviewer", []))
        bots = set(roles.get("review_bot", []))
        authors = reviewer | set(roles.get("coordinator", []))
        if bots & (authors | owner):
            self.add("identities", "FAIL", "the review bot shares a login with an author or the owner",
                     "The independent reviewer needs its own identity (onboarding Stage 2).")
        if owner & reviewer:
            self.add("identities", "WARN", "the outside reviewer posts as the owner (shared identity)",
                     "Relays must name who typed each owner line, when and where; give the reviewer "
                     "its own login when you can (onboarding Stage 2).")
        if self.login and self.login not in reviewer:
            self.add("identities", "WARN", f"gh is logged in as {self.login}, not as the reviewer role",
                     "Run the outside reviewer under its own login, or fix roles.reviewer.")

    # -- channel ---------------------------------------------------------------------------
    def channel(self) -> None:
        repo, number = self.config["control_repo"], self.config["channel_issue"]
        try:
            issue = self.api(f"repos/{repo}/issues/{number}")
            repo_info = self.api(f"repos/{repo}")
        except GhError as exc:
            self.add("channel", "FAIL", f"cannot read {repo}#{number} ({exc})",
                     "Open the channel issue (onboarding Stage 4) and record its number.")
            return
        ok = issue.get("state") == "open" and "pull_request" not in issue
        self.add("channel", "PASS" if ok else "FAIL", f"{repo}#{number} is {issue.get('state')}: {issue.get('title')}",
                 "" if ok else "The channel must be an open issue, not a PR.")
        logins = {login for logins in self.config["roles"].values() for login in logins}
        body = issue.get("body") or ""
        missing = sorted(login for login in logins if login not in body)
        self.add("channel", "WARN" if missing else "PASS",
                 "channel header lists every role login" if not missing else f"header doesn't list {missing}",
                 "Edit the issue header from templates/channel-post.md." if missing else "")
        if not repo_info.get("private") and not issue.get("locked"):
            self.add("channel", "WARN", "public channel is not locked to collaborators",
                     "The owner locks the conversation from the issue sidebar.")

    # -- labels ----------------------------------------------------------------------------
    def labels(self) -> None:
        wanted = self.config.get("labels") or ["owner-held"]
        for repo in self.config["repos"]:
            try:
                have = {label["name"] for label in self.api(f"repos/{repo}/labels?per_page=100")}
            except GhError as exc:
                self.add("labels", "FAIL", f"{repo}: cannot list labels ({exc})", "Check repo access.")
                continue
            missing = [name for name in wanted if name not in have]
            self.add("labels", "FAIL" if "owner-held" in missing else ("WARN" if missing else "PASS"),
                     f"{repo}: " + (f"missing {missing}" if missing else "all labels present"),
                     "Create them (onboarding Stage 5)." if missing else "")

    # -- gates -----------------------------------------------------------------------------
    def gates(self) -> None:
        branch = self.config.get("default_branch", "main")
        required = set(self.config["required_checks"])
        for repo in self.config["repos"]:
            try:
                files = {item["name"] for item in self.api(f"repos/{repo}/contents/.github/workflows?ref={branch}")}
            except GhError:
                files = set()
            missing = [name for name in (OWNER_HELD_WORKFLOW, SCOPE_WORKFLOW) if name not in files]
            self.add("gates", "FAIL" if missing else "PASS",
                     f"{repo}: " + (f"workflows missing {missing}" if missing else "owner-held and rizzline-scope present"),
                     "Open the gates PR (onboarding Stage 6, step 1)." if missing else "")
            try:
                scripts = {item["name"] for item in self.api(f"repos/{repo}/contents/.rizzline/scripts?ref={branch}")}
            except GhError:
                scripts = set()
            need = {"lease_check.py", "verify_head.py", "contract_hash.py"}
            self.add("gates", "PASS" if need <= scripts else "FAIL",
                     f"{repo}: .rizzline/scripts " + ("complete" if need <= scripts else f"missing {sorted(need - scripts)}"),
                     "" if need <= scripts else "Copy the three scripts into .rizzline/scripts/ in the gates PR.")
            self._rules(repo, branch, required)

    def _rules(self, repo: str, branch: str, required: set[str]) -> None:
        try:
            rules = self.api(f"repos/{repo}/rules/branches/{branch}") or []
        except GhError:
            rules = []
        types = {rule.get("type") for rule in rules}
        contexts = {check.get("context") for rule in rules if rule.get("type") == "required_status_checks"
                    for check in (rule.get("parameters") or {}).get("required_status_checks", [])}
        if not rules:
            self.add("gates", "FAIL", f"{repo}: no ruleset applies to {branch} (or it isn't readable)",
                     "The owner adds a branch ruleset (onboarding Stage 6, step 2); never change it yourself.")
            return
        missing = sorted(required - contexts)
        self.add("gates", "FAIL" if missing else "PASS",
                 f"{repo}: required checks " + (f"missing {missing}" if missing else "all required"),
                 "The owner adds them to the ruleset's required status checks." if missing else "")
        for rule, label in (("pull_request", "pull request required"), ("non_fast_forward", "force-push blocked"),
                            ("deletion", "deletion restricted")):
            self.add("gates", "PASS" if rule in types else "WARN", f"{repo}: {label}" if rule in types
                     else f"{repo}: ruleset lacks {label}", "" if rule in types else "The owner turns it on in the ruleset.")

    # -- grant -----------------------------------------------------------------------------
    def grant(self) -> None:
        post = self.config.get("delegation_post")
        if not post:
            self.add("grant", "WARN", "no delegation grant recorded",
                     "Without one, every merge waits for a typed owner line. See onboarding Stage 7.")
            return
        try:
            comment = self.api(f"repos/{self.config['control_repo']}/issues/comments/{post}")
        except GhError as exc:
            self.add("grant", "FAIL", f"cannot read grant comment {post} ({exc})", "Fix delegation_post.")
            return
        author = (comment.get("user") or {}).get("login")
        owners = set(self.config["roles"].get("owner", []))
        ok = author in owners and "delegate" in (comment.get("body") or "").lower()
        self.add("grant", "PASS" if ok else "FAIL",
                 f"grant {post} posted by {author}" + ("" if ok else " (not an owner login, or not a grant)"),
                 "" if ok else "The owner posts the grant from their own account (onboarding Stage 7).")

    def run_all(self, only: set[str] | None = None) -> list[Result]:
        want = only or set(SECTIONS)
        if "prereqs" in want:
            self.prereqs()
        if not self.config:
            self.add("config", "FAIL", "no config found",
                     "Start onboarding: read references/onboarding.md and run Stage 1.")
            return self.results
        if not self.config_check():
            return self.results
        steps = (("identities", self.identities), ("channel", self.channel), ("labels", self.labels),
                 ("gates", self.gates), ("grant", self.grant))
        for name, step in steps:
            if name in want:
                step()
        return self.results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default=".rizzline/config.json")
    parser.add_argument("--only", nargs="+", choices=SECTIONS)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    config = None
    try:
        with open(args.config, encoding="utf-8") as handle:
            config = json.load(handle)
    except FileNotFoundError:
        config = None
    except (OSError, ValueError) as exc:
        print(f"doctor: cannot read {args.config}: {exc}", file=sys.stderr)
        return 2
    results = Doctor(config).run_all(set(args.only) if args.only else None)
    if args.json:
        print(json.dumps([asdict(result) for result in results], indent=2))
    else:
        for result in results:
            print(f"{result.status:4}  {result.section:10}  {result.message}")
            if result.fix:
                print(f"{'':16}→ {result.fix}")
        fails = sum(result.status == "FAIL" for result in results)
        warns = sum(result.status == "WARN" for result in results)
        print(f"\n{fails} FAIL, {warns} WARN" + ("" if fails else ": ready for the next stage"))
    return 1 if any(result.status == "FAIL" for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
