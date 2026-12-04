"""RED (RZ-01 canonical-contract-v1): contract identity is unambiguous and schema-checked.

Protects INV-01 and INV-02 (docs/invariants.md); decision in docs/adr/0003-canonical-json-v1.md.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "rizzline" / "scripts"
TEMPLATE = Path(__file__).resolve().parents[1] / "skills" / "rizzline" / "templates" / "contract.example.json"
sys.path.insert(0, str(SCRIPTS))

import contract_hash  # noqa: E402

# Today's identity of the shipped example; valid contracts must keep their hash (AC-007).
TEMPLATE_SHA256 = "70e0a44754735e8eb2aef4d3c54946665e42f03a5ced176423e46b3cdf87e2c4"


def canonical():
    import canonical as module  # added by RZ-01
    return module


def schema():
    import contract_schema as module  # added by RZ-01
    return module


def valid_contract() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


class StrictParsingTests(unittest.TestCase):
    """AC-001: only the restricted canonical data model parses."""

    def refused(self, text: str, reason: str) -> None:
        with self.assertRaises(canonical().CanonicalError) as caught:
            canonical().loads_strict(text)
        self.assertIn(reason, str(caught.exception))

    def test_duplicate_keys_are_refused_at_any_depth(self):
        self.refused('{"a": 1, "a": 2}', "duplicate key")
        self.refused('{"a": {"b": 1, "b": 1}}', "duplicate key")

    def test_nan_and_infinity_are_refused(self):
        for text in ('{"a": NaN}', '{"a": Infinity}', '{"a": -Infinity}'):
            with self.subTest(text=text):
                self.refused(text, "not a JSON number")

    def test_floats_are_refused(self):
        for text in ('{"a": 1.0}', '{"a": 1e3}', '{"a": -0.5}'):
            with self.subTest(text=text):
                self.refused(text, "float")

    def test_integers_outside_the_safe_range_are_refused(self):
        self.refused('{"a": 9007199254740992}', "integer out of range")
        self.assertEqual(canonical().loads_strict('{"a": 9007199254740991}'), {"a": 9007199254740991})

    def test_non_ascii_keys_are_refused_but_non_ascii_values_are_kept(self):
        self.refused('{"café": 1}', "key")
        self.assertEqual(canonical().loads_strict('{"t": "café"}'), {"t": "café"})

    def test_a_byte_order_mark_and_a_non_object_top_level_are_refused(self):
        self.refused('﻿{"a": 1}', "byte-order mark")
        self.refused('[1, 2]', "top-level")


class CanonicalBytesTests(unittest.TestCase):
    """AC-002: canonical bytes follow ADR-0003 exactly."""

    def test_known_vector(self):
        value = {"b": [1, True, None], "a": "é\n\U0001F600\"\\", "c": {"z": "", "y": -3}}
        expected = b'{"a":"\\u00e9\\n\\ud83d\\ude00\\"\\\\","b":[1,true,null],"c":{"y":-3,"z":""}}'
        self.assertEqual(canonical().canonical_bytes(value), expected)

    def test_canonical_bytes_refuse_values_outside_the_model(self):
        for bad in ({"a": 1.5}, {"a": float("nan")}, {"é": 1}, {1: "x"}):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(canonical().CanonicalError):
                    canonical().canonical_bytes(bad)

    def test_contract_sha256_refuses_values_outside_the_model(self):
        with self.assertRaises(canonical().CanonicalError):
            contract_hash.contract_sha256({"id": "x", "n": 1.0})


class SchemaTests(unittest.TestCase):
    """AC-003 to AC-005: a contract must satisfy the rizzline/1 schema to have an identity."""

    def errors(self, contract: dict) -> list:
        return schema().validate(contract)

    def test_the_shipped_example_is_valid(self):
        self.assertEqual(self.errors(valid_contract()), [])

    def test_missing_required_fields_are_named_by_path(self):
        contract = valid_contract()
        del contract["scope"]["assigned_files"]
        del contract["targets"][0]["red"]
        found = " | ".join(self.errors(contract))
        self.assertIn("scope.assigned_files", found)
        self.assertIn("targets[0].red", found)

    def test_unknown_contract_versions_are_refused(self):
        contract = valid_contract()
        contract["contract_version"] = "rizzline/99"
        self.assertTrue(any("contract_version" in error for error in self.errors(contract)))
        contract["contract_version"] = "acdd/1"
        self.assertEqual(self.errors(contract), [])

    def test_criteria_need_unique_ids_and_at_least_one_test(self):
        contract = valid_contract()
        contract["acceptance_criteria"][1]["id"] = "AC-001"
        contract["acceptance_criteria"][2]["tests"] = []
        found = " | ".join(self.errors(contract))
        self.assertIn("duplicate", found)
        self.assertIn("acceptance_criteria[2].tests", found)

    def test_shas_and_source_rev_are_checked(self):
        contract = valid_contract()
        contract["targets"][0]["base"] = "abc"
        contract["source_rev"] = "2" * 40
        found = " | ".join(self.errors(contract))
        self.assertIn("targets[0].base", found)
        self.assertIn("source_rev", found)

    def test_unknown_top_level_keys_are_refused(self):
        contract = valid_contract()
        contract["approved"] = True
        self.assertTrue(any("approved" in error for error in self.errors(contract)))


class IdentityTests(unittest.TestCase):
    """AC-006 and AC-007: the CLI refuses invalid contracts; valid ones keep their hash."""

    def run_cli(self, text: str) -> int:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "c.json")
            path.write_text(text, encoding="utf-8")
            return contract_hash.main([str(path)])

    def test_cli_exits_2_on_a_duplicate_key_or_a_schema_error(self):
        text = TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual(self.run_cli(text.replace('"title":', '"id": "evil", "title":', 1)), 2)
        broken = valid_contract()
        del broken["scope"]
        self.assertEqual(self.run_cli(json.dumps(broken)), 2)

    def test_the_example_keeps_its_identity(self):
        self.assertEqual(contract_hash.contract_sha256(valid_contract()), TEMPLATE_SHA256)
        self.assertEqual(self.run_cli(TEMPLATE.read_text(encoding="utf-8")), 0)


if __name__ == "__main__":
    unittest.main()
