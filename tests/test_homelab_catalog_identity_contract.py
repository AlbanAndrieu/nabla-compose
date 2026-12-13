"""Identité des entités exposées : un seul metadata.name par entité (catalogue V2)."""

import json
from collections import Counter
from pathlib import Path

from tests._catalog_state import route

ROOT = Path(__file__).resolve().parents[1]


def _entities() -> list[dict]:
    return json.loads((ROOT / "catalog/generated/entities.json").read_text(encoding="utf-8"))["entities"]


def test_entity_names_are_unique_case_insensitively() -> None:
    names = Counter(
        item["metadata"]["name"].casefold()
        for item in _entities()
        if item["kind"] in {"Component", "Resource"}
    )
    duplicates = sorted(name for name, count in names.items() if count > 1)
    assert not duplicates, f"duplicate entity names: {duplicates}"


def test_languagetool_has_a_single_entity_with_its_observed_public_route() -> None:
    entries = [i for i in _entities() if "languagetool" in i["metadata"]["name"]]
    assert [i["metadata"]["name"] for i in entries] == ["languagetool"]
    exposure = route("languagetool", "languagetool.albandrieu.com")
    assert exposure["backend"]["port"] == 8010
    # Cloudflare Access répond pour ce hostname (302 vers la page de login Access).
    assert exposure["visibility"] == "public"
    assert exposure["access"]["required"] is True
