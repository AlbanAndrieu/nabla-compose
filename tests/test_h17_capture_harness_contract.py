"""Offline contract for the H17 receipt-capture harness.

The harness only orchestrates capture + the already-tested parity checker, so this
guards the safety properties (no secrets in argv, private perms, right endpoints)
and proves the deployed Backstage V2 catalog it captures is accepted as --compose.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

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


def _run_harness(tmp_path: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    base = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    return subprocess.run(
        ["bash", str(HARNESS), str(tmp_path / "out")],
        env={**base, **env}, capture_output=True, text=True, timeout=30, check=False,
    )


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({}, "exactly one of"),
        ({"NABLA_SITE_RECEIPT_FILE": "SITE", "NABLA_SITE_CATALOG_URL": "https://x.invalid/"}, "exactly one of"),
        ({"NABLA_SITE_RECEIPT_FILE": "MISSING"}, "regular file"),
        ({"NABLA_SITE_RECEIPT_FILE": "LINK"}, "regular file"),
        ({"NABLA_SITE_CATALOG_URL": "https://x.invalid/", "CF_ACCESS_CLIENT_ID": "id"}, "set together"),
    ],
)
def test_harness_refuses_ambiguous_or_unsafe_site_source(tmp_path: Path, env: dict[str, str], message: str) -> None:
    site = tmp_path / "site.json"
    site.write_text("{}", encoding="utf-8")
    (tmp_path / "link.json").symlink_to(site)
    paths = {"SITE": str(site), "MISSING": str(tmp_path / "absent.json"), "LINK": str(tmp_path / "link.json")}
    resolved = {k: paths.get(v, v) for k, v in env.items()}
    result = _run_harness(tmp_path, resolved)
    assert result.returncode == 2
    assert message in result.stderr
    assert not (tmp_path / "out").exists(), "refusal must happen before any capture"


def test_harness_accepts_owner_browser_receipt_without_access_token(tmp_path: Path) -> None:
    site = tmp_path / "site.json"
    site.write_text("{}", encoding="utf-8")
    result = _run_harness(tmp_path, {"NABLA_SITE_RECEIPT_FILE": str(site)})
    if os.geteuid() == 0:
        pytest.skip("root would run the real host capture")
    # Site source validated: the only remaining refusal is the root requirement.
    assert result.returncode == 2
    assert "must run as root" in result.stderr


def test_harness_records_sample_provenance_and_refuses_a_mid_capture_restart() -> None:
    text = HARNESS.read_text(encoding="utf-8")
    # Provenance gate: one Sample deployment per receipt set (13/12: a cron
    # redeploy right after the capture left the set without a provable revision).
    assert "provenance.json" in text
    assert "org.opencontainers.image.revision" in text
    assert text.index('sample_before="$(sample_identity)"') < text.index('"${out}/sample.json"')
    assert text.index('sample_after="$(sample_identity)"') > text.index('"${out}/site.json"')
    assert '"${sample_before}" != "${sample_after}"' in text
    # Root reads a checkout owned by the operator: git must not trip on safe.directory.
    assert 'safe.directory="${repo}"' in text
