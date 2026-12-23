"""Contrat OpenSpec define-intrusion-alerting 2.1 : libellés obligatoires des alertes de sécurité."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "check_intrusion_alert_labels", ROOT / "scripts/security/check-intrusion-alert-labels.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def rule(**labels) -> dict:
    return {"alert": "X", "expr": "1", "labels": {"scope": "security", **labels}}


def test_repository_security_rules_carry_state_and_asset():
    assert mod.rule_files(), "aucun fichier de règles trouvé"
    assert mod.check(mod.rule_files()) == []


def test_missing_state_or_asset_fails_before_publication():
    assert mod.violations(rule(asset="keycloak"))  # état absent
    assert mod.violations(rule(intrusion_state="TENTATIVE"))  # actif absent
    assert mod.violations(rule(intrusion_state="TENTATIVE", asset=" "))


def test_rule_never_claims_a_confirmed_intrusion():
    assert mod.violations(rule(intrusion_state="INTRUSION_CONFIRMEE", asset="truenas"))


def test_immediate_alert_needs_a_response_sheet():
    probable = rule(intrusion_state="INTRUSION_PROBABLE", asset="keycloak")
    assert mod.violations(probable)
    probable["annotations"] = {"runbook_url": "docs/runbooks/security/keycloak-login.md"}
    assert mod.violations(probable) == []


def test_non_security_rules_are_out_of_scope():
    assert mod.violations({"alert": "X", "labels": {"scope": "observability"}}) == []


def test_configmap_rules_are_read():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "loki-rules.yaml"
        p.write_text("kind: ConfigMap\ndata:\n  k.yaml: |\n    groups:\n    - rules:\n"
                     "      - alert: Y\n        labels: {scope: security}\n")
        assert mod.check([p]) and "Y: intrusion_state" in mod.check([p])[0]
