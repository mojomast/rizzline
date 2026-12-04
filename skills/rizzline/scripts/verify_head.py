#!/usr/bin/env python3
"""Verify a slice head against its contract: RED provenance, ancestry, scope and frozen tests.

Usage:
    verify_head.py CONTRACT.json [--repo DIR] [--head REV] [--base-ref REV] [--old REV]

    CONTRACT.json  the frozen contract (scope, targets[0].base/red, source_rev)
    --repo         the git checkout to inspect (default: current directory)
    --head         the head to verify (default: HEAD); pass the PR's exact head sha
    --base-ref     the branch the PR merges into, e.g. origin/main (default: the contract base).
                   Scope is measured from merge-base(base-ref, head), so base merges are not
                   counted as slice changes.
    --old          a previously verified head; the new head must fast-forward from it

Checks, each reported PASS or FAIL:
  red.parent        the RED has exactly one parent, the contract's base
  red.tests_only    BASE..RED adds or changes only files in scope.test_files
  red.source_rev    source_rev equals targets[0].red
  ancestry.red      the RED is an ancestor of the head
  ancestry.old      --old is an ancestor of the head (when given)
  scope.assigned    every file changed from merge-base to head is assigned or frozen (tests, support)
  scope.prohibited  no changed file matches scope.prohibited or scope.read_only
  frozen.declared   every non-wildcard test_files / test_support path exists at the RED
  frozen.blobs      every file in the frozen set exists at the head with the RED's blob
  frozen.additions  no file at the head matches a frozen pattern unless it is in the frozen set
  oracle.files      test-oracle files (conftest.py, pytest.ini, tox.ini, setup.cfg,
                    pyproject.toml, plus scope.oracle_files) are unchanged unless assigned

The frozen set is resolved from the RED tree: every path matching scope.test_files or
scope.test_support (fnmatch, where * also matches /). It is a deterministic function of the RED
commit and the contract, so any verifier recomputes the same set.

Exit status: 0 all PASS, 1 any FAIL, 2 usage error or git failure.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import subprocess
import sys


class GitError(Exception):
    pass


def git(repo: str, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result


def rev(repo: str, name: str) -> str:
    if name.startswith("-"):
        raise GitError(f"refusing revision that starts with '-': {name!r}")
    return git(repo, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}").stdout.strip()


def changed(repo: str, old: str, new: str) -> list[str]:
    out = git(repo, "diff", "--name-only", "--no-renames", old, new).stdout
    return [line for line in out.splitlines() if line]


def blob(repo: str, commit: str, path: str) -> str | None:
    result = git(repo, "rev-parse", "--verify", "--quiet", f"{commit}:{path}", check=False)
    return result.stdout.strip() if result.returncode == 0 else None


ORACLE_DEFAULTS = ("conftest.py", "*/conftest.py", "pytest.ini", "tox.ini", "setup.cfg", "pyproject.toml")


def tree(repo: str, commit: str) -> dict[str, str]:
    """Every blob path at commit, with its blob sha."""
    out = git(repo, "ls-tree", "-r", "-z", "--full-tree", commit).stdout
    files = {}
    for entry in filter(None, out.split("\0")):
        meta, path = entry.split("\t", 1)
        kind, sha = meta.split()[1:3]
        if kind == "blob":
            files[path] = sha
    return files


def frozen_patterns(contract: dict) -> list[str]:
    scope = contract.get("scope") or {}
    return list(scope.get("test_files") or []) + list(scope.get("test_support") or [])


def frozen_set(repo: str, red: str, contract: dict) -> dict[str, str]:
    """The frozen set: {path: blob} for every path at the RED matching a frozen pattern."""
    patterns = frozen_patterns(contract)
    return {path: sha for path, sha in sorted(tree(repo, rev(repo, red)).items()) if matches(path, patterns)}


def matches(path: str, patterns: list[str]) -> bool:
    return any(path == pattern or fnmatch.fnmatchcase(path, pattern) for pattern in patterns)


def is_ancestor(repo: str, older: str, newer: str) -> bool:
    return git(repo, "merge-base", "--is-ancestor", older, newer, check=False).returncode == 0


def run_checks(contract: dict, repo: str, head_name: str, base_ref: str | None, old: str | None) -> list:
    scope = contract.get("scope") or {}
    target = (contract.get("targets") or [{}])[0]
    assigned = list(scope.get("assigned_files") or [])
    tests = list(scope.get("test_files") or [])
    frozen_out = list(scope.get("prohibited") or []) + list(scope.get("read_only") or [])
    base, red, head = rev(repo, target["base"]), rev(repo, target["red"]), rev(repo, head_name)

    checks = []

    def record(name: str, ok: bool, detail: str) -> None:
        checks.append((name, ok, detail))

    parents = git(repo, "rev-list", "--parents", "-n", "1", red).stdout.split()[1:]
    record("red.parent", parents == [base], f"parents {parents}, base {base}")
    red_files = changed(repo, base, red)
    stray = [path for path in red_files if not matches(path, frozen_patterns(contract))]
    record("red.tests_only", bool(red_files) and not stray, f"changed {red_files}; not test files {stray}")
    record("red.source_rev", contract.get("source_rev") == target.get("red"),
           f"source_rev {contract.get('source_rev')}, targets[0].red {target.get('red')}")

    record("ancestry.red", is_ancestor(repo, red, head), f"{red} -> {head}")
    if old:
        record("ancestry.old", is_ancestor(repo, rev(repo, old), head), f"{old} -> {head}")

    start = git(repo, "merge-base", rev(repo, base_ref) if base_ref else base, head).stdout.strip()
    slice_files = changed(repo, start, head)
    outside = [path for path in slice_files if not (matches(path, assigned) or matches(path, frozen_patterns(contract)))]
    record("scope.assigned", not outside, f"from {start[:12]}: {len(slice_files)} files; outside lease {outside}")
    forbidden = [path for path in slice_files if matches(path, frozen_out)]
    record("scope.prohibited", not forbidden, f"prohibited or read-only touched {forbidden}")

    frozen = frozen_set(repo, red, contract)
    red_tree = tree(repo, red)
    declared = [p for p in frozen_patterns(contract) if not any(ch in p for ch in "*?[") and p not in red_tree]
    record("frozen.declared", not declared, f"declared frozen paths absent at the RED {declared}")
    head_tree = tree(repo, head)
    drift = sorted(path for path, sha in frozen.items() if head_tree.get(path) != sha)
    record("frozen.blobs", not drift, f"{len(frozen)} frozen files; changed, deleted or renamed {drift}")
    added = sorted(path for path in head_tree if matches(path, frozen_patterns(contract)) and path not in frozen)
    record("frozen.additions", not added, f"new files under frozen patterns {added}")
    oracle = list(ORACLE_DEFAULTS) + list(scope.get("oracle_files") or [])
    oracle_changed = [path for path in slice_files if matches(path, oracle)]
    unassigned = [path for path in oracle_changed if not matches(path, assigned)]
    record("oracle.files", not unassigned,
           f"oracle files changed without assignment {unassigned}" if unassigned
           else f"assigned oracle files changed {oracle_changed}; required-test evidence must confirm the frozen tests still ran")
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("contract")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--base-ref")
    parser.add_argument("--old")
    args = parser.parse_args(argv)
    try:
        with open(args.contract, encoding="utf-8") as handle:
            contract = json.load(handle)
        checks = run_checks(contract, args.repo, args.head, args.base_ref, args.old)
    except (OSError, ValueError, KeyError, IndexError, GitError) as exc:
        print(f"verify_head: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    for name, ok, detail in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name:17} {detail}")
    return 0 if all(ok for _, ok, _ in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
