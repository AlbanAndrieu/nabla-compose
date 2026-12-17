"""Chaque image TrueNAS App du catalogue généré est épinglée par digest (décision du 17/12/2026)."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PINNED = re.compile(r"@sha256:[0-9a-f]{64}\b")
# Images construites localement sur TrueNAS : aucun digest de registre à épingler.
LOCAL_BUILDS = {
    "component:default/dsomm-baseline",
    "component:default/fastapi-sample",
    "component:default/mcp-defectdojo",
    "component:default/mcp-gatus",
    "component:default/mcp-sentry",
    "component:default/mcpentra",
    "component:default/wazuh-forwarder",
    "resource:default/opensearch",
}


def test_truenas_app_images_are_digest_pinned() -> None:
    entities = json.loads((ROOT / "catalog/generated/entities.json").read_text(encoding="utf-8"))["entities"]
    unpinned = sorted(
        f"{entity['entityRef']}: {image}"
        for entity in entities
        if (runtime := entity.get("x-nabla", {}).get("runtime", {})).get("provider") == "truenas-app"
        and (image := runtime.get("image")) is not None
        and entity["entityRef"] not in LOCAL_BUILDS
        and not PINNED.search(image)
    )
    assert unpinned == []
