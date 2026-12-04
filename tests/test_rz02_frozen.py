"""RED (RZ-02 frozen-set-integrity): the frozen set is resolved at the RED and cannot shrink,
change or grow, and test-oracle files are frozen by default.

Protects INV-03 (docs/invariants.md). Audit findings A-3.3a, A-3.3b, A-3.3c, B-06.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "rizzline" / "scripts"))

import verify_head  # noqa: E402
from test_scripts import RepoCase  # noqa: E402


class WildcardCase(RepoCase):
    """Base has app/limits.py; the RED adds two tests matched by a wildcard and a fixture."""

    def setUp(self):
        super().setUp()
        self.git("checkout", "-q", "-b", "red2", self.base)
        self.write("tests/test_one.py", "def test_one():\n    assert False\n")
        self.write("tests/test_two.py", "def test_two():\n    assert False\n")
        self.write("tests/fixtures/data.json", "{}\n")
        self.red = self.commit("red")
        self.contract = {
            "scope": {"assigned_files": ["app/limits.py"], "test_files": ["tests/test_*.py"],
                      "test_support": ["tests/fixtures/*"], "prohibited": [], "read_only": []},
            "targets": [{"base": self.base, "red": self.red}],
            "source_rev": self.red,
        }

    def checks(self) -> dict[str, bool]:
        return {name: ok for name, ok, _ in verify_head.run_checks(self.contract, self.repo, "HEAD", None, None)}

    def assert_fails(self, name: str) -> None:
        results = self.checks()
        self.assertIn(name, results, results)
        self.assertFalse(results[name], results)


class FrozenSetTests(WildcardCase):
    def test_the_frozen_set_is_resolved_from_the_red_tree(self):
        frozen = verify_head.frozen_set(self.repo, self.red, self.contract)
        self.assertEqual(sorted(frozen), ["tests/fixtures/data.json", "tests/test_one.py", "tests/test_two.py"])
        self.assertTrue(all(len(blob) == 40 for blob in frozen.values()))

    def test_a_clean_slice_passes_every_check(self):
        self.write("app/limits.py", "x = 2\n")
        self.commit("slice")
        self.assertTrue(all(self.checks().values()), self.checks())

    def test_editing_a_wildcard_frozen_test_fails(self):
        self.write("tests/test_one.py", "def test_one():\n    assert True\n")
        self.commit("edit")
        self.assert_fails("frozen.blobs")

    def test_deleting_a_wildcard_frozen_test_fails(self):
        self.git("rm", "-q", "tests/test_two.py")
        self.commit("delete")
        self.assert_fails("frozen.blobs")

    def test_renaming_a_frozen_test_out_of_the_pattern_fails(self):
        self.git("mv", "tests/test_two.py", "tests/disabled_two.py")
        self.commit("rename")
        self.assert_fails("frozen.blobs")

    def test_adding_a_file_under_a_frozen_pattern_fails(self):
        self.write("tests/test_three.py", "def test_three():\n    assert True\n")
        self.commit("add")
        self.assert_fails("frozen.additions")

    def test_editing_a_frozen_fixture_fails(self):
        self.write("tests/fixtures/data.json", '{"x": 1}\n')
        self.commit("fixture")
        self.assert_fails("frozen.blobs")

    def test_a_named_test_file_missing_at_the_red_fails(self):
        self.contract["scope"]["test_files"] = ["tests/test_*.py", "tests/test_absent.py"]
        self.write("app/limits.py", "x = 2\n")
        self.commit("slice")
        self.assert_fails("frozen.declared")

    def test_the_red_may_add_declared_support_files(self):
        self.write("app/limits.py", "x = 2\n")
        self.commit("slice")
        self.assertTrue(self.checks()["red.tests_only"])


class OracleTests(WildcardCase):
    def test_a_new_conftest_fails_as_an_oracle_change(self):
        self.write("tests/conftest.py", "def pytest_runtest_makereport(item, call):\n    pass\n")
        self.commit("conftest")
        self.assert_fails("oracle.files")

    def test_an_unassigned_test_config_change_fails_as_an_oracle_change(self):
        self.write("pytest.ini", "[pytest]\naddopts = --deselect tests/test_one.py::test_one\n")
        self.commit("deselect")
        self.assert_fails("oracle.files")

    def test_contract_declared_oracle_files_are_frozen_too(self):
        self.write("app/config.py", "c = 2\n")
        self.contract["scope"]["oracle_files"] = ["app/config.py"]
        self.contract["scope"]["assigned_files"] = ["app/limits.py"]
        self.commit("oracle edit")
        self.assert_fails("oracle.files")

    def test_an_assigned_oracle_file_passes_but_is_named(self):
        self.contract["scope"]["assigned_files"] = ["app/limits.py", "pyproject.toml"]
        self.write("pyproject.toml", "[project]\nname = 'x'\n")
        self.commit("assigned")
        checks = verify_head.run_checks(self.contract, self.repo, "HEAD", None, None)
        oracle = [(ok, detail) for name, ok, detail in checks if name == "oracle.files"]
        self.assertEqual(len(oracle), 1)
        self.assertTrue(oracle[0][0])
        self.assertIn("pyproject.toml", oracle[0][1])


if __name__ == "__main__":
    unittest.main()
