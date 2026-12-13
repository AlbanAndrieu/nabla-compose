"""Discover Compose definitions in Git checkouts and source archives."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

COMPOSE_PATH_RE = re.compile(
    r"(^|/)(?:compose|docker-compose)(?:[.-][^./]+)?\.ya?ml$"
)


def app_catalog_descriptors(root: Path) -> list[Path]:
    """apps/*/catalog-info.yaml owned by this repository.

    A submodule (apps/openclaw) owns its own descriptor and is not checked out
    in CI, so including it would make generated artifacts depend on the clone.
    """
    return sorted(
        path for path in (root / "apps").glob("*/catalog-info.yaml")
        if not (path.parent / ".git").exists()
    )


OPERATIONAL_STATE_LABEL = "albandrieu.com/operational-state"


def operational_states(root: Path) -> dict[str, str]:
    """État opérationnel par metadata.name, lu dans le seul catalog-info.yaml.

    Autorité unique depuis la suppression de x-nabla.status. retired est projeté
    en disabled, seul vocabulaire des générateurs (active/planned/disabled).
    """
    import yaml

    states: dict[str, str] = {}
    for path in (*app_catalog_descriptors(root), root / "catalog" / "catalog-info.yaml"):
        if not path.is_file():
            continue
        for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            metadata = (doc or {}).get("metadata") or {}
            state = (metadata.get("labels") or {}).get(OPERATIONAL_STATE_LABEL)
            if metadata.get("name") and state:
                states[str(metadata["name"])] = "disabled" if state == "retired" else str(state)
    return states


def backstage_dependencies(root: Path) -> list[tuple[str, str, str]]:
    """(source, cible, chemin) des spec.dependsOn Backstage, par metadata.name."""
    import yaml

    edges: list[tuple[str, str, str]] = []
    for path in (*app_catalog_descriptors(root), root / "catalog" / "catalog-info.yaml"):
        if not path.is_file():
            continue
        for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            name = ((doc or {}).get("metadata") or {}).get("name")
            for target in ((doc or {}).get("spec") or {}).get("dependsOn") or []:
                if name and isinstance(target, str) and target.strip():
                    # component:default/x, resource:x ou x : seul le nom joint la topologie.
                    target_name = target.strip().rsplit("/", 1)[-1].rsplit(":", 1)[-1]
                    edges.append((str(name), target_name, path.relative_to(root).as_posix()))
    return edges


def _archive_compose_paths(root: Path) -> list[Path]:
    """Discover Compose files from an immutable source archive without .git."""
    candidates = set(root.rglob("*.yml")) | set(root.rglob("*.yaml"))
    return sorted(
        path.relative_to(root)
        for path in candidates
        if path.is_file()
        and COMPOSE_PATH_RE.search(path.relative_to(root).as_posix())
    )


def tracked_compose_paths(root: Path) -> list[Path]:
    """Return tracked Compose paths, with a source-archive fallback."""
    if not (root / ".git").exists():
        return _archive_compose_paths(root)

    result = subprocess.run(
        ["git", "ls-files", "*.yml", "*.yaml"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return sorted(
        Path(line)
        for line in result.stdout.splitlines()
        if COMPOSE_PATH_RE.search(line) and (root / line).is_file()
    )
