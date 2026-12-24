"""Offline safety contracts for Home Assistant/OpenWebUI ID and tunnel cutover."""

from pathlib import Path
import json
import unittest

import yaml
from tests._catalog_state import entity, route

ROOT = Path(__file__).resolve().parents[1]


class CanonicalAppMigrationTests(unittest.TestCase):
    def test_compose_identity_without_changing_vendor_image_or_data_mount(self) -> None:
        compose = yaml.safe_load((ROOT / "apps/openwebui/compose.yml").read_text())
        self.assertEqual(list(compose["services"]), ["openwebui"])
        service = compose["services"]["openwebui"]
        self.assertEqual(service["container_name"], "openwebui")
        self.assertEqual(service["x-nabla"]["id"], "openwebui")
        self.assertEqual(service["x-nabla"]["runtime"]["containerService"], "openwebui")
        self.assertEqual(service["x-nabla"]["runtime"]["appId"], "openwebui")
        self.assertEqual(
            service["labels"]["com.albandrieu.nabla.entity-ref"],
            "component:default/openwebui",
        )
        self.assertIn("ghcr.io/open-webui/open-webui:", service["image"])
        self.assertIn("/mnt/cpool/openwebui/data:/app/backend/data", service["volumes"])
        self.assertEqual(service["ports"][0]["published"], "${OPEN_WEBUI_PORT-31028}")
        exposure = service["x-nabla"]["exposure"][0]
        self.assertEqual(exposure["hostnames"], ["openwebui.albandrieu.com"])
        self.assertTrue(exposure["access"]["required"])
        cors = next(item for item in service["environment"] if item.startswith("CORS_ALLOW_ORIGIN="))
        self.assertIn("https://openwebui.albandrieu.com", cors)

    def test_homeassistant_already_uses_canonical_runtime_identity(self) -> None:
        compose = yaml.safe_load((ROOT / "apps/homeassistant/compose.yml").read_text())
        self.assertEqual(list(compose["services"]), ["homeassistant"])
        svc = compose["services"]["homeassistant"]
        self.assertEqual(svc["container_name"], "homeassistant")
        # Composant porté par la VM HAOS depuis le 19/12 (H19), conteneur gardé pour le retour arrière.
        self.assertEqual(svc["x-nabla"]["runtime"], {"provider": "truenas-vm", "instances": ["haos"]})
        self.assertIn("/mnt/cpool/ha/config:/config", svc["volumes"])

    def test_exposure_catalog_and_private_bichon_policy(self) -> None:
        self.assertRaises(KeyError, entity, "open-webui")
        self.assertEqual(route("openwebui", "openwebui.albandrieu.com")["visibility"], "public")
        self.assertEqual(route("gatus")["backend"]["port"], 8085)
        bichon = route("bichon")
        self.assertEqual(bichon["backend"]["port"], 15630)
        self.assertEqual(bichon["visibility"], "lan")

    def test_rename_script_is_fail_closed_and_does_not_mutate_cloudflare(self) -> None:
        script = (ROOT / "scripts/truenas/migrate-homeassistant-openwebui-names.sh").read_text()
        self.assertIn('mode="--check"', script)
        self.assertIn('"--apply"', script)
        self.assertIn('NABLA_RUNTIME_CHANGE_APPROVED', script)
        self.assertIn('"${old_project}" == "openwebui"', script)
        self.assertIn('docker rename open-webui "${backup}"', script)
        self.assertIn('docker rename "${backup}" open-webui', script)
        self.assertIn('TrueNAS', script)
        self.assertLess(script.index("nabla_profile_guard_legacy_mutation"), script.index("docker stop"))
        self.assertNotIn("docker compose down", script)
        self.assertNotIn("docker volume rm", script)
        self.assertNotIn("cloudflared tunnel route dns", script)


if __name__ == "__main__":
    unittest.main()
