"""RED (RZ-04 strict-lease-policy): every implementation PR needs one valid lease for its own
repository, under a profile that only gets stricter.

Protects INV-05, INV-06, INV-07 and INV-09 (docs/invariants.md). Audit findings A-3.2a to A-3.2e.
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
LATER = "2026-12-31T00:00:00Z"
EARLIER = "2026-12-01T00:00:00Z"


class LeaseCase(RepoCase):
    """A trunk that carries config, contracts and leases; slices branch from the RED."""

    def contract_for(self, assigned: list[str]) -> dict:
        return {
            "id": "c", "scope": {"assigned_files": assigned, "test_files": ["tests/test_rate_limit.py"],
                                 "prohibited": [], "read_only": []},
            "targets": [{"repo": REPO, "base": self.base, "red": self.red}], "source_rev": self.red,
            "review": {"approved_by": "record only"},
        }

    def land(self, leases: dict[str, dict], profile: str | None = "strict", contracts: dict | None = None) -> None:
        self.git("checkout", "-q", "-B", "trunk", self.base)
        self.write("docs/trunk.md", f"trunk with {sorted(leases)}\n")
        if profile is not None:
            self.write(".rizzline/config.json", json.dumps({"schema": "rizzline.config/1", "profile": profile,
                                                            "roles": {"owner": ["alice"]}}))
        for name, lease in leases.items():
            contract = (contracts or {}).get(name) or self.contract_for(["app/limits.py"])
            digest = contract_hash.contract_sha256(contract)
            self.write(f".rizzline/contracts/{digest}.json", json.dumps(contract))
            body = {"id": name, "repo": REPO, "branch": f"feat/{name}", "contract_sha256": digest,
                    "expires_at": LATER}
            body.update(lease)
            self.write(f".rizzline/leases/{name}.json", json.dumps({k: v for k, v in body.items() if v is not None}))
        self.trunk = self.commit("trunk")

    def slice_on(self, branch: str, files: dict[str, str], start: str | None = None) -> str:
        self.git("checkout", "-q", "-B", branch, start or self.red)
        if start is None:
            self.git("merge", "-q", "--no-edit", "trunk")
        for path, text in files.items():
            self.write(path, text)
        return self.commit("slice")

    def evaluate(self, branch: str, head: str, **kwargs):
        kwargs.setdefault("base_repo", REPO)
        kwargs.setdefault("head_repo", REPO)
        kwargs.setdefault("now", NOW)
        kwargs.setdefault("verify_authorization", False)
        return lease_check.evaluate(self.repo, self.trunk, head, branch, **kwargs)

    def assert_status(self, lines: list[str], name: str, status: str) -> None:
        found = [line.split()[0] for line in lines if len(line.split()) > 1 and line.split()[1] == name]
        self.assertIn(status, found, "\n".join(lines))


class UnleasedTests(LeaseCase):
    """AC-001 to AC-003."""

    def test_strict_and_governed_fail_an_unleased_implementation_pr(self):
        for profile in ("strict", "governed"):
            with self.subTest(profile=profile):
                self.land({}, profile=profile)
                head = self.slice_on("feat/none", {"app/limits.py": "x = 2\n"})
                code, lines = self.evaluate("feat/none", head)
                self.assertEqual(code, 1)
                self.assert_status(lines, "lease.none", "FAIL")

    def test_advisory_warns_on_an_unleased_implementation_pr(self):
        self.land({}, profile="advisory")
        head = self.slice_on("feat/none", {"app/limits.py": "x = 2\n"})
        code, lines = self.evaluate("feat/none", head)
        self.assertEqual(code, 0)
        self.assert_status(lines, "lease.none", "WARN")

    def test_the_profile_defaults_to_the_base_config_then_advisory(self):
        self.land({}, profile="strict")
        head = self.slice_on("feat/none", {"app/limits.py": "x = 2\n"})
        self.assertEqual(lease_check.evaluate(self.repo, self.trunk, head, "feat/none", now=NOW,
                                              verify_authorization=False)[0], 1)
        self.land({}, profile=None)
        head = self.slice_on("feat/none2", {"app/limits.py": "x = 2\n"})
        self.assertEqual(lease_check.check(self.repo, self.trunk, head, "feat/none2")[0], 0)

    def test_a_governance_only_pr_takes_the_code_owner_path(self):
        self.land({}, profile="strict")
        head = self.slice_on("gov/x", {".github/workflows/x.yml": "name: x\n", ".rizzline/config.json": "{}\n"},
                             start="trunk")
        code, lines = self.evaluate("gov/x", head)
        self.assertEqual(code, 0)
        self.assert_status(lines, "governance.path", "NOTE")
        self.assertIn("code-owner", "\n".join(lines))

    def test_mixing_governance_and_implementation_without_a_lease_fails(self):
        self.land({}, profile="strict")
        head = self.slice_on("gov/x", {".github/workflows/x.yml": "name: x\n", "app/limits.py": "x = 2\n"},
                             start="trunk")
        code, lines = self.evaluate("gov/x", head)
        self.assertEqual(code, 1)
        self.assert_status(lines, "lease.none", "FAIL")


class LeaseValidityTests(LeaseCase):
    """AC-004 to AC-008."""

    def test_a_valid_strict_lease_passes(self):
        self.land({"a": {}})
        head = self.slice_on("feat/a", {"app/limits.py": "x = 2\n"})
        code, lines = self.evaluate("feat/a", head)
        self.assertEqual(code, 0, "\n".join(lines))

    def test_a_fork_pr_cannot_use_a_lease(self):
        self.land({"a": {}})
        head = self.slice_on("feat/a", {"app/limits.py": "x = 2\n"})
        code, lines = self.evaluate("feat/a", head, head_repo="mallory/app")
        self.assertEqual(code, 1)
        self.assert_status(lines, "lease.fork", "FAIL")

    def test_a_lease_for_another_repository_fails(self):
        self.land({"a": {"repo": "OWNER/other"}})
        head = self.slice_on("feat/a", {"app/limits.py": "x = 2\n"})
        code, lines = self.evaluate("feat/a", head)
        self.assertEqual(code, 1)
        self.assert_status(lines, "lease.repo", "FAIL")

    def test_expired_revoked_and_undated_leases_fail(self):
        cases = {"lease.expired": {"expires_at": EARLIER}, "lease.revoked": {"revoked": True},
                 "lease.expiry": {"expires_at": None}}
        for name, change in cases.items():
            with self.subTest(check=name):
                self.land({"a": change})
                head = self.slice_on("feat/a", {"app/limits.py": "x = 2\n"})
                code, lines = self.evaluate("feat/a", head)
                self.assertEqual(code, 1)
                self.assert_status(lines, name, "FAIL")

    def test_a_malformed_expiry_fails(self):
        self.land({"a": {"expires_at": "next tuesday"}})
        head = self.slice_on("feat/a", {"app/limits.py": "x = 2\n"})
        code, lines = self.evaluate("feat/a", head)
        self.assertEqual(code, 1)
        self.assert_status(lines, "lease.expiry", "FAIL")

    def test_two_leases_for_one_branch_fail(self):
        self.land({"a": {}, "b": {"branch": "feat/a"}},
                  contracts={"b": self.contract_for(["app/config.py"])})
        head = self.slice_on("feat/a", {"app/limits.py": "x = 2\n"})
        code, lines = self.evaluate("feat/a", head)
        self.assertEqual(code, 1)
        self.assert_status(lines, "lease.ambiguous", "FAIL")

    def test_overlapping_active_leases_fail(self):
        overlap = self.contract_for(["app/limits.py", "app/other.py"])
        self.land({"a": {}, "b": {}}, contracts={"b": overlap})
        head = self.slice_on("feat/a", {"app/limits.py": "x = 2\n"})
        code, lines = self.evaluate("feat/a", head)
        self.assertEqual(code, 1)
        self.assert_status(lines, "lease.conflict", "FAIL")
        self.assertIn("app/limits.py", "\n".join(lines))

    def test_a_revoked_or_expired_lease_does_not_conflict(self):
        overlap = self.contract_for(["app/limits.py"])
        self.land({"a": {}, "b": {"revoked": True}}, contracts={"b": overlap})
        head = self.slice_on("feat/a", {"app/limits.py": "x = 2\n"})
        self.assertEqual(self.evaluate("feat/a", head)[0], 0)

    def test_a_lease_scope_that_diverges_from_its_contract_fails(self):
        self.land({"a": {"scope": {"assigned_files": ["app/limits.py", "app/config.py"],
                                   "test_files": ["tests/test_rate_limit.py"], "prohibited": [], "read_only": []}}})
        head = self.slice_on("feat/a", {"app/limits.py": "x = 2\n"})
        code, lines = self.evaluate("feat/a", head)
        self.assertEqual(code, 1)
        self.assert_status(lines, "lease.scope", "FAIL")


class ScopeTests(LeaseCase):
    """AC-009 and AC-010."""

    def test_renaming_an_assigned_file_out_of_scope_fails(self):
        self.land({"a": {}})
        self.git("checkout", "-q", "-B", "feat/a", self.red)
        self.git("merge", "-q", "--no-edit", "trunk")
        self.git("mv", "app/limits.py", "app/escaped.py")
        head = self.commit("rename")
        code, lines = self.evaluate("feat/a", head)
        self.assertEqual(code, 1)
        self.assert_status(lines, "scope.assigned", "FAIL")

    def test_every_failure_carries_a_fix_hint(self):
        self.land({"a": {"expires_at": EARLIER}})
        head = self.slice_on("feat/a", {"app/limits.py": "x = 2\n"})
        _, lines = self.evaluate("feat/a", head)
        for index, line in enumerate(lines):
            if line.startswith("FAIL"):
                self.assertTrue(index + 1 < len(lines) and lines[index + 1].lstrip().startswith("→"),
                                f"no fix hint after: {line}")

    def test_requesting_authorization_without_a_verifier_fails_closed(self):
        self.land({"a": {}})
        head = self.slice_on("feat/a", {"app/limits.py": "x = 2\n"})
        code, lines = lease_check.evaluate(self.repo, self.trunk, head, "feat/a", base_repo=REPO, head_repo=REPO,
                                           now=NOW, verify_authorization=True, api=None)
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("FAIL") and line.split()[1].startswith("auth.") for line in lines),
                        "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
