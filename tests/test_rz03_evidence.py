"""RED (RZ-03 required-test-evidence): required tests must be present once, run and pass;
missing or ambiguous evidence is never clean.

Protects INV-04 (docs/invariants.md). Audit findings A-3.4a, A-3.4b, A-3.4c, A-3.4d.
"""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "rizzline" / "scripts"))

import compare_junit  # noqa: E402

OUTCOME = {"pass": "", "fail": "<failure message='x'/>", "error": "<error message='x'/>",
           "skip": "<skipped message='x'/>"}


def report(cases: list[tuple[str, str]], declared: int | None = None) -> str:
    rows = "".join(f'<testcase classname="t" name="{name}">{OUTCOME[outcome]}</testcase>'
                   for name, outcome in cases)
    attr = f' tests="{declared if declared is not None else len(cases)}"'
    return f'<testsuites><testsuite name="s"{attr}>{rows}</testsuite></testsuites>'


class EvidenceCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def file(self, name: str, text: str) -> str:
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def run_main(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = compare_junit.main(list(args))
        return code, out.getvalue() + err.getvalue()

    def required(self, *ids: str) -> str:
        return self.file("required.txt", "# frozen ids\n\n" + "\n".join(ids) + "\n")


class RequiredIdTests(EvidenceCase):
    """AC-001 to AC-005: every required id present once and passing at the head."""

    def test_all_required_ids_passing_exits_0(self):
        head = self.file("h.xml", report([("a", "pass"), ("b", "pass"), ("extra", "fail")]))
        code, _ = self.run_main(head, "--required", self.required("t::a", "t::b"))
        self.assertEqual(code, 0)

    def test_a_missing_required_id_fails_and_is_named(self):
        head = self.file("h.xml", report([("a", "pass")]))
        code, text = self.run_main(head, "--required", self.required("t::a", "t::b"))
        self.assertEqual(code, 1)
        self.assertIn("missing", text)
        self.assertIn("t::b", text)

    def test_a_skipped_required_id_fails(self):
        head = self.file("h.xml", report([("a", "skip")]))
        code, text = self.run_main(head, "--required", self.required("t::a"))
        self.assertEqual(code, 1)
        self.assertIn("skipped", text)

    def test_a_duplicated_required_id_fails_as_ambiguous(self):
        head = self.file("h.xml", report([("a", "pass"), ("a", "pass")]))
        code, text = self.run_main(head, "--required", self.required("t::a"))
        self.assertEqual(code, 1)
        self.assertIn("duplicate", text)

    def test_a_failing_or_erroring_required_id_fails(self):
        for outcome in ("fail", "error"):
            with self.subTest(outcome=outcome):
                head = self.file("h.xml", report([("a", outcome)]))
                code, text = self.run_main(head, "--required", self.required("t::a"))
                self.assertEqual(code, 1)
                self.assertIn("failing", text)

    def test_check_required_reports_every_reason_at_once(self):
        head = self.file("h.xml", report([("b", "skip"), ("c", "pass"), ("c", "fail"), ("d", "fail")]))
        found = dict(compare_junit.check_required(compare_junit.load_report(head), ["t::a", "t::b", "t::c", "t::d"]))
        self.assertEqual(found, {"t::a": "missing", "t::b": "skipped", "t::c": "duplicate", "t::d": "failing"})


class UnknownEvidenceTests(EvidenceCase):
    """AC-006: missing, empty, malformed or incomplete evidence is UNKNOWN (exit 2), never clean."""

    def test_empty_malformed_and_absent_reports_are_unknown(self):
        required = self.required("t::a")
        for text in ("", "not xml", "<html/>", "<testsuites></testsuites>"):
            with self.subTest(text=text):
                self.assertEqual(self.run_main(self.file("h.xml", text), "--required", required)[0], 2)
        self.assertEqual(self.run_main(str(self.dir / "absent.xml"), "--required", required)[0], 2)

    def test_an_empty_required_list_is_a_misconfiguration(self):
        head = self.file("h.xml", report([("a", "pass")]))
        self.assertEqual(self.run_main(head, "--required", self.file("r.txt", "# nothing\n"))[0], 2)

    def test_a_suite_with_fewer_cases_than_declared_is_incomplete(self):
        head = self.file("h.xml", report([("a", "pass")], declared=3))
        code, text = self.run_main(head, "--required", self.required("t::a"))
        self.assertEqual(code, 2)
        self.assertIn("incomplete", text)


class BaseComparisonTests(EvidenceCase):
    """AC-007 and AC-008: comparing with the base fails closed on skips and disappearances."""

    def test_a_test_skipped_at_head_but_run_at_base_fails(self):
        base = self.file("b.xml", report([("a", "pass"), ("b", "pass")]))
        head = self.file("h.xml", report([("a", "skip"), ("b", "pass")]))
        code, text = self.run_main(base, head)
        self.assertEqual(code, 1)
        self.assertIn("skipped", text)

    def test_a_test_present_at_base_but_missing_at_head_fails(self):
        base = self.file("b.xml", report([("a", "pass"), ("b", "pass")]))
        head = self.file("h.xml", report([("b", "pass")]))
        self.assertEqual(self.run_main(base, head)[0], 1)

    def test_same_failures_at_base_and_head_still_exit_0(self):
        base = self.file("b.xml", report([("a", "error"), ("b", "pass")]))
        head = self.file("h.xml", report([("a", "error"), ("b", "pass"), ("c", "pass")]))
        self.assertEqual(self.run_main(base, head)[0], 0)

    def test_base_comparison_and_required_ids_combine(self):
        base = self.file("b.xml", report([("a", "pass")]))
        head = self.file("h.xml", report([("a", "pass")]))
        self.assertEqual(self.run_main(base, head, "--required", self.required("t::a", "t::z"))[0], 1)


if __name__ == "__main__":
    unittest.main()
