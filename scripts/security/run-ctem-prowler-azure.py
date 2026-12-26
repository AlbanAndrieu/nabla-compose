#!/usr/bin/env python3
"""Bounded private Prowler Azure pilot on TrueNAS; no automatic import."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
ATTRIBUTION = runpy.run_path(str(ROOT / "scripts/security/scan_attribution.py"))
CANONICAL = Path("/mnt/cpool/compose/nabla-compose")
REPORTS = Path("/mnt/cpool/nabla-ops/reports/prowler")
SECRET = Path("/mnt/cpool/secrets/runtime/prowler/.env.secrets")
COMPOSE = ROOT / "config/security/ctem/prowler.compose.yml"
DOCKER = ["docker", "--host", "unix:///var/run/docker.sock"]
MIN_AVAILABLE_KIB = 3 * 1024 * 1024  # 1 GiB job + 2 GiB reserve; pilot only.
MAX_REPORT = 32 * 1024 * 1024
DIGEST = re.compile(r"sha256:[a-f0-9]{64}\Z")
STATUSES = ("PASS", "FAIL", "MANUAL", "MUTED")


def identifier(value: str) -> str:
    parsed = str(uuid.UUID(value))
    if parsed != value or uuid.UUID(parsed).int == 0:
        raise ValueError("invalid scope identifier")
    return parsed


def available_kib(text: str) -> int:
    lines = re.findall(r"^MemAvailable:[ \t]+([0-9]+)[ \t]+kB$", text, re.M)
    if len(lines) != 1:
        raise ValueError("memory headroom unavailable")
    return int(lines[0])


def require_private(path: Path, *, directory: bool = False) -> None:
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(info.st_mode) or info.st_uid != 0 or info.st_gid != 0
            or stat.S_IMODE(info.st_mode) != (0o700 if directory else 0o600)):
        raise ValueError("private path permissions")


def secret_scope(path: Path, tenant: str) -> None:
    require_private(path)
    if path.stat().st_size > 8192:
        raise ValueError("unexpected credential file size")
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        name, sep, value = line.partition("=")
        if (not sep or name in values or name not in
                {"AZURE_CLIENT_ID", "AZURE_TENANT_ID", "AZURE_CLIENT_SECRET"}
                or not re.fullmatch(r"[A-Za-z0-9._~+/-]+", value)):
            raise ValueError("unexpected credential file format")
        values[name] = value
    if (set(values) != {"AZURE_CLIENT_ID", "AZURE_TENANT_ID", "AZURE_CLIENT_SECRET"}
            or identifier(values["AZURE_TENANT_ID"]) != tenant):
        raise ValueError("credential scope not approved")
    identifier(values["AZURE_CLIENT_ID"])


def command(tenant: str, subscription: str, digest: str, name: str) -> list[str]:
    identifier(tenant)
    identifier(subscription)
    if not DIGEST.fullmatch(digest) or not re.fullmatch(r"ctem-prowler-[a-f0-9]{32}", name):
        raise ValueError("invalid pinned image or job identity")
    return [*DOCKER, "compose", "-f", str(COMPOSE), "--profile", "manual",
            "run", "--rm", "--no-deps", "--pull", "never", "-T", "--name", name,
            "prowler", "azure", "--sp-env-auth", "--subscription-ids", subscription,
            "-M", "json-ocsf", "-o", "/output", "-F", "azure", "--no-color"]


def report_counts(data: bytes, tenant: str, subscription: str) -> dict[str, int]:
    if not 0 < len(data) <= MAX_REPORT:
        raise ValueError("report size")
    rows = json.loads(data)
    if not isinstance(rows, list) or not rows:
        raise ValueError("empty or invalid OCSF evidence")
    counts = dict.fromkeys(STATUSES, 0)
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid OCSF record")
        cloud = row.get("cloud")
        if not isinstance(cloud, dict) or cloud.get("provider") != "azure":
            raise ValueError("unexpected provider")
        account, org = cloud.get("account"), cloud.get("org")
        if (not isinstance(account, dict)
                or account.get("uid") not in (tenant, subscription)
                or not isinstance(org, dict) or org.get("uid") != tenant):
            raise ValueError("unexpected Azure scope")
        status = row.get("status_code")
        if (not isinstance(status, str) or status not in counts
                or not isinstance(row.get("finding_info"), dict)):
            raise ValueError("unexpected OCSF finding")
        counts[status] += 1
    return counts


def run(tenant: str, subscription: str, digest: str) -> None:
    if (os.geteuid() != 0 or ROOT != CANONICAL
            or os.environ.get("CTEM_PROWLER_AZURE_APPROVED") != "YES"):
        raise ValueError("canonical TrueNAS root and explicit approval required")
    name = "ctem-prowler-" + uuid.uuid4().hex
    args = command(tenant, subscription, digest, name)
    if SECRET.resolve() != SECRET or REPORTS.resolve() != REPORTS:
        raise ValueError("symlinked private path")
    secret_scope(SECRET, tenant)
    require_private(REPORTS, directory=True)
    os.umask(0o077)
    lock_fd = os.open(REPORTS / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock_fd, "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if available_kib(Path("/proc/meminfo").read_text()) < MIN_AVAILABLE_KIB:
            raise ValueError("insufficient memory headroom")
        folder = REPORTS / name
        folder.mkdir(mode=0o700)
        output = folder / "output"
        output.mkdir(mode=0o700)
        os.chown(output, 1000, 1000)  # pinned upstream CLI runs as numeric UID 1000.
        env = {"PATH": os.defpath, "HOME": "/root", "COMPOSE_DISABLE_ENV_FILE": "1",
               "CTEM_PROWLER_REPORT_DIR": str(output),
               "CTEM_PROWLER_IMAGE": "prowlercloud/prowler@" + digest}
        try:
            result = subprocess.run(args, cwd=ROOT, env=env, check=False,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=1200)
        except subprocess.TimeoutExpired:
            subprocess.run([*DOCKER, "rm", "-f", name], env=env, check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            raise
        if result.returncode not in (0, 3):
            raise ValueError("scan incomplete")
        path = output / "azure.ocsf.json"
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_REPORT:
            raise ValueError("evidence unavailable")
        raw = path.read_bytes()
        counts = report_counts(raw, tenant, subscription)
        if bool(counts["FAIL"]) != (result.returncode == 3):
            raise ValueError("exit status inconsistent with evidence")
        ref = ATTRIBUTION["scan_run_ref"](
            "prowler", {"NABLA_SCAN_RUN_ID": "manual-" + name.removeprefix("ctem-prowler-")}
        )
        receipt = {"scanner": "prowler", "provider": "azure", "image_digest": digest,
                   "scan_run_ref": ref,
                   "vantage": "truenas", "checked_at": datetime.now(timezone.utc).isoformat(),
                   "tenant_id": tenant, "subscription_id": subscription,
                   "status": "OBSERVED_NOT_CERTIFIED", "counts": counts,
                   "report_sha256": hashlib.sha256(raw).hexdigest(),
                   "coverage_verified": False, "findings": None}
        with (folder / "receipt.json").open("x", encoding="utf-8") as handle:
            json.dump(receipt, handle, indent=2)
            handle.write("\n")
    print("PROWLER_AZURE_STAGED_NOT_VALIDATED; private receipt; no import")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--run", action="store_true")
    parser.add_argument("--tenant-id")
    parser.add_argument("--subscription-id")
    parser.add_argument("--image-digest")
    args = parser.parse_args()
    if args.check:
        print("CHECK: one manual Azure job; 1 CPU/1 GiB; 3 GiB MemAvailable required; no network")
        return 0
    if not all((args.tenant_id, args.subscription_id, args.image_digest)):
        parser.error("explicit tenant, subscription and reviewed local image digest required")
    try:
        run(args.tenant_id, args.subscription_id, args.image_digest)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        print("PROWLER_AZURE_INCOMPLETE_OR_BLOCKED; no verified finding count", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
