"""RED (RZ-07 merge-eligibility): merge_gate.py decides eligibility at one exact head from the
complete, latest, correctly sourced evidence, and fails closed on anything else.

Protects INV-12 (docs/invariants.md). Audit findings A-3.7a to A-3.7e.
"""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "rizzline" / "scripts"))

REPO = "OWNER/app"
HEAD = "a" * 40
BASE = "b" * 40
ACTIONS = 15368
OTHER_APP = 999


def merge_gate():
    import merge_gate as module  # added by RZ-07
    return module


def run(rid: int, name: str, conclusion: str | None = "success", app: int = ACTIONS, status: str = "completed"):
    return {"id": rid, "name": name, "status": status, "conclusion": conclusion, "app": {"id": app}}


class FakeGitHub:
    def __init__(self):
        self.pr = {"number": 5, "state": "open", "draft": False, "head": {"sha": HEAD},
                   "base": {"sha": BASE, "ref": "main"}, "mergeable_state": "clean"}
        self.runs = [run(1, "test"), run(2, "rizzline-scope")]
        self.statuses: list[dict] = []
        self.reviews = [{"id": 10, "user": {"login": "review[bot]"}, "state": "APPROVED", "commit_id": HEAD,
                         "body": ""}]
        self.fail = False

    @staticmethod
    def page(items: list, path: str) -> list:
        page = int(path.rsplit("page=", 1)[1])
        return items[(page - 1) * 100: page * 100]

    def __call__(self, path: str):
        if self.fail:
            raise RuntimeError("HTTP 502")
        if path == f"repos/{REPO}/pulls/5":
            return self.pr
        if path.startswith(f"repos/{REPO}/pulls/5/reviews?per_page=100&page="):
            return self.page(self.reviews, path)
        if path.startswith(f"repos/{REPO}/commits/{HEAD}/check-runs?per_page=100&page="):
            return {"total_count": len(self.runs), "check_runs": self.page(self.runs, path)}
        if path.startswith(f"repos/{REPO}/commits/{HEAD}/statuses?per_page=100&page="):
            return self.page(self.statuses, path)
        raise RuntimeError(f"unexpected path {path}")


POLICY = {"required_checks": [{"name": "test", "app_id": ACTIONS}, {"name": "rizzline-scope", "app_id": ACTIONS}],
          "reviewers": ["review[bot]"]}


class GateCase(unittest.TestCase):
    def setUp(self):
        self.gh = FakeGitHub()
        self.policy = {k: list(v) if isinstance(v, list) else v for k, v in POLICY.items()}

    def verdict(self):
        return merge_gate().evaluate(REPO, 5, self.policy, self.gh)

    def assert_reason(self, prefix: str):
        verdict = self.verdict()
        self.assertFalse(verdict["eligible"], verdict)
        self.assertTrue(any(reason.startswith(prefix) for reason in verdict["reasons"]), verdict["reasons"])


class EligibleTests(GateCase):
    """AC-001."""

    def test_complete_evidence_at_the_head_is_eligible_and_pinned(self):
        verdict = self.verdict()
        self.assertTrue(verdict["eligible"], verdict)
        self.assertEqual((verdict["head"], verdict["base_sha"]), (HEAD, BASE))
        self.assertIn(f"sha={HEAD}", verdict["merge_command"])

    def test_evidence_on_later_pages_is_found(self):
        self.gh.runs = [run(i, f"noise-{i}") for i in range(3, 203)] + [run(500, "test"), run(501, "rizzline-scope")]
        self.gh.reviews = [{"id": i, "user": {"login": "someone"}, "state": "COMMENTED", "commit_id": HEAD, "body": ""}
                           for i in range(100, 250)] + self.gh.reviews[-1:]
        self.gh.reviews[-1]["id"] = 900
        self.assertTrue(self.verdict()["eligible"], self.verdict())


class CheckTests(GateCase):
    """AC-002 to AC-005."""

    def test_a_missing_required_check_is_not_eligible(self):
        self.gh.runs = [run(1, "test")]
        self.assert_reason("check.missing:rizzline-scope")

    def test_skipped_cancelled_and_pending_required_checks_are_not_eligible(self):
        for conclusion, status in (("skipped", "completed"), ("cancelled", "completed"), ("neutral", "completed"),
                                   (None, "in_progress")):
            with self.subTest(conclusion=conclusion, status=status):
                self.gh.runs = [run(1, "test"), run(2, "rizzline-scope", conclusion, status=status)]
                self.assert_reason("check.not_success:rizzline-scope")

    def test_the_latest_attempt_decides(self):
        self.gh.runs = [run(1, "test"), run(2, "rizzline-scope"), run(3, "rizzline-scope", "failure")]
        self.assert_reason("check.not_success:rizzline-scope")
        self.gh.runs = [run(1, "test"), run(2, "rizzline-scope", "failure"), run(3, "rizzline-scope")]
        self.assertTrue(self.verdict()["eligible"])

    def test_a_same_name_check_from_another_app_does_not_count(self):
        self.gh.runs = [run(1, "test"), run(2, "rizzline-scope", app=OTHER_APP)]
        self.assert_reason("check.missing:rizzline-scope")

    def test_an_unpinned_check_reported_by_two_apps_is_ambiguous(self):
        self.policy["required_checks"] = ["test", "rizzline-scope"]
        self.gh.runs = [run(1, "test"), run(2, "rizzline-scope"), run(3, "rizzline-scope", app=OTHER_APP)]
        self.assert_reason("check.ambiguous:rizzline-scope")

    def test_a_required_commit_status_must_be_success(self):
        self.policy["required_checks"] = POLICY["required_checks"] + ["legacy-ci"]
        self.gh.statuses = [{"id": 2, "context": "legacy-ci", "state": "failure"},
                            {"id": 1, "context": "legacy-ci", "state": "success"}]
        self.assert_reason("check.not_success:legacy-ci")
        self.gh.statuses = [{"id": 2, "context": "legacy-ci", "state": "success"}]
        self.assertTrue(self.verdict()["eligible"])


class ReviewTests(GateCase):
    """AC-006 to AC-008."""

    def test_an_approval_at_an_older_head_is_stale(self):
        self.gh.reviews[0]["commit_id"] = "c" * 40
        self.assert_reason("review.stale")

    def test_a_dismissed_approval_does_not_count(self):
        self.gh.reviews[0]["state"] = "DISMISSED"
        self.assert_reason("review.missing")

    def test_an_approval_from_a_login_outside_the_policy_does_not_count(self):
        self.gh.reviews[0]["user"]["login"] = "agent"
        self.assert_reason("review.missing")

    def test_a_change_request_at_the_head_blocks(self):
        self.gh.reviews.append({"id": 11, "user": {"login": "review[bot]"}, "state": "CHANGES_REQUESTED",
                                "commit_id": HEAD, "body": ""})
        self.assert_reason("review.changes_requested")

    def test_a_verdict_line_review_counts_only_when_it_names_the_head(self):
        self.policy["verdict_line"] = True
        self.gh.reviews = [{"id": 10, "user": {"login": "review[bot]"}, "state": "COMMENTED", "commit_id": HEAD,
                            "body": f"APPROVE (independent review) at {HEAD}\n\nok"}]
        self.assertTrue(self.verdict()["eligible"], self.verdict())
        self.gh.reviews[0]["body"] = f"APPROVE (independent review) at {'c' * 40}\n\nok"
        self.assert_reason("review.missing")
        self.gh.reviews[0]["body"] = f"CHANGES REQUESTED (independent review) at {HEAD}"
        self.assert_reason("review.changes_requested")


class StateTests(GateCase):
    """AC-009 and AC-010."""

    def test_closed_and_draft_prs_are_not_eligible(self):
        self.gh.pr["draft"] = True
        self.assert_reason("pr.draft")
        self.gh.pr.update(draft=False, state="closed")
        self.assert_reason("pr.not_open")

    def test_api_errors_are_unknown_and_exit_2(self):
        self.gh.fail = True
        verdict = self.verdict()
        self.assertFalse(verdict["eligible"])
        self.assertTrue(verdict["unknown"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(merge_gate().main([REPO, "5", "--policy-json", '{"required_checks": ["test"]}'],
                                               api=self.gh), 2)

    def test_cli_exit_codes_follow_the_verdict(self):
        with redirect_stdout(io.StringIO()):
            import json
            self.assertEqual(merge_gate().main([REPO, "5", "--policy-json", json.dumps(POLICY)], api=self.gh), 0)
            self.gh.runs = []
            self.assertEqual(merge_gate().main([REPO, "5", "--policy-json", json.dumps(POLICY)], api=self.gh), 1)


if __name__ == "__main__":
    unittest.main()
