"""Offline negative tests of the Entra CI allowlist."""
import importlib.util
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / "scripts/entra/check-plan.py"
SPEC = importlib.util.spec_from_file_location("entra_plan_policy", PATH)
assert SPEC and SPEC.loader
POLICY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(POLICY)


def change(address, actions, after=None):
    return {"address": address, "type": address.split(".")[0],
            "change": {"actions": actions, "after": after or {}}}


class PlanPolicyTests(unittest.TestCase):
    def test_allows_disposable_app_create(self):
        a = 'azuread_application_registration.workload["reader"]'
        self.assertEqual(POLICY.evaluate({"resource_changes": [
            change(a, ["create"], {"display_name": "nabla-iam-workload-reader"})
        ]}), (1, []))

    def test_blocks_modify_replace_delete(self):
        a = 'azuread_service_principal.workload["reader"]'
        for actions in (["update"], ["delete"], ["delete", "create"]):
            with self.subTest(actions=actions):
                self.assertTrue(POLICY.evaluate({"resource_changes": [
                    change(a, actions)
                ]})[1])

    def test_blocks_groups_and_implicit_graph_grants(self):
        app = 'azuread_application_registration.workload["reader"]'
        self.assertTrue(POLICY.evaluate({"resource_changes": [
            change('azuread_group.nabla["readers"]', ["create"])
        ]})[1])
        self.assertTrue(POLICY.evaluate({"resource_changes": [
            change(app, ["create"], {
                "display_name": "nabla-iam-workload-reader",
                "required_resource_access": [{"resource_app_id": "x"}]
            })
        ]})[1])

    def test_blocks_workstation_test_user_in_ci(self):
        self.assertTrue(POLICY.evaluate({"resource_changes": [
            change("azuread_user.test[0]", ["create"])
        ]})[1])

    def test_bootstrap_identity_resources_denied_in_ci(self):
        for address in (
            'azuread_application.ci_identity["plan"]',
            'azuread_application.ci_identity["apply"]',
            'azuread_service_principal.ci_identity["plan"]',
            'azuread_service_principal.ci_identity["apply"]',
            'azuread_application_federated_identity_credential.ci_github["plan"]',
            'azuread_application_federated_identity_credential.ci_github["apply"]',
        ):
            with self.subTest(address=address):
                _, errors = POLICY.evaluate({"resource_changes": [
                    change(address, ["create"], {"display_name": "entra-nabla-plan"})
                ]})
                self.assertTrue(errors, "CI must never bootstrap or change OIDC identities")

    def test_blocks_enabled_negative_principal(self):
        self.assertTrue(POLICY.evaluate({"resource_changes": [
            change('azuread_service_principal.workload["denied"]', ["create"],
                   {"account_enabled": True})
        ]})[1])


class KeycloakBrokerPolicyTests(unittest.TestCase):
    APP = 'azuread_application_registration.keycloak_broker["0"]'
    URIS = 'azuread_application_redirect_uris.keycloak_broker["0"]'
    SP = 'azuread_service_principal.keycloak_broker["0"]'
    ENDPOINT = "https://keycloak.albandrieu.com/realms/nabla/broker/entra/endpoint"

    def test_allows_the_single_tenant_broker(self):
        self.assertEqual(POLICY.evaluate({"resource_changes": [
            change(self.APP, ["create"], {"display_name": "nabla-iam-keycloak-broker",
                                          "sign_in_audience": "AzureADMyOrg"}),
            change(self.URIS, ["create"], {"type": "Web", "redirect_uris": [self.ENDPOINT]}),
            change(self.SP, ["create"]),
        ]}), (3, []))

    def test_blocks_multi_tenant_or_renamed_broker(self):
        for after in ({"display_name": "nabla-iam-keycloak-broker", "sign_in_audience": "AzureADMultipleOrgs"},
                      {"display_name": "other", "sign_in_audience": "AzureADMyOrg"}):
            with self.subTest(after=after):
                self.assertTrue(POLICY.evaluate({"resource_changes": [
                    change(self.APP, ["create"], after)]})[1])

    def test_blocks_any_extra_or_foreign_redirect_uri(self):
        for uris in ([self.ENDPOINT, "https://evil.example/cb"], ["http://keycloak.albandrieu.com/x"]):
            with self.subTest(uris=uris):
                self.assertTrue(POLICY.evaluate({"resource_changes": [
                    change(self.URIS, ["create"], {"type": "Web", "redirect_uris": uris})]})[1])


if __name__ == "__main__":
    unittest.main()
