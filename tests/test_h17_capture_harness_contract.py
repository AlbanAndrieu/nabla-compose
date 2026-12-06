"""Offline contract for the H17 receipt-capture harness.

The harness only orchestrates capture + the already-tested parity checker, so this
guards the safety properties (no secrets in argv, private perms, right endpoints)
and proves the deployed Backstage V2 catalog it captures is accepted as --compose.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "scripts/truenas/capture-h17-receipts.sh"
CHECKER = ROOT / "scripts/quality/check-h17-runtime-receipts.py"
ENTITIES = ROOT / "catalog/generated/entities.json"


def _checker():
    spec = importlib.util.spec_from_file_location("h17_checker", CHECKER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_harness_is_executable_and_fail_closed() -> None:
    text = HARNESS.read_text(encoding="utf-8")
    assert HARNESS.stat().st_mode & 0o111, "harness must be executable"
    assert "set -euo pipefail" in text
    assert "umask 077" in text  # private receipts default to 0600


def test_harness_captures_the_four_named_receipts_for_the_checker() -> None:
    text = HARNESS.read_text(encoding="utf-8")
    for receipt in ("compose.json", "sample.json", "site.json", "status.json"):
        assert receipt in text, receipt
    # The Sample vantages go through the host observer (host runtime key), not a vault unlock.
    assert "read-sample-observer.sh" in text
    assert "/api/site/catalog/v2" in text
    assert "/api/homelab/status" in text
    assert "check-h17-runtime-receipts.py" in text


def test_harness_keeps_access_token_out_of_argv() -> None:
    text = HARNESS.read_text(encoding="utf-8")
    # Owner token comes from the environment and reaches curl through a header FD.
    assert "CF_ACCESS_CLIENT_SECRET" in text
    assert "secrets_curl_headers" in text
    # Never passed as a curl -H/--header literal (which would expose it in argv).
    assert '--header "CF-Access' not in text
    assert "-H 'CF-Access" not in text
    # No hard-coded Cloudflare service-token secret literal.
    assert 'CF_ACCESS_CLIENT_SECRET="' not in text
    assert "CF_ACCESS_CLIENT_SECRET='" not in text


def test_deployed_v2_catalog_is_accepted_as_compose_receipt() -> None:
    module = _checker()
    payload = module.read_receipt(ENTITIES, private=False)
    revision, refs = module.catalog_refs(payload)
    assert module.REV.fullmatch(revision), revision
    assert refs, "empty entityRef set"
    # The checker requires the Sentry edge in the source graph.
    assert "component:default/sentry-edge" in refs
