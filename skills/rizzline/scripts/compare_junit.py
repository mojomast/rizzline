#!/usr/bin/env python3
"""Compare failing test ids between a base and a head JUnit XML report.

Usage:
    compare_junit.py BASE.xml HEAD.xml [--json]

It compares *sets* of failing or erroring ids, not counts, so one fix cannot hide one new
failure. Subtest results (pytest-subtests and similar) that appear as their own testcase
elements are compared like any other id. A missing, empty or malformed report makes the result
UNKNOWN, never clean.

Exit status: 0 no new failing ids, 1 new failing ids, 2 unknown (a report is missing or bad).
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET

FAILED_TAGS = ("failure", "error")


class ReportError(Exception):
    pass


def _case_id(case: ET.Element) -> str:
    classname = case.get("classname") or ""
    name = case.get("name") or ""
    if not name:
        raise ReportError("a testcase has no name")
    return f"{classname}::{name}" if classname else name


def load(path: str) -> tuple[set[str], set[str]]:
    """Return (all ids, failing ids) from one JUnit XML report."""
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        raise ReportError(f"{path}: {exc}") from exc
    if root.tag not in ("testsuites", "testsuite"):
        raise ReportError(f"{path}: root element is <{root.tag}>, not a JUnit report")
    seen: set[str] = set()
    failing: set[str] = set()
    for case in root.iter("testcase"):
        case_id = _case_id(case)
        seen.add(case_id)
        if any(case.find(tag) is not None for tag in FAILED_TAGS):
            failing.add(case_id)
    if not seen:
        raise ReportError(f"{path}: no testcases; the run probably did not happen")
    return seen, failing


def compare(base_path: str, head_path: str) -> dict:
    base_all, base_failing = load(base_path)
    head_all, head_failing = load(head_path)
    return {
        "base": {"tests": len(base_all), "failing": len(base_failing)},
        "head": {"tests": len(head_all), "failing": len(head_failing)},
        "new_failing": sorted(head_failing - base_failing),
        "fixed": sorted(base_failing - head_failing),
        "missing_in_head": sorted(base_all - head_all),
        "added_in_head": len(head_all - base_all),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base")
    parser.add_argument("head")
    parser.add_argument("--json", action="store_true", help="print the full result as JSON")
    args = parser.parse_args(argv)
    try:
        result = compare(args.base, args.head)
    except ReportError as exc:
        print(f"UNKNOWN: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"base: {result['base']['tests']} tests, {result['base']['failing']} failing")
        print(f"head: {result['head']['tests']} tests, {result['head']['failing']} failing")
        print(f"new failing ids: {len(result['new_failing'])}")
        for case_id in result["new_failing"]:
            print(f"  NEW  {case_id}")
        if result["missing_in_head"]:
            print(f"ids present at base but missing at head: {len(result['missing_in_head'])}")
            for case_id in result["missing_in_head"][:50]:
                print(f"  GONE {case_id}")
    return 1 if result["new_failing"] else 0


if __name__ == "__main__":
    sys.exit(main())
