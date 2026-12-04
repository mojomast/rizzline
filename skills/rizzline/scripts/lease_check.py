#!/usr/bin/env python3
"""The rizzline-scope gate: verify a PR against the lease that names its branch.

Usage:
    lease_check.py --base BASE_SHA --head HEAD_SHA --branch HEAD_BRANCH
                   [--base-repo OWNER/REPO --head-repo OWNER/REPO]
                   [--profile advisory|governed|strict] [--now RFC3339] [--repo DIR]

Everything trusted is read from BASE_SHA, the commit the PR merges into, never from the PR:
the profile and owner logins (`.rizzline/config.json`), the leases (`.rizzline/leases/*.json`)
and the contracts (`.rizzline/contracts/<sha256>.json`).

## Profiles (docs/adr/0004-profiles-not-modes.md)

| Situation | advisory | governed | strict |
|---|---|---|---|
| No lease, implementation files | WARN `lease.none` | FAIL | FAIL |
| No lease, governance files only (`.rizzline/**`, `.github/**`, `CODEOWNERS`) | NOTE `governance.path`: the ruleset's code-owner review is the authority | NOTE | NOTE |
| Lease without `repo` | allowed | FAIL `lease.repo` | FAIL |
| Lease without `expires_at` | allowed | allowed | FAIL `lease.expiry` |
| Authorization | WARN `auth.unverified` | verified through the API | verified through the API |

## Lease checks

- `lease.fork`: the head repository differs from the base repository.
- `lease.repo`: the lease names another repository, or none where one is required.
- `lease.ambiguous`: more than one lease names the branch.
- `lease.revoked`: the lease has `"revoked": true`.
- `lease.expiry`: `expires_at` is missing where required, or malformed.
- `lease.expired`: `expires_at` is in the past.
- `lease.scope`: the lease's own `scope` differs from its contract's.
- `lease.conflict`: another active lease's contract assigns an overlapping file.
- `contract.hash`: the contract recomputes to its `contract_sha256`.

Then every `verify_head.py` check runs, with scope measured from merge-base(BASE, HEAD).

## Authorization (governed and strict; docs/adr/0002)

For the lease file and its contract file, the commit on BASE that last changed each one must:

- `auth.pr`: belong to a merged PR whose `merge_commit_sha` is that commit;
- `auth.owner_review`: carry, from an owner login in the base config, an APPROVED review whose
  `commit_id` is the PR's final head. That login's latest review at that head must not be a
  change request or a dismissal, and the owner must not be the PR's author;
- `auth.unchanged`: have the same blob at that final head as at BASE.

Other authorization failures:
- `auth.owners`: the base config lists no owner logins;
- `auth.api`: any API error. This fails closed.

Every FAIL line is followed by a line starting with "→" that says how to fix it.

Exit status: 0 pass, 1 a check failed, 2 usage or git error.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import contract_hash  # noqa: E402
import verify_head  # noqa: E402

LEASES = ".rizzline/leases"
CONTRACTS = ".rizzline/contracts"
CONFIG = ".rizzline/config.json"
PROFILES = ("advisory", "governed", "strict")
GOVERNANCE = (".rizzline/*", ".github/*", "CODEOWNERS", "docs/CODEOWNERS")

FIXES = {
    "lease.none": "Land an owner-approved lease for this branch first, or split governance files into their own PR.",
    "lease.fork": "Leases cover branches in the base repository only; push the branch there.",
    "lease.repo": "The lease must name this repository in its `repo` field.",
    "lease.ambiguous": "Exactly one lease may name a branch; revoke or rename the others.",
    "lease.revoked": "This lease was revoked; land a new owner-approved lease.",
    "lease.expiry": "Give the lease a valid `expires_at` (YYYY-MM-DDTHH:MM:SSZ).",
    "lease.expired": "The lease expired; land a renewed lease with the owner's approval.",
    "lease.scope": "Make the lease's scope identical to its contract's, or drop it from the lease.",
    "lease.conflict": "Two active leases grant the same file; revoke one before work continues.",
    "contract.hash": "The contract file must hash to the lease's contract_sha256.",
    "contract.missing": "Land the contract at .rizzline/contracts/<sha256>.json on the base.",
    "contract.approved": "Advisory record: copy the owner's line into approved_by in both lease and contract.",
    "config.profile": "Set `profile` to advisory, governed or strict in .rizzline/config.json.",
    "auth.owners": "List the owner logins under roles.owner in .rizzline/config.json on the base.",
    "auth.pr": "Governance files must reach the base through a merged PR, never a direct push.",
    "auth.owner_review": "An owner (not the PR author) must approve the lease PR at its final head.",
    "auth.unchanged": "The files changed after the approved head; land them again with a fresh approval.",
    "auth.api": "Authorization could not be verified; fix API access and re-run. Unknown never passes.",
    "auth.unavailable": "Pass an API client (CI: GITHUB_TOKEN with pull-requests: read).",
}


class Report:
    def __init__(self):
        self.lines: list[str] = []
        self.failed = False

    def add(self, status: str, name: str, detail: str) -> None:
        self.lines.append(f"{status:4}  {name:17} {detail}")
        if status == "FAIL":
            self.failed = True
            fix = FIXES.get(name, "See references/verification.md for this check.")
            self.lines.append(f"      → {fix}")


def show(repo: str, commit: str, path: str) -> str | None:
    result = subprocess.run(["git", "-C", repo, "show", f"{commit}:{path}"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else None


def _json(text: str | None):
    try:
        return json.loads(text or "")
    except ValueError:
        return None


def leases_at(repo: str, commit: str) -> list[tuple[str, dict]]:
    listing = subprocess.run(["git", "-C", repo, "ls-tree", "-z", "--name-only", f"{commit}:{LEASES}"],
                             capture_output=True, text=True)
    if listing.returncode != 0:
        return []
    found = []
    for name in sorted(filter(None, listing.stdout.split("\0"))):
        body = _json(show(repo, commit, f"{LEASES}/{name}")) if name.endswith(".json") else None
        if isinstance(body, dict):
            found.append((name, body))
    return found


def parse_time(value) -> dt.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def is_active(lease: dict, now: dt.datetime) -> bool:
    if lease.get("revoked"):
        return False
    if "expires_at" not in lease:
        return True
    expires = parse_time(lease.get("expires_at"))
    return expires is not None and expires > now


def overlaps(left: list[str], right: list[str]) -> list[str]:
    hits = set()
    for a in left:
        for b in right:
            if a == b or fnmatch.fnmatchcase(a, b) or fnmatch.fnmatchcase(b, a):
                hits.add(a if "*" not in a else b)
    return sorted(hits)


def contract_at(repo: str, base: str, digest: str):
    return _json(show(repo, base, f"{CONTRACTS}/{digest}.json"))


def _paged(api, path: str) -> list:
    items, page = [], 1
    while True:
        batch = api(f"{path}?per_page=100&page={page}") or []
        items.extend(batch)
        if len(batch) < 100:
            return items
        page += 1


def _last_change(repo: str, base: str, path: str) -> str:
    out = subprocess.run(["git", "-C", repo, "log", "-1", "--format=%H", base, "--", path],
                         capture_output=True, text=True)
    return out.stdout.strip()


def _authorize_file(report, api, repo, base, base_repo, owners, path) -> None:
    commit = _last_change(repo, base, path)
    merged = None
    for candidate in api(f"repos/{base_repo}/commits/{commit}/pulls") or []:
        if not candidate.get("merged_at"):
            continue
        pr = api(f"repos/{base_repo}/pulls/{candidate['number']}")
        if pr.get("merged") and pr.get("merge_commit_sha") == commit:
            merged = pr
            break
    if merged is None:
        report.add("FAIL", "auth.pr", f"{path}: commit {commit[:12]} is not the merge of a merged PR")
        return
    report.add("PASS", "auth.pr", f"{path}: landed by PR #{merged['number']}")
    final_head = merged["head"]["sha"]
    author = (merged.get("user") or {}).get("login")
    latest: dict[str, dict] = {}
    for review in _paged(api, f"repos/{base_repo}/pulls/{merged['number']}/reviews"):
        login = (review.get("user") or {}).get("login")
        if review.get("commit_id") == final_head and login in owners:
            latest[login] = review
    approvers = sorted(login for login, review in latest.items()
                       if review.get("state") == "APPROVED" and login != author)
    report.add("PASS" if approvers else "FAIL", "auth.owner_review",
               f"PR #{merged['number']} at {final_head[:12]}: owner approval by {approvers}" if approvers
               else f"PR #{merged['number']} has no standing owner approval at its final head {final_head[:12]} "
                    f"(author {author})")
    if not approvers:
        return
    blob_at_head = (api(f"repos/{base_repo}/contents/{path}?ref={final_head}") or {}).get("sha")
    blob_at_base = verify_head.blob(repo, base, path)
    report.add("PASS" if blob_at_head == blob_at_base else "FAIL", "auth.unchanged",
               f"{path}: blob at approved head {str(blob_at_head)[:12]}, at base {str(blob_at_base)[:12]}")


def authorize(report, api, repo, base, base_repo, config, paths) -> None:
    owners = set(((config or {}).get("roles") or {}).get("owner") or [])
    if not owners:
        report.add("FAIL", "auth.owners", "no owner logins in the base config")
        return
    if api is None:
        report.add("FAIL", "auth.unavailable", "authorization required but no API client was given")
        return
    try:
        for path in paths:
            _authorize_file(report, api, repo, base, base_repo, owners, path)
    except Exception as exc:  # noqa: BLE001 - any failure to verify is a failure, never a pass
        report.add("FAIL", "auth.api", f"{type(exc).__name__}: {exc}")


def _unleased(report, repo, base, head, profile) -> None:
    start = verify_head.git(repo, "merge-base", base, head).stdout.strip()
    files = verify_head.changed(repo, start, head)
    if files and all(verify_head.matches(path, list(GOVERNANCE)) for path in files):
        report.add("NOTE", "governance.path",
                   f"governance files only {files}: authority is the ruleset's required code-owner review "
                   "(the doctor verifies it is configured)")
    elif profile == "advisory":
        report.add("WARN", "lease.none", f"no lease names this branch; advisory profile, {len(files)} files unverified")
    else:
        report.add("FAIL", "lease.none", f"no lease at {base[:12]} names this branch; files {files[:10]}")


def _validate_lease(report, lease, profile, base_repo, head_repo, now) -> None:
    if head_repo and base_repo and head_repo != base_repo:
        report.add("FAIL", "lease.fork", f"head repository {head_repo} is not {base_repo}")
    if lease.get("repo") is None:
        if profile != "advisory":
            report.add("FAIL", "lease.repo", "the lease names no repository")
    elif base_repo and lease["repo"] != base_repo:
        report.add("FAIL", "lease.repo", f"the lease is for {lease['repo']}, not {base_repo}")
    if lease.get("revoked"):
        report.add("FAIL", "lease.revoked", "the lease has been revoked")
    if "expires_at" not in lease:
        if profile == "strict":
            report.add("FAIL", "lease.expiry", "the strict profile requires expires_at")
        return
    expires = parse_time(lease["expires_at"])
    if expires is None:
        report.add("FAIL", "lease.expiry", f"expires_at {lease['expires_at']!r} is not YYYY-MM-DDTHH:MM:SSZ")
    elif expires <= now:
        report.add("FAIL", "lease.expired", f"the lease expired at {lease['expires_at']}")


def _conflicts(report, repo, base, name, contract, leases, now) -> None:
    mine = list((contract.get("scope") or {}).get("assigned_files") or [])
    for other_name, other in leases:
        if other_name == name or not is_active(other, now):
            continue
        other_contract = contract_at(repo, base, str(other.get("contract_sha256", "")))
        if not isinstance(other_contract, dict):
            continue
        hits = overlaps(mine, list((other_contract.get("scope") or {}).get("assigned_files") or []))
        if hits:
            report.add("FAIL", "lease.conflict", f"lease {other_name} also assigns {hits}")


def evaluate(repo: str, base: str, head: str, branch: str, *, profile: str | None = None,
             base_repo: str | None = None, head_repo: str | None = None, now: str | None = None,
             verify_authorization: bool | None = None, api=None) -> tuple[int, list[str]]:
    report = Report()
    base = verify_head.rev(repo, base)
    head = verify_head.rev(repo, head)
    config = _json(show(repo, base, CONFIG))
    profile = profile or (config or {}).get("profile") or "advisory"
    if profile not in PROFILES:
        report.add("FAIL", "config.profile", f"unknown profile {profile!r}")
        return 1, report.lines
    when = parse_time(now) if now else dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    if verify_authorization is None:
        verify_authorization = profile != "advisory"
    leases = leases_at(repo, base)
    matching = [(name, lease) for name, lease in leases if lease.get("branch") == branch]
    report.add("NOTE", "profile", f"{profile}; trusted state read from {base[:12]}")
    if not matching:
        _unleased(report, repo, base, head, profile)
        return (1 if report.failed else 0), report.lines
    if len(matching) > 1:
        report.add("FAIL", "lease.ambiguous", f"{len(matching)} leases name {branch!r}: {[n for n, _ in matching]}")
        return 1, report.lines
    name, lease = matching[0]
    report.add("NOTE", "lease", f"{name} names {branch!r}")
    _validate_lease(report, lease, profile, base_repo, head_repo, when)
    digest = str(lease.get("contract_sha256", ""))
    contract = contract_at(repo, base, digest)
    if not isinstance(contract, dict):
        report.add("FAIL", "contract.missing", f"{CONTRACTS}/{digest}.json is missing or not JSON at the base")
        return 1, report.lines
    try:
        recomputed = contract_hash.contract_sha256(contract)
    except ValueError as exc:
        recomputed = f"invalid ({exc})"
    report.add("PASS" if recomputed == digest else "FAIL", "contract.hash", f"recomputed {recomputed}")
    if "scope" in lease and lease["scope"] != contract.get("scope"):
        report.add("FAIL", "lease.scope", "the lease's scope differs from its contract's scope")
    _conflicts(report, repo, base, name, contract, leases, when)
    for check_name, passed, detail in verify_head.run_checks(contract, repo, head, base, None):
        report.add("PASS" if passed else "FAIL", check_name, detail)
    if verify_authorization:
        authorize(report, api, repo, base, base_repo or "", config,
                  [f"{CONTRACTS}/{digest}.json", f"{LEASES}/{name}"])
    else:
        approved = (contract.get("review") or {}).get("approved_by")
        same = bool(approved) and not str(approved).startswith("PENDING") and lease.get("approved_by") == approved
        if profile == "advisory":
            report.add("PASS" if same else "FAIL", "contract.approved",
                       "lease and contract carry the same approval record" if same
                       else "approval record missing, PENDING or inconsistent between lease and contract")
        report.add("WARN", "auth.unverified",
                   f"{profile} profile: authorization not verified; approved_by text "
                   f"{'matches' if same else 'differs'} (a record, not authority)")
    return (1 if report.failed else 0), report.lines


def check(repo: str, base: str, head: str, branch: str) -> tuple[int, list[str]]:
    """The original entry point: profile from the base config, advisory by default."""
    return evaluate(repo, base, head, branch)


def gh_api(path: str):
    result = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip()[:200])
    return json.loads(result.stdout or "null")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=".")
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--base-repo")
    parser.add_argument("--head-repo")
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--now")
    args = parser.parse_args(argv)
    try:
        code, lines = evaluate(args.repo, args.base, args.head, args.branch, profile=args.profile,
                               base_repo=args.base_repo, head_repo=args.head_repo, now=args.now, api=gh_api)
    except (verify_head.GitError, KeyError, IndexError, TypeError) as exc:
        print(f"lease_check: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
