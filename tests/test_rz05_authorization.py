"""RED (RZ-05 authenticated-authorization): a lease is authorized only if it reached the base
through a merged PR that an owner login approved at that PR's final head.

Protects INV-08, INV-09 and INV-10 (docs/invariants.md); decision in
docs/adr/0002-authority-is-an-authenticated-github-object.md. Audit findings A-3.5, B-01, B-07.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "rizzline" / "scripts"))

import contract_hash  # noqa: E402
import lease_check  # noqa: E402
from test_scripts import RepoCase  # noqa: E402

REPO = "OWNER/app"
NOW = "2026-12-04T12:00:00Z"
FINAL_HEAD = "f" * 40


class ApiError(Exception):
    pass


class AuthCase(RepoCase):
    def setUp(self):
        super().setUp()
        contract = {
            "id": "c", "scope": {"assigned_files": ["app/limits.py"], "test_files": ["tests/test_rate_limit.py"],
                                 "prohibited": [], "read_only": []},
            "targets": [{"repo": REPO, "base": self.base, "red": self.red}], "source_rev": self.red,
            "review": {"approved_by": "alice: approved: c (forged text is not authority)"},
        }
        digest = contract_hash.contract_sha256(contract)
        self.paths = [f".rizzline/contracts/{digest}.json", ".rizzline/leases/a.json"]
        self.git("checkout", "-q", "-B", "trunk", self.base)
        self.write(".rizzline/config.json", json.dumps({"schema": "rizzline.config/1", "profile": "strict",
                                                        "roles": {"owner": ["alice"], "reviewer": ["agent"]}}))
        self.write(self.paths[0], json.dumps(contract))
        self.write(self.paths[1], json.dumps({"id": "a", "repo": REPO, "branch": "feat/a", "contract_sha256": digest,
                                              "expires_at": "2026-12-31T00:00:00Z",
                                              "approved_by": "alice: approved: c (forged text is not authority)"}))
        self.trunk = self.commit("land lease (PR #7)")
        self.git("checkout", "-q", "-B", "feat/a", self.red)
        self.git("merge", "-q", "--no-edit", "trunk")
        self.write("app/limits.py", "x = 2\n")
        self.head = self.commit("slice")
        self.blobs = {path: self.git("rev-parse", f"{self.trunk}:{path}") for path in self.paths}
        self.reviews = [[{"id": 1, "user": {"login": "alice"}, "state": "APPROVED", "commit_id": FINAL_HEAD}]]
        self.pr = {"number": 7, "merged": True, "merged_at": "2026-12-03T00:00:00Z", "merge_commit_sha": self.trunk,
                   "head": {"sha": FINAL_HEAD}, "user": {"login": "agent"}}
        self.associated = [{"number": 7, "merged_at": "2026-12-03T00:00:00Z"}]
        self.calls: list[str] = []

    def api(self, path: str):
        self.calls.append(path)
        if path == f"repos/{REPO}/commits/{self.trunk}/pulls":
            return self.associated
        if path == f"repos/{REPO}/pulls/7":
            return self.pr
        for page, reviews in enumerate(self.reviews, start=1):
            if path == f"repos/{REPO}/pulls/7/reviews?per_page=100&page={page}":
                return reviews
        if path.startswith(f"repos/{REPO}/pulls/7/reviews?per_page=100&page="):
            return []
        for file_path, blob in self.blobs.items():
            if path == f"repos/{REPO}/contents/{file_path}?ref={FINAL_HEAD}":
                return {"sha": blob}
        raise ApiError(f"unexpected API path {path}")

    def evaluate(self, **kwargs):
        kwargs.setdefault("api", self.api)
        return lease_check.evaluate(self.repo, self.trunk, self.head, "feat/a", base_repo=REPO, head_repo=REPO,
                                    now=NOW, verify_authorization=True, **kwargs)

    def assert_auth(self, name: str, status: str, code: int) -> None:
        got, lines = self.evaluate()
        self.assertEqual(got, code, "\n".join(lines))
        statuses = [line.split()[0] for line in lines if len(line.split()) > 1 and line.split()[1] == name]
        self.assertIn(status, statuses, "\n".join(lines))


class AuthorizedTests(AuthCase):
    """AC-001: an owner APPROVED review at the lease PR's final head authorizes the lease."""

    def test_owner_approval_at_the_final_head_passes(self):
        self.assert_auth("auth.owner_review", "PASS", 0)

    def test_an_approval_on_a_later_page_is_found(self):
        self.reviews = [[{"id": i, "user": {"login": "bot"}, "state": "COMMENTED", "commit_id": FINAL_HEAD}
                         for i in range(100)],
                        [{"id": 200, "user": {"login": "alice"}, "state": "APPROVED", "commit_id": FINAL_HEAD}]]
        self.assert_auth("auth.owner_review", "PASS", 0)


class RefusedTests(AuthCase):
    """AC-002 to AC-007: everything else is refused."""

    def test_a_lease_pushed_without_a_pr_fails(self):
        self.associated = []
        self.assert_auth("auth.pr", "FAIL", 1)

    def test_an_unmerged_associated_pr_does_not_count(self):
        self.associated = [{"number": 7, "merged_at": None}]
        self.pr = dict(self.pr, merged=False, merged_at=None)
        self.assert_auth("auth.pr", "FAIL", 1)

    def test_an_approval_at_an_earlier_head_fails(self):
        self.reviews = [[{"id": 1, "user": {"login": "alice"}, "state": "APPROVED", "commit_id": "e" * 40}]]
        self.assert_auth("auth.owner_review", "FAIL", 1)

    def test_an_approval_by_a_non_owner_fails(self):
        self.reviews = [[{"id": 1, "user": {"login": "agent"}, "state": "APPROVED", "commit_id": FINAL_HEAD}]]
        self.assert_auth("auth.owner_review", "FAIL", 1)

    def test_self_approval_by_the_pr_author_fails(self):
        self.pr = dict(self.pr, user={"login": "alice"})
        self.assert_auth("auth.owner_review", "FAIL", 1)

    def test_a_dismissed_approval_fails(self):
        self.reviews = [[{"id": 1, "user": {"login": "alice"}, "state": "DISMISSED", "commit_id": FINAL_HEAD}]]
        self.assert_auth("auth.owner_review", "FAIL", 1)

    def test_a_later_change_request_by_the_owner_withdraws_approval(self):
        self.reviews = [[{"id": 1, "user": {"login": "alice"}, "state": "APPROVED", "commit_id": FINAL_HEAD},
                         {"id": 2, "user": {"login": "alice"}, "state": "CHANGES_REQUESTED", "commit_id": FINAL_HEAD}]]
        self.assert_auth("auth.owner_review", "FAIL", 1)

    def test_files_changed_after_the_approved_head_fail(self):
        self.blobs[self.paths[1]] = "0" * 40
        self.assert_auth("auth.unchanged", "FAIL", 1)

    def test_forged_approval_text_without_a_review_fails(self):
        self.reviews = [[]]
        self.assert_auth("auth.owner_review", "FAIL", 1)

    def test_an_api_error_fails_closed(self):
        def broken(path):
            raise ApiError("HTTP 502")
        code, lines = self.evaluate(api=broken)
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("FAIL") and line.split()[1] == "auth.api" for line in lines),
                        "\n".join(lines))

    def test_without_owner_logins_at_the_base_nothing_is_authorized(self):
        self.git("checkout", "-q", "trunk")
        self.write(".rizzline/config.json", json.dumps({"schema": "rizzline.config/1", "profile": "strict",
                                                        "roles": {"owner": []}}))
        self.trunk = self.commit("no owners")
        self.associated = []
        code, lines = self.evaluate()
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("FAIL") and line.split()[1] == "auth.owners" for line in lines),
                        "\n".join(lines))


class AdvisoryTests(AuthCase):
    """AC-008: the advisory profile says authorization is unverified and calls no API."""

    def test_advisory_reports_unverified_authorization(self):
        def forbidden(path):
            raise AssertionError("advisory must not call the API")
        code, lines = lease_check.evaluate(self.repo, self.trunk, self.head, "feat/a", base_repo=REPO,
                                           head_repo=REPO, now=NOW, profile="advisory", api=forbidden)
        self.assertEqual(code, 0, "\n".join(lines))
        self.assertTrue(any(line.startswith("WARN") and line.split()[1] == "auth.unverified" for line in lines),
                        "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
