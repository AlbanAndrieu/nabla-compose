"""Offline contracts for current roadmap, immutable archive and navigation.

Never access GitHub, production hosts, secrets or shell state.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "docs/archive/roadmap-through-2026-10-24.md"
# Reviewed source with the YubiKey serial numbers redacted in bbb677b7.
ORIGINAL_GIT_BLOB_SHA = "dd05c395993f61a7c6a11eba75a5d34ab169e03a"
CHECK_LINKS = (
    "README.md",
    "docs/roadmap.md",
    "docs/runbooks/README.md",
    "docs/runbooks/homelab-runtime-acceptance.md",
    "docs/runbooks/homelab-refactoring-risk-register.md",
)


def test_archive_is_byte_for_byte_identical_to_reviewed_source() -> None:
    data = ARCHIVE.read_bytes()
    header = f"blob {len(data)}\0".encode("ascii")
    git_blob = hashlib.sha1(header + data, usedforsecurity=False).hexdigest()
    assert git_blob == ORIGINAL_GIT_BLOB_SHA
    assert len(data.splitlines()) > 3000


def test_active_roadmap_links_archive_and_preserves_acceptance_states() -> None:
    roadmap = (ROOT / "docs/roadmap.md").read_text(encoding="utf-8")
    # H1 suffix evolves (e.g. "roadmap active" -> "plan actif (28 novembre 2026)");
    # contract only the stable "Services Homelab —" prefix.
    assert roadmap.startswith("# Services Homelab — ")
    assert "archive/roadmap-through-2026-10-24.md" in roadmap
    assert "NOT_VERIFIED" in roadmap
    # #461 reworded "ACCEPTED (runtime)" to "ACCEPTED` = recette runtime"; the
    # acceptance-state vocabulary is preserved, so contract the stable token.
    assert "ACCEPTED" in roadmap


def test_documentation_relative_links_resolve_inside_repository() -> None:
    markdown_link = re.compile(r"(?<!!)\[[^]]+\]\(([^)]+)\)")
    for relative in CHECK_LINKS:
        page = ROOT / relative
        source = page.read_text(encoding="utf-8")
        for link in markdown_link.findall(source):
            target = link.split("#", 1)[0]
            if not target or "://" in target or target.startswith("mailto:"):
                continue
            resolved = (page.parent / target).resolve()
            assert resolved.is_relative_to(ROOT), (relative, link)
            # A link may target a directory (e.g. ../incidents/), which GitHub
            # renders as a listing; require it to exist, not to be a file.
            assert resolved.exists(), (relative, link)
