"""Outside guests: registry rules, Access policy wiring and offline reconcilers."""
import contextlib
import copy
from datetime import date
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
TF = ROOT / "terraform/cloudflare"


def _load(name: str):
    path = ROOT / f"scripts/access/{name}.py"
    spec = importlib.util.spec_from_file_location(name.replace("-", "_") + "_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


registry_tool = _load("guest_access")
litellm = _load("reconcile-guest-litellm")
openwebui = _load("reconcile-guest-openwebui")
ADDRESS = "someone@example.org"
GUEST = {"id": "guest-lawyer-01", "role": "lawyer", "startsOn": "2027-01-01", "expiresOn": "2027-03-01",
         "apps": ["openwebui"], "documents": []}


def registry(ready=("openwebui",), **changes) -> dict:
    value = copy.deepcopy(json.loads(registry_tool.REGISTRY.read_text(encoding="utf-8")))
    for app in ready:
        value["apps"][app]["ready"] = True
    value["guests"] = [{**GUEST, **changes}]
    return value


class RegistryTests(unittest.TestCase):
    def test_committed_registry_is_valid_and_opens_nothing(self):
        value = registry_tool.load()
        self.assertEqual(value["guests"], [])
        self.assertFalse(any(app["ready"] for app in value["apps"].values()))
        self.assertEqual(value["litellm"]["models"], ["gpt-4.1"])

    def test_a_valid_guest_is_accepted(self):
        self.assertEqual(registry_tool.errors(registry()), [])

    def test_refusals(self):
        cases = {
            "end": {"expiresOn": None},
            "too long": {"expiresOn": "2027-12-31"},
            "before start": {"expiresOn": "2026-12-31"},
            "named id": {"id": "guest-jane-doe"},
            "address": {"id": ADDRESS},
            "closed app": {"apps": ["openhands"]},
            "unknown app": {"apps": ["truenas"]},
            "no app": {"apps": []},
            "document path": {"documents": ["/mnt/private.pdf"]},
        }
        for name, change in cases.items():
            with self.subTest(name):
                found = registry_tool.errors(registry(**change))
                self.assertTrue(found)
                self.assertNotIn(ADDRESS, " ".join(found))
        without_end = registry()
        del without_end["guests"][0]["expiresOn"]
        self.assertTrue(registry_tool.errors(without_end))
        other_model = registry()
        other_model["litellm"]["models"].append("gpt-6-astra")
        self.assertTrue(registry_tool.errors(other_model))

    def test_documents_app_needs_a_named_list(self):
        change = {"apps": ["bababou-documents"], "documents": []}
        self.assertTrue(registry_tool.errors(registry(ready=("bababou-documents",), **change)))
        change["documents"] = ["NRE-PROOF-0001"]
        self.assertEqual(registry_tool.errors(registry(ready=("bababou-documents",), **change)), [])

    def test_the_last_day_is_included(self):
        states = [registry_tool.state(GUEST, date.fromisoformat(day))
                  for day in ("2026-12-31", "2027-01-01", "2027-03-01", "2027-03-02")]
        self.assertEqual(states, ["PLANNED", "ACTIVE", "ACTIVE", "EXPIRED"])

    def test_identity_file_must_be_private(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "identities.json"
            path.write_text(json.dumps({"guest-lawyer-01": ADDRESS.upper()}), encoding="utf-8")
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                registry_tool.identities(path)
            path.chmod(0o600)
            self.assertEqual(registry_tool.identities(path), {"guest-lawyer-01": ADDRESS})


class AccessPolicyTests(unittest.TestCase):
    source = (TF / "guest-access.tofu").read_text(encoding="utf-8")

    def test_every_session_is_approved_with_mfa_and_ends(self):
        for required in ("approval_required = true", "timecmp(plantimestamp()", "guest.expiresOn", "guest.startsOn",
                         'allowed_authenticators = ["security_key", "totp"]', "length(var.guest_access_approvers) > 0"):
            self.assertIn(required, self.source)
        self.assertNotRegex(self.source, r"everyone|bypass|email_domain")
        self.assertEqual(self.source.count("sensitive   = true"), 2)

    def test_only_openwebui_and_openrag_can_receive_the_policy(self):
        routes = (TF / "access-routes.tofu").read_text(encoding="utf-8")
        self.assertEqual(routes.count("cloudflare_zero_trust_access_policy.guest"), 2)
        for app in ("openwebui", "openrag"):
            block = routes.split(f'    "{app}" = {{', 1)[1].split("\n    }\n", 1)[0]
            self.assertIn(f'if app == "{app}"', block)


class LitellmTests(unittest.TestCase):
    policy = json.loads(registry_tool.REGISTRY.read_text(encoding="utf-8"))["litellm"]

    def run_main(self, responses, *argv):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "identities.json"
            path.write_text(json.dumps({GUEST["id"]: ADDRESS}), encoding="utf-8")
            path.chmod(0o600)
            with patch.object(litellm.guests, "load", return_value=registry()), \
                 patch.object(litellm.guests, "today", return_value=date(2027, 1, 15)), \
                 patch.object(litellm.lib, "container_environment", return_value={"LITELLM_MASTER_KEY": "sk-master"}), \
                 patch.object(litellm.lib, "request", side_effect=responses) as request, \
                 contextlib.redirect_stdout(io.StringIO()) as output:
                code = litellm.main(["--identities", str(path), *argv])
        self.assertNotIn(ADDRESS, output.getvalue())
        self.assertNotIn("sk-master", output.getvalue())
        return code, output.getvalue(), request

    def live(self):
        team = {"team_alias": "external-guests", "models": ["gpt-4.1"], "max_budget": 20, "budget_duration": "30d"}
        customer = {"litellm_budget_table": {"max_budget": 5, "budget_duration": "30d"}}
        return (200, [team]), (200, customer)

    def test_plan_changes_nothing(self):
        code, output, request = self.run_main([(200, []), (404, None)])
        self.assertEqual(code, 2)
        self.assertIn("team=MISSING", output)
        self.assertTrue(all(len(call.args) == 2 for call in request.call_args_list))

    def test_apply_creates_a_capped_team_and_customer(self):
        team, customer = self.live()
        code, _, request = self.run_main(
            [(200, []), (200, {}), team, (404, None), (200, {}), (200, {}), customer], "--apply")
        self.assertEqual(code, 0)
        bodies = {call.args[0]: call.args[2] for call in request.call_args_list if len(call.args) > 2}
        self.assertEqual((bodies["/team/new"]["max_budget"], bodies["/team/new"]["models"]), (20, ["gpt-4.1"]))
        self.assertEqual(bodies["/budget/new"]["max_budget"], 5)
        self.assertEqual(bodies["/customer/new"]["budget_id"], "external-guests-5usd-30d")

    def test_a_different_live_budget_is_reported_not_replaced(self):
        team, _ = self.live()
        code, output, request = self.run_main([team, (200, {"max_budget": 50, "budget_duration": "30d"})], "--apply")
        self.assertEqual((code, request.call_count), (2, 2))
        self.assertIn("guest-lawyer-01=MISMATCH", output)


class FakeWebui:
    """In-memory Open WebUI limited to the endpoints the reconciler uses."""

    def __init__(self, users=(), members=(), group=True):
        self.users = {u["id"]: dict(u) for u in users}
        self.members, self.group, self.grants, self.writes = set(members), group, [], []

    def call(self, method, path, body=None, **_):
        base, _, query = path.partition("?")
        params = dict(urllib.parse.parse_qsl(query))
        if method == "GET" and base == "/api/v1/groups/":
            return [{"id": "g", "name": "external-guests"}] if self.group else []
        if method == "GET" and base == "/api/v1/users/":
            return {"users": [u for u in self.users.values() if params["query"] in u["email"] + u["name"]]}
        if method == "GET":
            return {"name": "gpt-4.1", "access_grants": self.grants}
        if base == "/api/v1/groups/id/g/users":
            return [{"id": i} for i in sorted(self.members)]
        self.writes.append(base)
        if base == "/api/v1/groups/create":
            self.group = True
            return {"id": "g"}
        if base == "/api/v1/auths/add":
            self.users["new"] = {"id": "new", "name": body["name"], "email": body["email"], "role": body["role"]}
            return self.users["new"]
        if base.endswith("/users/add"):
            self.members |= set(body["user_ids"])
        elif base.endswith("/users/remove"):
            self.members -= set(body["user_ids"])
        elif base.startswith("/api/v1/users/"):
            self.users[base.split("/")[4]]["role"] = body["role"]
        elif base.endswith("/access/update"):
            self.grants = body["access_grants"]
        return None


class OpenWebuiTests(unittest.TestCase):
    member = {"id": "u1", "name": "guest-lawyer-01", "email": ADDRESS, "role": "user"}

    def test_check_never_writes(self):
        api = FakeWebui(group=False)
        self.assertTrue(openwebui.reconcile(api, {GUEST["id"]: ADDRESS}, "gpt-4.1", False))
        self.assertEqual(api.writes, [])

    def test_apply_opens_then_converges(self):
        api = FakeWebui(group=False)
        openwebui.reconcile(api, {GUEST["id"]: ADDRESS}, "gpt-4.1", True)
        self.assertEqual(api.members, {"new"})
        self.assertEqual(openwebui.reconcile(api, {GUEST["id"]: ADDRESS}, "gpt-4.1", False), [])

    def test_an_expired_or_unlisted_guest_is_closed_but_kept(self):
        api = FakeWebui([self.member], ["u1"])
        openwebui.reconcile(api, {}, "gpt-4.1", True)
        self.assertEqual((api.users["u1"]["role"], api.members), ("pending", set()))
        self.assertLess(api.writes.index("/api/v1/users/u1/update"), api.writes.index("/api/v1/groups/id/g/users/remove"))
        self.assertEqual(openwebui.reconcile(api, {}, "gpt-4.1", False), [])

    def test_an_existing_account_is_never_taken_over(self):
        api = FakeWebui([{**self.member, "name": "Owner", "role": "admin"}])
        with self.assertRaises(RuntimeError) as raised:
            openwebui.reconcile(api, {GUEST["id"]: ADDRESS}, "gpt-4.1", True)
        self.assertNotIn(ADDRESS, str(raised.exception))
        self.assertEqual(api.writes, [])


class DailyCronTests(unittest.TestCase):
    """The check rides the hourly TrueNAS cron: run its real function against stubs."""

    source = (ROOT / "scripts/cron.sh").read_text(encoding="utf-8")

    def cron(self, code: int, output: str, hour: str = "08", enabled: str = "true") -> tuple[int, str, str]:
        name = "run_daily_guest_access_check() {"
        function = name + self.source.split(name, 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        stubs = """set -euo pipefail
log_info() { echo "INFO $*"; }
log_error() { echo "ERROR $*" >&2; }
date() { echo "${HOUR}"; }
timeout() { shift; "$@"; }
python3() { echo "ARGS ${*:2}" >&3; printf '%s\\n' "${OUTPUT}"; return "${CODE}"; }
SCRIPT_DIR=/nowhere
"""
        with TemporaryDirectory() as directory:
            calls = Path(directory) / "calls"
            result = subprocess.run(
                ["bash", "-c", stubs + function + 'run_daily_guest_access_check 3>"$1"', "cron", str(calls)],
                env={"PATH": os.environ["PATH"], "HOUR": hour, "CODE": str(code), "OUTPUT": output,
                     "GUEST_ACCESS_CHECK_ENABLED": enabled},
                capture_output=True, text=True, check=False, timeout=30)
            return result.returncode, result.stdout + result.stderr, calls.read_text(encoding="utf-8")

    def test_an_expired_guest_reaches_the_cron_mail(self):
        listing = "guest-lawyer-01=EXPIRED; expires=2027-03-01\nguest-expert-02=ACTIVE; expires=2027-04-01\n" \
                  "guest-other-03=EXPIRED; expires=2027-03-02\nguest_access=CODED; guests=3"
        code, logged, calls = self.cron(3, listing)
        self.assertEqual((code, calls), (3, "ARGS --check --fail-expired\n"))
        self.assertIn("ERROR ⚠️ Accès invités échus à retirer : guest-lawyer-01 guest-other-03 ;", logged)
        self.assertNotIn("guest-expert-02", logged)

    def test_a_valid_registry_is_no_error_and_a_broken_one_is(self):
        self.assertEqual(self.cron(0, "guest_access=CODED; guests=0")[:2],
                         (0, "INFO ✅ Accès invités : guest_access=CODED; guests=0\n"))
        code, logged, _ = self.cron(2, "guest_access=INVALID; ValueError")
        self.assertEqual(code, 2)
        self.assertIn("ERROR ❌ Accès invités : contrôle impossible (exit 2)", logged)

    def test_it_runs_once_a_day_after_the_sync_and_can_be_disabled(self):
        self.assertEqual(self.cron(3, "", hour="09"), (0, "", ""))
        self.assertEqual(self.cron(3, "", enabled="false"), (0, "", ""))
        synced = self.source.index('if [[ "${synced}" == true ]]; then')
        self.assertGreater(self.source.index("run_daily_guest_access_check || status=1"), synced)


class AdminLoginTests(unittest.TestCase):
    def test_admin_api_signs_in_or_refuses_without_credentials(self):
        site = openwebui.site
        with patch.dict("os.environ", {}, clear=True), self.assertRaisesRegex(RuntimeError, "OPEN_WEBUI_EMAIL"):
            site.admin_api()
        login = dict.fromkeys(("OPEN_WEBUI_EMAIL", "OPEN_WEBUI_PASSWORD"), "synthetic")
        with patch.dict("os.environ", login, clear=True), \
             patch.object(site.Api, "call", return_value={"token": "session"}) as call:
            self.assertEqual(site.admin_api().token, "session")
        self.assertEqual(call.call_args.args[:2], ("POST", "/api/v1/auths/signin"))


if __name__ == "__main__":
    unittest.main()
