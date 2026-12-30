"""Materialize only release metadata from the exact OpenClaw gitlink, never run child code."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "catalog/openclaw-release.json"
SUBMODULE = "apps/openclaw"
URL = "https://github.com/AlbanAndrieu/nabla-openclaw.git"
SHA = re.compile(r"[0-9a-f]{40}")
GATEWAY = re.compile(r"ghcr\.io/openclaw/openclaw:[0-9]+\.[0-9]+\.[0-9]+@sha256:[0-9a-f]{64}")
DEVBOX = re.compile(r"nabla/openclaw-devbox:[0-9]+\.[0-9]+\.[0-9]+")


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def pinned_revision(root: Path) -> str:
    line = git(root, "ls-files", "--stage", "--", SUBMODULE)
    match = re.fullmatch(r"160000 ([0-9a-f]{40}) 0\tapps/openclaw", line)
    if not match:
        raise ValueError("Missing or unresolved OpenClaw gitlink")
    return match[1]


def release(repo: Path, revision: str) -> dict:
    if not SHA.fullmatch(revision):
        raise ValueError("Expected an exact Git commit SHA")
    def read(path: str) -> str:
        return git(repo, "show", f"{revision}:{path}")

    gateway = yaml.safe_load(read("deploy/truenas/compose.yml"))["services"]["openclaw-gateway"]["image"]
    devbox = yaml.safe_load(read("deploy/truenas/devbox/compose.yml"))["services"]["openclaw-devbox"]["image"]
    target = json.loads(read("deploy/truenas/target-contract.json"))["target"]
    if not GATEWAY.fullmatch(gateway) or not DEVBOX.fullmatch(devbox):
        raise ValueError("Unpinned or unexpected OpenClaw image")
    if gateway != target["image"] + "@" + target["image_digest"]:
        raise ValueError("OpenClaw target contract disagrees with Compose")
    return {"revision": revision, "gatewayImage": gateway, "devboxImage": devbox}


def refresh(root: Path, revision: str, source_repo: Path | None = None) -> None:
    if not SHA.fullmatch(revision):
        raise ValueError("Expected an exact Git commit SHA")
    child = root / SUBMODULE
    if source_repo is not None:
        data = release(source_repo, revision)
    elif (child / ".git").exists():
        # The git-submodules manager already checked out newDigest.
        data = release(child, revision)
    else:
        # Only the canonical public upstream and exact SHA: never fetch a moving branch
        # or run anything from the child repository. Renovate supplies newDigest.
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "--quiet")
            git(repo, "fetch", "--quiet", "--depth=1", URL, revision)
            data = release(repo, revision)
    (root / SNAPSHOT).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def check(root: Path) -> None:
    data = json.loads((root / SNAPSHOT).read_text(encoding="utf-8"))
    if set(data) != {"revision", "gatewayImage", "devboxImage"}:
        raise ValueError("Unexpected OpenClaw release metadata")
    if data["revision"] != pinned_revision(root):
        raise ValueError("OpenClaw release metadata is stale for the staged/committed gitlink")
    if not GATEWAY.fullmatch(data["gatewayImage"]) or not DEVBOX.fullmatch(data["devboxImage"]):
        raise ValueError("Invalid OpenClaw image metadata")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--revision")
    parser.add_argument("--source-repo", type=Path, help="Local child clone for offline regeneration")
    args = parser.parse_args()
    if args.check:
        check(ROOT)
    else:
        refresh(ROOT, args.revision, args.source_repo)


if __name__ == "__main__":
    main()
