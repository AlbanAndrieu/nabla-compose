"""Contrat hors ligne H05 : un seul chemin d'alerte, émetteurs directs déclarés."""

from pathlib import Path
import re
import subprocess
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "config/monitoring/notification-senders.yml"
# Marqueurs d'un envoi direct ou d'un appel au point d'entrée Apprise.
SENDER = re.compile(
    r"hooks\.slack\.com|SLACK_WEBHOOK|discord(?:app)?\.com/api/webhooks"
    r"|api\.telegram\.org|ntfy\.sh|apprise:8000/notify"
)
# La documentation et les tests citent ces marqueurs sans rien envoyer.
IGNORED = re.compile(r"^(docs/|tests/|config/monitoring/notification-senders\.yml$)|\.md$")
ROLES = {"alerting", "report", "support"}
VIAS = {"apprise", "slack-direct", "slack-native"}


def tracked_senders() -> set[str]:
    files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True,
                           check=True).stdout.decode().split("\0")
    found = set()
    for name in filter(None, files):
        path = ROOT / name
        if IGNORED.search(name) or not path.is_file() or path.is_symlink():
            continue
        try:
            if SENDER.search(path.read_text(encoding="utf-8")):
                found.add(name)
        except (UnicodeDecodeError, OSError):
            continue
    return found


class NotificationSendersContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = yaml.safe_load(INVENTORY.read_text(encoding="utf-8"))
        cls.declared = {entry["path"]: entry for entry in cls.data["senders"]}

    def test_inventory_shape(self):
        self.assertEqual(self.data["schemaVersion"], 1)
        self.assertEqual(self.data["alertPath"], "apprise")
        ids = [entry["id"] for entry in self.data["senders"]]
        self.assertEqual(len(ids), len(set(ids)), "identifiant d'émetteur en double")
        for entry in self.data["senders"]:
            self.assertIn(entry["role"], ROLES, entry["id"])
            self.assertIn(entry["via"], VIAS, entry["id"])

    def test_every_tracked_sender_is_declared_and_no_entry_is_stale(self):
        found = tracked_senders()
        known = set(self.declared) | set(self.data.get("inventoryOnly", []))
        self.assertEqual(found - known, set(), "émetteur de notification non déclaré")
        self.assertEqual(known - found, set(), "entrée obsolète dans l'inventaire")

    def test_direct_alerting_needs_an_explicit_exception(self):
        for entry in self.data["senders"]:
            if entry["role"] == "alerting" and entry["via"] != "apprise":
                self.assertTrue(entry.get("exception"), f"{entry['id']} contourne Apprise")

    def test_rule_engines_route_to_alertmanager_only(self):
        loki = yaml.safe_load((ROOT / "apps/grafana/config/loki.yml").read_text(encoding="utf-8"))
        self.assertRegex(loki["ruler"]["alertmanager_url"], r":9093/?$")
        gatus = (ROOT / "apps/gatus/config/config.yml").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"(?m)^alerting:", gatus), "Gatus ne doit pas notifier directement")

    def test_negative_undeclared_sender_is_detected(self):
        # Un webhook Slack ajouté sans déclaration doit être vu par le motif.
        self.assertTrue(SENDER.search('curl -X POST "https://hooks.slack.com/services/T/B/X"'))
        self.assertIsNone(SENDER.search("http://apprise:8000/health"))


if __name__ == "__main__":
    unittest.main()
