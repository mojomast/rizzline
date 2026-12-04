"""Tests for doctor.py and lease_check.py. Standard library only."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "rizzline" / "scripts"))

import contract_hash  # noqa: E402
import doctor  # noqa: E402
import lease_check  # noqa: E402
from test_scripts import RepoCase  # noqa: E402

CONFIG = json.loads((Path(__file__).resolve().parents[1] / "skills" / "rizzline" / "templates"
                     / "config.example.json").read_text())


def fake_api(routes: dict):
    def api(path: str):
        if path in routes:
            value = routes[path]
            if isinstance(value, Exception):
                raise value
            return value
        raise doctor.GhError(path, 404, "Not Found")
    return api


def healthy_routes(config: dict) -> dict:
    routes = {"user": {"login": "alice-factory-reviewer"}}
    for logins in config["roles"].values():
        for login in logins:
            routes[f"users/{doctor.urllib.parse.quote(login)}"] = {"login": login}
    header = "roles: " + " ".join(l for ls in config["roles"].values() for l in ls)
    routes[f"repos/{config['control_repo']}/issues/{config['channel_issue']}"] = {
        "state": "open", "title": "Orchestrator channel", "body": header, "locked": True}
    routes[f"repos/{config['control_repo']}"] = {"private": False}
    for repo in config["repos"]:
        routes[f"repos/{repo}/labels?per_page=100"] = [{"name": n} for n in config["labels"]]
        routes[f"repos/{repo}/contents/.github/workflows?ref=main"] = [
            {"name": "owner-held.yml"}, {"name": "rizzline-scope.yml"}]
        routes[f"repos/{repo}/contents/.rizzline/scripts?ref=main"] = [
            {"name": n} for n in ("lease_check.py", "verify_head.py", "contract_hash.py")]
        routes[f"repos/{repo}/rules/branches/main"] = [
            {"type": "pull_request"}, {"type": "non_fast_forward"}, {"type": "deletion"},
            {"type": "required_status_checks", "parameters": {"required_status_checks": [
                {"context": c} for c in config["required_checks"]]}}]
    routes[f"repos/{config['control_repo']}/issues/comments/77"] = {
        "user": {"login": "alice"}, "body": "alice: delegate to the outside-reviewer role ..."}
    return routes


def statuses(config: dict, routes: dict) -> dict:
    d = doctor.Doctor(config, api=fake_api(routes), run=lambda cmd: (0, "git version 2.43.0", ""),
                      which=lambda name: "/usr/bin/" + name)
    results = d.run_all()
    return {(r.section, r.message): r.status for r in results}


class DoctorTests(unittest.TestCase):
    def config(self, **changes) -> dict:
        config = json.loads(json.dumps(CONFIG))
        config["delegation_post"] = 77
        config.update(changes)
        return config

    def test_a_healthy_setup_has_no_fail_or_warn(self):
        config = self.config()
        found = statuses(config, healthy_routes(config))
        self.assertNotIn("FAIL", found.values(), found)
        self.assertNotIn("WARN", found.values(), found)

    def test_no_config_points_to_onboarding(self):
        d = doctor.Doctor(None, api=fake_api({"user": {"login": "x"}}), run=lambda c: (0, "git version 2.43.0", ""),
                          which=lambda n: "/bin/" + n)
        results = d.run_all()
        self.assertTrue(any(r.status == "FAIL" and "onboarding" in r.fix for r in results))

    def test_review_bot_sharing_an_author_login_fails(self):
        config = self.config()
        config["roles"]["review_bot"] = ["alice-factory-reviewer"]
        found = statuses(config, healthy_routes(config))
        self.assertIn(("identities", "the review bot shares a login with an author or the owner"), found)

    def test_shared_owner_identity_warns(self):
        config = self.config()
        config["roles"]["reviewer"] = ["alice"]
        found = statuses(config, healthy_routes(config))
        self.assertEqual(found[("identities", "the outside reviewer posts as the owner (shared identity)")], "WARN")

    def test_missing_ruleset_fails_and_names_the_owner(self):
        config = self.config()
        routes = healthy_routes(config)
        del routes[f"repos/{config['repos'][0]}/rules/branches/main"]
        d = doctor.Doctor(config, api=fake_api(routes), run=lambda c: (0, "git version 2.43.0", ""),
                          which=lambda n: "/bin/" + n)
        fails = [r for r in d.run_all() if r.status == "FAIL"]
        self.assertTrue(any("ruleset" in r.message and "owner" in r.fix for r in fails), fails)

    def test_missing_required_check_fails(self):
        config = self.config(required_checks=["test", "rizzline-scope", "secret-scan", "owner-held", "lint"])
        found = statuses(config, healthy_routes(self.config()))
        self.assertIn("FAIL", [s for (sec, _), s in found.items() if sec == "gates"])

    def test_grant_from_a_non_owner_fails(self):
        config = self.config()
        routes = healthy_routes(config)
        routes[f"repos/{config['control_repo']}/issues/comments/77"]["user"]["login"] = "alice-factory-reviewer"
        found = statuses(config, routes)
        self.assertIn("FAIL", [s for (sec, _), s in found.items() if sec == "grant"])

    def test_no_grant_is_a_warning(self):
        config = self.config(delegation_post=None)
        found = statuses(config, healthy_routes(config))
        self.assertEqual([s for (sec, _), s in found.items() if sec == "grant"], ["WARN"])

    def test_unverifiable_login_warns_but_unknown_login_fails(self):
        config = self.config()
        routes = healthy_routes(config)
        routes["users/alice"] = doctor.GhError("users/alice", 403, "forbidden")
        routes.pop("users/alice-review%5Bbot%5D")
        found = statuses(config, routes)
        self.assertEqual(found[("identities", "owner: could not look up alice (HTTP 403)")], "WARN")
        self.assertEqual(found[("identities", "review_bot: alice-review[bot] not found on GitHub")], "FAIL")

    def test_bad_config_stops_early(self):
        config = self.config(mode="turbo")
        found = statuses(config, healthy_routes(self.config()))
        self.assertFalse(any(sec in ("labels", "gates") for sec, _ in found))


class LeaseCheckTests(RepoCase):
    def land_lease(self, branch: str, approved: str = "alice: approved: x") -> None:
        contract = dict(self.contract, id="x", review={"approved_by": approved})
        digest = contract_hash.contract_sha256(contract)
        self.git("checkout", "-q", "-b", "trunk", self.base)
        self.write(f".rizzline/contracts/{digest}.json", json.dumps(contract))
        self.write(".rizzline/leases/x.json", json.dumps(
            {"id": "x", "branch": branch, "contract_sha256": digest, "approved_by": approved}))
        self.trunk = self.commit("land lease")
        self.git("checkout", "-q", "-b", branch, self.red)

    def test_unleased_branch_is_not_a_slice(self):
        code, lines = lease_check.check(self.repo, self.base, self.red, "docs/typo")
        self.assertEqual(code, 0)  # advisory by default (no config): a warning, not a pass claim
        self.assertTrue(any(line.split()[:2] == ["WARN", "lease.none"] for line in lines), lines)

    def test_a_clean_slice_passes(self):
        self.land_lease("feat/x")
        self.git("merge", "-q", "--no-edit", "trunk")
        self.write("app/limits.py", "x = 2\n")
        head = self.commit("slice")
        code, lines = lease_check.check(self.repo, self.trunk, head, "feat/x")
        self.assertEqual(code, 0, lines)

    def test_a_slice_editing_its_frozen_test_fails(self):
        self.land_lease("feat/x")
        self.write("tests/test_rate_limit.py", "def test_x():\n    assert True\n")
        head = self.commit("cheat")
        code, lines = lease_check.check(self.repo, self.trunk, head, "feat/x")
        self.assertEqual(code, 1)
        self.assertTrue(any(line.split()[:2] == ["FAIL", "frozen.blobs"] for line in lines), lines)

    def test_a_pending_approval_fails(self):
        self.land_lease("feat/x", approved="PENDING: the owner's own line")
        self.write("app/limits.py", "x = 2\n")
        head = self.commit("slice")
        code, lines = lease_check.check(self.repo, self.trunk, head, "feat/x")
        self.assertEqual(code, 1)
        self.assertTrue(any(line.split()[:2] == ["FAIL", "contract.approved"] for line in lines), lines)

    def test_a_lease_added_by_the_pr_itself_is_ignored(self):
        self.git("checkout", "-q", "-b", "feat/y", self.red)
        self.write(".rizzline/leases/y.json", json.dumps({"id": "y", "branch": "feat/y", "contract_sha256": "0"}))
        self.write("app/anything.py", "z = 1\n")
        head = self.commit("self-lease")
        code, lines = lease_check.check(self.repo, self.base, head, "feat/y")
        self.assertEqual(code, 0)  # advisory: the self-written lease is ignored, so the PR is unleased
        self.assertTrue(any(line.split()[:2] == ["WARN", "lease.none"] for line in lines), lines)


if __name__ == "__main__":
    unittest.main()
