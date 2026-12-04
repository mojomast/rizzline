"""Structural validation of rizzline/1 contracts (and the legacy alias acdd/1).

validate(contract) returns a list of errors, each naming the JSON path. An empty list means
valid. Standard library only.
"""

from __future__ import annotations

import re

VERSIONS = ("rizzline/1", "acdd/1")
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
CONTRACT_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
AC_ID = re.compile(r"AC-[0-9]{3}")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
TOP_LEVEL = {
    "acceptance_criteria", "authorization", "contract_version", "evidence_required", "id",
    "interfaces", "notes", "outcome", "review", "risk", "scope", "source_rev", "supersedes",
    "targets", "tdd", "title", "verification",
}
REQUIRED = ("acceptance_criteria", "contract_version", "id", "outcome", "scope", "source_rev",
            "targets", "title")
SCOPE_LISTS = ("assigned_files", "test_files", "prohibited", "read_only")
OPTIONAL_SCOPE_LISTS = ("test_support", "oracle_files")


def _strings(value) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) and item for item in value)


def _check_outcome(contract, errors):
    outcome = contract.get("outcome")
    if not isinstance(outcome, dict) or not isinstance(outcome.get("summary"), str):
        errors.append("outcome.summary must be a string")
    elif not _strings(outcome.get("observable_behavior")) or not outcome["observable_behavior"]:
        errors.append("outcome.observable_behavior must be a non-empty list of strings")


def _check_criteria(contract, errors):
    criteria = contract.get("acceptance_criteria")
    if not isinstance(criteria, list) or not criteria:
        errors.append("acceptance_criteria must be a non-empty list")
        return
    seen = set()
    for index, ac in enumerate(criteria):
        where = f"acceptance_criteria[{index}]"
        if not isinstance(ac, dict):
            errors.append(f"{where} must be an object")
            continue
        ac_id = ac.get("id")
        if not isinstance(ac_id, str) or not AC_ID.fullmatch(ac_id):
            errors.append(f"{where}.id must look like AC-001")
        elif ac_id in seen:
            errors.append(f"{where}.id {ac_id} is a duplicate")
        seen.add(ac_id)
        if not isinstance(ac.get("statement"), str) or not ac["statement"]:
            errors.append(f"{where}.statement must be a non-empty string")
        if not _strings(ac.get("tests")) or not ac["tests"]:
            errors.append(f"{where}.tests must name at least one test")
        if ac.get("verification", "test") != "test":
            errors.append(f"{where}.verification must be 'test'")
        if "regression" in ac and not isinstance(ac["regression"], bool):
            errors.append(f"{where}.regression must be a boolean")


def _check_scope(contract, errors):
    scope = contract.get("scope")
    if not isinstance(scope, dict):
        errors.append("scope must be an object")
        return
    for key in SCOPE_LISTS:
        if not _strings(scope.get(key)) and scope.get(key) != []:
            errors.append(f"scope.{key} must be a list of paths")
    if not scope.get("test_files"):
        errors.append("scope.test_files must name at least one frozen test")
    for key in OPTIONAL_SCOPE_LISTS:
        if key in scope and not _strings(scope[key]) and scope[key] != []:
            errors.append(f"scope.{key} must be a list of paths")
    for key in set(scope) - set(SCOPE_LISTS) - set(OPTIONAL_SCOPE_LISTS):
        errors.append(f"scope.{key} is not a known scope field")


def _check_targets(contract, errors):
    targets = contract.get("targets")
    if not isinstance(targets, list) or not targets:
        errors.append("targets must be a non-empty list")
        return
    for index, target in enumerate(targets):
        where = f"targets[{index}]"
        if not isinstance(target, dict):
            errors.append(f"{where} must be an object")
            continue
        if not isinstance(target.get("repo"), str) or not REPO.fullmatch(target["repo"]):
            errors.append(f"{where}.repo must be OWNER/REPO")
        for key in ("base", "red"):
            if not isinstance(target.get(key), str) or not HEX40.fullmatch(target[key]):
                errors.append(f"{where}.{key} must be a 40-hex commit sha")
        if not isinstance(target.get("red_branch"), str) or not target["red_branch"]:
            errors.append(f"{where}.red_branch must be a branch name")
    first = targets[0] if isinstance(targets[0], dict) else {}
    if contract.get("source_rev") != first.get("red"):
        errors.append("source_rev must equal targets[0].red")


def validate(contract) -> list[str]:
    if not isinstance(contract, dict):
        return ["a contract must be an object"]
    errors: list[str] = []
    for key in REQUIRED:
        if key not in contract:
            errors.append(f"{key} is required")
    for key in sorted(set(contract) - TOP_LEVEL):
        errors.append(f"{key} is not a known top-level field")
    if contract.get("contract_version") not in VERSIONS:
        errors.append(f"contract_version must be one of {', '.join(VERSIONS)}")
    if not isinstance(contract.get("id"), str) or not CONTRACT_ID.fullmatch(contract["id"]):
        errors.append("id must be kebab-case, at most 64 characters")
    if not isinstance(contract.get("title"), str) or not contract.get("title"):
        errors.append("title must be a non-empty string")
    _check_outcome(contract, errors)
    _check_criteria(contract, errors)
    _check_scope(contract, errors)
    _check_targets(contract, errors)
    if "source_rev" in contract and not (isinstance(contract["source_rev"], str)
                                         and HEX40.fullmatch(contract["source_rev"])):
        errors.append("source_rev must be a 40-hex commit sha")
    supersedes = contract.get("supersedes", [])
    if not isinstance(supersedes, list) or not all(isinstance(h, str) and HEX64.fullmatch(h) for h in supersedes):
        errors.append("supersedes must be a list of 64-hex contract hashes")
    return errors
