# ADR-0003: Canonical JSON v1 for contract identity

**Status:** proposed (2026-12-04)

## Context

Contract identity is `sha256(json.dumps(..., sort_keys, separators, ensure_ascii))` without
`review`. That depends on Python's behaviour for duplicate keys, floats, NaN and non-ASCII key
order (A-3.8).

## Decision

Keep the byte format, so that existing hashes, including those in production factories, stay
valid. Make it unambiguous by restricting the data model, and reject everything outside it.

**Restricted data model:**
- objects with unique keys, each key matching `[\x20-\x7e]*` (printable ASCII);
- arrays;
- strings (any Unicode; non-ASCII is escaped as `\uXXXX`, lowercase hex, with surrogate
  pairs above U+FFFF);
- integers in [-(2^53-1), 2^53-1];
- `true`, `false` and `null`.

**Refused:** floats (including `1.0`), NaN and the infinities, duplicate keys, non-ASCII keys,
a top-level value that isn't an object, and a byte-order mark.

**Canonical bytes:** keys sorted by byte value (identical to code-point order for ASCII), no
insignificant whitespace, separators `,` and `:`, and Python's `ensure_ascii` escaping:
- `\"` and `\\`;
- `\n`, `\r`, `\t`, `\b` and `\f`;
- other control characters as `\u00XX`.

**Identity:** sha256 of the canonical bytes of the contract with its top-level `review` member
removed. Written as 64 lowercase hex digits.

**Versioning:** `contract_version` must be a known version. Today that is `rizzline/1`, plus the
legacy alias `acdd/1` with the same schema. An unknown version is refused, never "best effort".

## Alternatives considered

RFC 8785 (JCS) is a published standard, but it changes the escaping of non-ASCII text, so every
existing hash would change. The restricted model makes our format implementable in any language
from the spec and its test vectors. A JCS-based `rizzline/2` can be added later, with an
explicit migration.

## Consequences

- An implementation in another language needs only a JSON parser that reports duplicate keys,
  plus the escaping table above.
- Phase 4 publishes test vectors.
