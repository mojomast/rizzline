#!/usr/bin/env python3
"""The rizzline-scope gate: verify a PR against the lease that names its branch.

Usage:
    lease_check.py --base BASE_SHA --head HEAD_SHA --branch HEAD_BRANCH [--repo DIR]

Leases and contracts are read with git from BASE_SHA, the commit the PR merges into, never
from the PR itself. A lease added or widened by the PR therefore changes nothing.

  - No lease names the branch: prints "not a slice" and exits 0. Branch protection's
    required review is what gates such PRs.
  - Two or more leases name the branch: exits 1 (ambiguous).
  - One lease names it:
    - its contract is .rizzline/contracts/<contract_sha256>.json at BASE_SHA, and its hash
      must recompute;
    - the lease's approved_by must equal the contract's review.approved_by, and must not be
      empty or PENDING;
    - then every verify_head.py check runs for HEAD_SHA, with scope measured from
      merge-base(BASE_SHA, HEAD_SHA).

Exit status: 0 pass or not a slice, 1 a check failed, 2 usage or git error.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import contract_hash  # noqa: E402
import verify_head  # noqa: E402

LEASES = ".rizzline/leases"
CONTRACTS = ".rizzline/contracts"


def show(repo: str, commit: str, path: str) -> str | None:
    result = subprocess.run(["git", "-C", repo, "show", f"{commit}:{path}"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else None


def leases_at(repo: str, commit: str) -> list[tuple[str, dict]]:
    listing = subprocess.run(["git", "-C", repo, "ls-tree", "-z", "--name-only", f"{commit}:{LEASES}"],
                             capture_output=True, text=True)
    if listing.returncode != 0:
        return []
    found = []
    for name in sorted(filter(None, listing.stdout.split("\0"))):
        if not name.endswith(".json"):
            continue
        try:
            body = json.loads(show(repo, commit, f"{LEASES}/{name}") or "")
        except ValueError:
            continue
        if isinstance(body, dict):
            found.append((name, body))
    return found


def check(repo: str, base: str, head: str, branch: str) -> tuple[int, list[str]]:
    base = verify_head.rev(repo, base)
    head = verify_head.rev(repo, head)
    matching = [(name, lease) for name, lease in leases_at(repo, base) if lease.get("branch") == branch]
    if not matching:
        return 0, [f"not a slice: no lease at {base[:12]} names branch {branch!r}; the required review gates this PR"]
    if len(matching) > 1:
        return 1, [f"FAIL  ambiguous: {len(matching)} leases name {branch!r}: {[name for name, _ in matching]}"]
    name, lease = matching[0]
    lines = [f"lease {name} names {branch!r}"]
    digest = str(lease.get("contract_sha256", ""))
    try:
        contract = json.loads(show(repo, base, f"{CONTRACTS}/{digest}.json") or "")
    except ValueError:
        contract = None
    if not isinstance(contract, dict):
        return 1, lines + [f"FAIL  contract {CONTRACTS}/{digest}.json is missing or not JSON at the base"]
    failures = 0
    recomputed = contract_hash.contract_sha256(contract)
    ok = recomputed == digest
    failures += not ok
    lines.append(f"{'PASS' if ok else 'FAIL'}  contract.hash     recomputed {recomputed}")
    approved = (contract.get("review") or {}).get("approved_by")
    ok = bool(approved) and not str(approved).startswith("PENDING") and lease.get("approved_by") == approved
    failures += not ok
    lines.append(f"{'PASS' if ok else 'FAIL'}  contract.approved lease and contract carry the same owner line")
    for check_name, passed, detail in verify_head.run_checks(contract, repo, head, base, None):
        failures += not passed
        lines.append(f"{'PASS' if passed else 'FAIL'}  {check_name:17} {detail}")
    return (1 if failures else 0), lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=".")
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--branch", required=True)
    args = parser.parse_args(argv)
    try:
        code, lines = check(args.repo, args.base, args.head, args.branch)
    except (verify_head.GitError, KeyError, IndexError, TypeError) as exc:
        print(f"lease_check: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
