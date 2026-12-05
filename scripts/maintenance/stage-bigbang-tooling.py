#!/usr/bin/env python3
"""Prepare reviewed workstation tool upgrades and regenerate real lockfiles.

--check is read-only/offline. --apply requires the workstation, a clean Git
worktree, mise and npm. Never synthesize package digests or edit generated
checksum records in Python.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]

# Old → approved target. Major Terragrunt upgrade needs standalone IaC smoke
# before publication; this command only stages toolchain configuration.
MAPPINGS: dict[str, dict[str, str]] = {
    "mise.toml": {
        'uv = "0.13.0"': 'uv = "0.13.13"',
        'just = "1.58.0"': 'just = "1.59.0"',
        'dagger = "0.21.10"': 'dagger = "0.21.12"',
        'terragrunt = "0.97.0"': 'terragrunt = "1.2.4"',
    },
    ".pre-commit-config.yaml": {
        'rev: "v2.6.4"': 'rev: "v2.6.10"',
        'additional_dependencies: ["@biomejs/biome@2.4.12"]':
            'additional_dependencies: ["@biomejs/biome@2.6.10"]',
    },
    "tests/test_dagger_agent_contract.py": {
        'DAGGER_STABLE = "0.21.10"': 'DAGGER_STABLE = "0.21.12"',
        'BIOME_VERSION = "2.4.12"': 'BIOME_VERSION = "2.6.10"',
    },
}
BIOME_VERSION = "2.6.10"
BACKUP_FILES = (
    "mise.toml", "mise.lock", ".pre-commit-config.yaml",
    "tests/test_dagger_agent_contract.py", "package.json", "package-lock.json",
)


def render(relative: str) -> tuple[str, bool]:
    """Accept an exact old or already-upgraded target, reject unknown drift."""
    original = (ROOT / relative).read_text(encoding="utf-8")
    updated = original
    for old, new in MAPPINGS[relative].items():
        old_present = old in updated
        new_present = new in updated
        if old_present == new_present:
            raise ValueError(f"{relative}: ambiguous or missing tool pin: {old}")
        if old_present:
            updated = updated.replace(old, new, 1)
    return updated, updated != original


def check() -> int:
    changes: list[str] = []
    for path in MAPPINGS:
        try:
            _, required = render(path)
        except (OSError, UnicodeError, ValueError) as error:
            print(f"ERROR {error}", file=sys.stderr)
            return 2
        if required:
            changes.append(path)
    for lock in ("mise.lock", "package-lock.json"):
        if not (ROOT / lock).is_file():
            print(f"ERROR missing generated lock: {lock}", file=sys.stderr)
            return 2
    print(
        "TOOLING_UPGRADE_PENDING" if changes else "TOOLING_PINS_STAGED",
        ", ".join(changes) if changes else "source pins present",
    )
    print("LOCK_GENERATION_NOT_RUN; requires workstation --apply")
    return 0


def apply() -> int:
    if os.environ.get("AGENT_EXECUTION_MODE") != "workstation":
        print("ERROR --apply requires AGENT_EXECUTION_MODE=workstation", file=sys.stderr)
        return 2
    for command in ("git", "mise", "npm"):
        if shutil.which(command) is None:
            print(f"ERROR missing workstation executable: {command}", file=sys.stderr)
            return 2
    if subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip():
        print("ERROR tracked files must be clean before lock regeneration", file=sys.stderr)
        return 2

    updated = {path: render(path) for path in MAPPINGS}
    backup = {path: (ROOT / path).read_bytes() for path in BACKUP_FILES}
    try:
        for relative, (source, changed) in updated.items():
            if changed:
                (ROOT / relative).write_text(source, encoding="utf-8")
        subprocess.run(["mise", "lock"], cwd=ROOT, check=True)
        subprocess.run(
            ["npm", "install", "--package-lock-only", "--ignore-scripts",
             "--save-dev", "--save-exact", f"@biomejs/biome@{BIOME_VERSION}"],
            cwd=ROOT, check=True,
        )
        manifest = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        lock = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))
        if manifest["devDependencies"]["@biomejs/biome"] != BIOME_VERSION:
            raise ValueError("Biome manifest was not set to the approved version")
        if lock["packages"]["node_modules/@biomejs/biome"]["version"] != BIOME_VERSION:
            raise ValueError("Biome lockfile was not generated at the approved version")
        for path, (_, changed) in updated.items():
            if changed and not (ROOT / path).is_file():
                raise ValueError(f"generated target missing: {path}")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        # Roll back only the six named files after a clean-tree preflight.
        for path, value in backup.items():
            (ROOT / path).write_bytes(value)
        print(f"ERROR tooling upgrade rolled back: {error}", file=sys.stderr)
        return 2

    print("TOOLS_STAGED_WITH_REAL_LOCKS: review git diff before commit")
    print("Run python3 -m pytest -q tests/test_dagger_agent_contract.py")
    print("Run mise run agent-pre-push on the exact committed SHA")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="read-only planned upgrade")
    mode.add_argument("--apply", action="store_true", help="prepare pins and real generated locks")
    args = parser.parse_args()
    return apply() if args.apply else check()


if __name__ == "__main__":
    raise SystemExit(main())
