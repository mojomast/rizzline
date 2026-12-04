#!/usr/bin/env python3
"""Print the rizzline hash of a contract: sha256 of its canonical JSON without ``review``.

Usage:
    contract_hash.py CONTRACT.json [--expect SHA256]

Exit status: 0 printed (and matched ``--expect`` if given), 1 mismatch, 2 usage or bad input.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys


def canonical(contract: dict) -> bytes:
    """The bytes that are hashed: sorted keys, no whitespace, ASCII only, ``review`` removed."""
    body = {key: value for key, value in contract.items() if key != "review"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def contract_sha256(contract: dict) -> str:
    return hashlib.sha256(canonical(contract)).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("contract")
    parser.add_argument("--expect", metavar="SHA256")
    args = parser.parse_args(argv)
    try:
        with open(args.contract, encoding="utf-8") as handle:
            contract = json.load(handle)
    except (OSError, ValueError) as exc:
        print(f"contract_hash: cannot read {args.contract}: {exc}", file=sys.stderr)
        return 2
    if not isinstance(contract, dict):
        print("contract_hash: a contract must be a JSON object", file=sys.stderr)
        return 2
    digest = contract_sha256(contract)
    print(digest)
    if args.expect and args.expect.lower() != digest:
        print(f"contract_hash: MISMATCH, expected {args.expect}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
