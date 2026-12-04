#!/usr/bin/env python3
"""Print the rizzline hash of a contract: sha256 of its canonical JSON without ``review``.

Usage:
    contract_hash.py CONTRACT.json [--expect SHA256]

The file must be canonical JSON v1 (docs/adr/0003-canonical-json-v1.md) and a valid
rizzline/1 contract; otherwise it has no identity and the exit status is 2.

Exit status: 0 printed (and matched ``--expect`` if given), 1 mismatch, 2 usage or bad input.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import canonical as canonical_lib  # noqa: E402
import contract_schema  # noqa: E402


def canonical(contract: dict) -> bytes:
    """The bytes that are hashed: canonical JSON v1 of the contract without ``review``."""
    body = {key: value for key, value in contract.items() if key != "review"}
    return canonical_module().canonical_bytes(body)


def canonical_module():
    return canonical_lib


def load_contract(path: str) -> dict:
    """Read a contract file under canonical JSON v1 (no schema check)."""
    with open(path, encoding="utf-8") as handle:
        return canonical_lib.loads_strict(handle.read())


def contract_sha256(contract: dict) -> str:
    return hashlib.sha256(canonical(contract)).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("contract")
    parser.add_argument("--expect", metavar="SHA256")
    args = parser.parse_args(argv)
    try:
        contract = load_contract(args.contract)
    except (OSError, canonical_lib.CanonicalError) as exc:
        print(f"contract_hash: {args.contract}: {exc}", file=sys.stderr)
        return 2
    errors = contract_schema.validate(contract)
    if errors:
        for error in errors:
            print(f"contract_hash: schema: {error}", file=sys.stderr)
        return 2
    digest = contract_sha256(contract)
    print(digest)
    if args.expect and args.expect.lower() != digest:
        print(f"contract_hash: MISMATCH, expected {args.expect}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
