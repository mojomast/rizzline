"""Canonical JSON v1 (docs/adr/0003-canonical-json-v1.md): strict parsing and canonical bytes.

The restricted data model:
- objects with unique printable-ASCII keys;
- arrays and strings;
- integers in ±(2**53 - 1);
- true, false and null.

Anything else (floats, NaN, duplicate keys, non-ASCII keys, a byte-order mark, a non-object top
level) is refused, so every conforming implementation computes the same bytes.
"""

from __future__ import annotations

import json
import re

MAX_SAFE_INTEGER = 2**53 - 1
KEY = re.compile(r"[\x20-\x7e]*")


class CanonicalError(ValueError):
    """The input is outside canonical JSON v1."""


def _pairs(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise CanonicalError(f"duplicate key {key!r}")
        seen[key] = value
    return seen


def _no_float(text):
    raise CanonicalError(f"float {text} is not allowed; use an integer or a string")


def _no_constant(text):
    raise CanonicalError(f"{text} is not a JSON number")


def check_model(value, path: str = "$") -> None:
    """Raise CanonicalError if value is outside the restricted data model."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return
    if isinstance(value, int):
        if abs(value) > MAX_SAFE_INTEGER:
            raise CanonicalError(f"integer out of range at {path}")
        return
    if isinstance(value, float):
        raise CanonicalError(f"float at {path} is not allowed")
    if isinstance(value, list):
        for index, item in enumerate(value):
            check_model(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str) or not KEY.fullmatch(key):
                raise CanonicalError(f"key {key!r} at {path} must be printable ASCII")
            check_model(item, f"{path}.{key}")
        return
    raise CanonicalError(f"unsupported type {type(value).__name__} at {path}")


def loads_strict(text: str):
    """Parse text as canonical JSON v1; the top level must be an object."""
    if text.startswith("﻿"):
        raise CanonicalError("a byte-order mark is not allowed")
    try:
        value = json.loads(text, object_pairs_hook=_pairs, parse_float=_no_float, parse_constant=_no_constant)
    except CanonicalError:
        raise
    except ValueError as exc:
        raise CanonicalError(f"not JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise CanonicalError("the top-level value must be an object")
    check_model(value)
    return value


def canonical_bytes(value) -> bytes:
    """Canonical bytes: sorted keys, no whitespace, ASCII with \\u escapes."""
    check_model(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")
