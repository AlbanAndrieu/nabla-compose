"""The required observability check must run every rule test, on the deployed images."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/observability-ci.yml").read_text(encoding="utf-8")


def test_every_rule_test_file_runs() -> None:
    assert "promtool test rules /etc/prometheus/tests/*.test.yml" in WORKFLOW
    assert not re.search(r"tests/[a-z][a-z-]*\.test\.yml", WORKFLOW)


def test_images_are_pinned_and_identical_to_the_deployed_ones() -> None:
    images = set(re.findall(r"^\s+((?:prom|grafana)/\S+) \\$", WORKFLOW, re.MULTILINE))
    deployed = "".join((ROOT / f"apps/{app}/compose.yml").read_text(encoding="utf-8") for app in ("grafana", "prometheus"))

    assert len(images) == 3
    for image in images:
        name, _, digest = image.partition("@")
        assert re.fullmatch(r"sha256:[0-9a-f]{64}", digest), name
        assert digest in deployed, name
