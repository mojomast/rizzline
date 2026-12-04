#!/usr/bin/env python3
"""Check JUnit XML test evidence: required ids at the head, and base-vs-head regressions.

Usage:
    compare_junit.py HEAD.xml --required IDS.txt [--json]
    compare_junit.py BASE.xml HEAD.xml [--required IDS.txt] [--json]

IDS.txt lists one required test id per line, as `classname::name` (the form this tool prints).
Blank lines and lines starting with # are ignored.

**Required ids** (`--required`): each id must appear exactly once at the head and pass. Each
problem is reported with its reason:
- `missing`: the id isn't in the report;
- `skipped`: the id was skipped;
- `duplicate`: the id appears more than once, which is ambiguous;
- `failing`: the id failed or errored.

**Base comparison** (two reports): these fail:
- an id that fails or errors at the head but not at the base;
- an id that ran at the base but is skipped at the head;
- an id present at the base but missing at the head.

Failures present in both reports are tolerated: those are environmental.

**Unknown** (exit 2), never clean:
- a report that is missing, empty or malformed, or has no testcases;
- a testsuite whose declared `tests` count disagrees with its testcases (an incomplete run);
- an empty required list.

A report is evidence only if a trusted runner produced it at the exact head
(docs/threat-model.md, T8). This tool checks content, not provenance.

Exit status: 0 clean, 1 a required id or regression failed, 2 unknown.
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict

FAILED_TAGS = ("failure", "error")


class ReportError(Exception):
    pass


def _case_id(case: ET.Element) -> str:
    classname = case.get("classname") or ""
    name = case.get("name") or ""
    if not name:
        raise ReportError("a testcase has no name")
    return f"{classname}::{name}" if classname else name


def _outcome(case: ET.Element) -> str:
    if any(case.find(tag) is not None for tag in FAILED_TAGS):
        return "failed"
    if case.find("skipped") is not None:
        return "skipped"
    return "passed"


def load_report(path: str) -> dict[str, list[str]]:
    """Map every test id to the list of its outcomes (more than one entry means duplicates)."""
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        raise ReportError(f"{path}: {exc}") from exc
    if root.tag not in ("testsuites", "testsuite"):
        raise ReportError(f"{path}: root element is <{root.tag}>, not a JUnit report")
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    for suite in suites:
        declared = suite.get("tests")
        direct = len(suite.findall("testcase"))
        if declared is not None and declared.isdigit() and int(declared) != direct and not suite.findall("testsuite"):
            raise ReportError(f"{path}: incomplete run: suite {suite.get('name')!r} declares {declared} tests, has {direct}")
    cases: dict[str, list[str]] = defaultdict(list)
    for case in root.iter("testcase"):
        cases[_case_id(case)].append(_outcome(case))
    if not cases:
        raise ReportError(f"{path}: no testcases; the run probably did not happen")
    return dict(cases)


def load(path: str) -> tuple[set[str], set[str]]:
    """Return (all ids, failing ids). Kept for callers of the original API."""
    cases = load_report(path)
    return set(cases), {case_id for case_id, outcomes in cases.items() if "failed" in outcomes}


def read_required(path: str) -> list[str]:
    try:
        with open(path, encoding="utf-8") as handle:
            ids = [line.strip() for line in handle if line.strip() and not line.lstrip().startswith("#")]
    except OSError as exc:
        raise ReportError(f"{path}: {exc}") from exc
    if not ids:
        raise ReportError(f"{path}: the required list is empty")
    return ids


def check_required(cases: dict[str, list[str]], required: list[str]) -> list[tuple[str, str]]:
    problems = []
    for case_id in required:
        outcomes = cases.get(case_id)
        if not outcomes:
            problems.append((case_id, "missing"))
        elif len(outcomes) > 1:
            problems.append((case_id, "duplicate"))
        elif outcomes[0] == "skipped":
            problems.append((case_id, "skipped"))
        elif outcomes[0] == "failed":
            problems.append((case_id, "failing"))
    return problems


def compare_cases(base: dict[str, list[str]], head: dict[str, list[str]]) -> dict:
    def failing(cases):
        return {case_id for case_id, outcomes in cases.items() if "failed" in outcomes}

    def ran(cases):
        return {case_id for case_id, outcomes in cases.items() if any(o != "skipped" for o in outcomes)}

    def skipped(cases):
        return {case_id for case_id, outcomes in cases.items() if all(o == "skipped" for o in outcomes)}

    return {
        "base": {"tests": len(base), "failing": len(failing(base))},
        "head": {"tests": len(head), "failing": len(failing(head))},
        "new_failing": sorted(failing(head) - failing(base)),
        "newly_skipped": sorted(ran(base) & skipped(head)),
        "missing_in_head": sorted(set(base) - set(head)),
        "fixed": sorted(failing(base) - failing(head)),
        "added_in_head": len(set(head) - set(base)),
    }


def compare(base_path: str, head_path: str) -> dict:
    return compare_cases(load_report(base_path), load_report(head_path))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("reports", nargs="+", metavar="REPORT", help="HEAD, or BASE HEAD")
    parser.add_argument("--required", metavar="IDS")
    parser.add_argument("--json", action="store_true", help="print the full result as JSON")
    args = parser.parse_args(argv)
    if len(args.reports) > 2 or (len(args.reports) == 1 and not args.required):
        print("UNKNOWN: give BASE HEAD, or HEAD with --required", file=sys.stderr)
        return 2
    try:
        head = load_report(args.reports[-1])
        result = compare_cases(load_report(args.reports[0]), head) if len(args.reports) == 2 else {}
        if args.required:
            result["required"] = [{"id": i, "reason": r} for i, r in check_required(head, read_required(args.required))]
    except ReportError as exc:
        print(f"UNKNOWN: {exc}", file=sys.stderr)
        return 2
    bad = bool(result.get("new_failing") or result.get("newly_skipped") or result.get("missing_in_head")
               or result.get("required"))
    if args.json:
        print(json.dumps(result, indent=2))
        return 1 if bad else 0
    if "base" in result:
        print(f"base: {result['base']['tests']} tests, {result['base']['failing']} failing")
        print(f"head: {result['head']['tests']} tests, {result['head']['failing']} failing")
        for key, label in (("new_failing", "new failing"), ("newly_skipped", "newly skipped"), ("missing_in_head", "missing at head")):
            for case_id in result[key]:
                print(f"  {label:15} {case_id}")
    for problem in result.get("required", []):
        print(f"  REQUIRED {problem['reason']:9} {problem['id']}")
    print("FAIL" if bad else "OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
