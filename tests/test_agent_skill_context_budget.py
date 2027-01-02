"""Keep frequently loaded Nabla skill entrypoints bounded and references present."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / ".agents" / "skills"


@pytest.mark.parametrize(("name", "limit", "references"), [
    ("pfsense-api-debugging", 6000, (
        "SHELL.md", "HISTORICAL-MEMORY-DNS.md", "API-IDENTITIES.md", "HISTORICAL-NETWORK.md",
    )),
    ("nabla-service-catalog", 6000, ("METADATA.md", "RELATIONS.md", "CONSUMERS.md")),
    ("docker-compose-orchestration", 9000, ("RUNTIME-LAYOUT.md", "SHARED-SERVICES.md")),
])
def test_entrypoint_budget_and_reference_wiring(name, limit, references):
    directory = ROOT / name
    raw = (directory / "SKILL.md").read_bytes()
    assert len(raw) <= limit
    for reference in references:
        assert f"]({reference})" in raw.decode()
        assert (directory / reference).stat().st_size > 0


def test_catalog_entrypoint_covers_generated_artifacts_after_rebase():
    text = (ROOT / "nabla-service-catalog" / "SKILL.md").read_text()
    assert "generate-catalog-v2-artifacts.py --check" in text
    assert "GitHub Update branch alone does not run generators" in text
    for name in ("entities.json", "homelab.cdx.json", "identity-map.json", "operator-inventory.json"):
        assert name in text


def test_retired_pfsense_is_historical_not_current():
    text = (ROOT / "pfsense-api-debugging" / "SKILL.md").read_text()
    assert "retired since 18 November 2026" in text
    assert "Freebox/R7000 is the current edge" in text
    assert "No LAN or API probing" in text
