"""Private Opengrep SARIF pilot: scan snapshots and compare observed findings.

No network services, uploads, edits, LLM calls or vulnerability closure.
The caller supplies a reviewed installed scanner and local rules in a sandbox.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import stat
import subprocess
import sys
import tempfile

MAX_REPORT = 20 * 1024 * 1024
FINGERPRINT = "matchBasedId/v1"
SCOPE = "opengrep-full-checkout-v1"
REPORT = "opengrep.sarif"
RECEIPT = "sast-receipt.json"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def private_directory(path: Path) -> None:
    require(path.is_absolute() and path.resolve() == path and path.is_dir()
            and not path.stat().st_mode & 0o077, "private canonical directory required")


def private_read(path: Path, limit: int) -> bytes:
    private_directory(path.parent)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o077,
                "private regular file required")
        require(0 < info.st_size <= limit, "report size invalid")
        data = stream.read(limit + 1)
        require(len(data) == info.st_size, "report changed or exceeded limit")
        return data


def sarif_snapshot(data: bytes) -> tuple[str, set[tuple[str, str]], int]:
    """Strict pilot profile, not an exhaustive OASIS schema validator."""
    document = json.loads(data)
    require(isinstance(document, dict) and document.get("version") == "2.1.0",
            "expected SARIF 2.1.0")
    runs = document.get("runs")
    require(isinstance(runs, list) and len(runs) == 1, "expected one full scan run")
    run = runs[0]
    driver = run["tool"]["driver"]
    version = driver.get("semanticVersion", driver.get("version"))
    require(driver.get("name") == "Opengrep" and isinstance(version, str)
            and bool(re.fullmatch(r"[0-9A-Za-z.+-]{1,80}", version)),
            "unexpected scanner identity")
    invocations = run.get("invocations")
    require(isinstance(invocations, list) and len(invocations) == 1
            and invocations[0].get("executionSuccessful") is True
            and not invocations[0].get("toolExecutionNotifications")
            and not invocations[0].get("toolConfigurationNotifications"),
            "incomplete scan or scanner notification")
    results = run.get("results")
    require(isinstance(results, list), "missing results")
    keys: set[tuple[str, str]] = set()
    with_fix = 0
    for result in results:
        require("baselineState" not in result and not result.get("suppressions"),
                "diff or suppressed findings not supported")
        rule = result.get("ruleId")
        fingerprint = result.get("fingerprints", {}).get(FINGERPRINT)
        require(isinstance(rule, str) and 0 < len(rule) <= 512
                and isinstance(fingerprint, str)
                and bool(re.fullmatch(r"[0-9a-f]{128}_[0-9]+", fingerprint)),
                "stable Opengrep fingerprint required")
        key = (rule, fingerprint)
        require(key not in keys, "duplicate finding identity")
        keys.add(key)
        with_fix += bool(result.get("fixes"))
    return version, keys, with_fix


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), *args], stderr=subprocess.DEVNULL,
        text=True, timeout=30,
    ).strip()


def limit_report_file() -> None:
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_REPORT, MAX_REPORT))


def scan(root: Path, output: Path, rules: Path, expected_digest: str,
         scanner: Path, project: str) -> dict:
    require(root.is_absolute() and root.resolve() == root
            and git(root, "rev-parse", "--show-toplevel") == str(root),
            "canonical repository root required")
    require(not git(root, "status", "--porcelain", "--untracked-files=all"),
            "clean isolated checkout required")
    revision = git(root, "rev-parse", "HEAD")
    require(bool(re.fullmatch(r"[0-9a-f]{40}", revision)), "immutable revision required")
    require(bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", project)),
            "repository identity required")
    origin = git(root, "remote", "get-url", "origin").removesuffix(".git")
    require(origin in {f"https://github.com/{project}", f"git@github.com:{project}",
                       f"ssh://git@github.com/{project}"}, "repository origin mismatch")
    require(rules.is_absolute() and rules.resolve() == rules and rules.is_file()
            and rules.stat().st_size <= 10 * 1024 * 1024,
            "reviewed local rules file required")
    require(scanner.is_absolute() and scanner.resolve() == scanner and scanner.is_file()
            and os.access(scanner, os.X_OK), "installed scanner required")
    rules_data = rules.read_bytes()
    require(bool(re.fullmatch(r"[0-9a-f]{64}", expected_digest))
            and digest(rules_data) == expected_digest, "rules digest mismatch")
    require(output.is_absolute() and output.resolve() == output
            and not output.is_relative_to(root), "output must be outside checkout")
    os.umask(0o077)
    output.mkdir(mode=0o700, exist_ok=False)
    private_directory(output)
    # Copy the exact reviewed bytes, so a moving rule file cannot change the run.
    with tempfile.TemporaryDirectory(dir=output) as temp:
        sandbox = Path(temp)
        rule_copy = sandbox / "rules.yml"
        rule_copy.write_bytes(rules_data)
        env = {"HOME": temp, "PATH": os.defpath, "LANG": "C.UTF-8"}
        with (output / REPORT).open("xb") as stream:
            subprocess.run(
                [str(scanner), "scan", "--config", str(rule_copy), "--strict",
                 "--metrics=off", "--disable-version-check", "--sarif",
                 "--no-rewrite-rule-ids", "--dataflow-traces", "."],
                cwd=root, env=env, stdout=stream, stderr=subprocess.DEVNULL,
                timeout=900, check=True, preexec_fn=limit_report_file,
            )
    data = private_read(output / REPORT, MAX_REPORT)
    version, keys, with_fix = sarif_snapshot(data)
    require(revision == git(root, "rev-parse", "HEAD")
            and not git(root, "status", "--porcelain", "--untracked-files=all"),
            "checkout changed during scan")
    receipt = {
        "schema_version": 1, "state": "complete", "project": project,
        "revision": revision, "scope": SCOPE, "rules_sha256": expected_digest,
        "scanner_version": version, "report_sha256": digest(data),
    }
    with (output / RECEIPT).open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, sort_keys=True)
        stream.write("\n")
    return {"state": "OBSERVED", "findings": len(keys), "with_fix": with_fix,
            "closure_authorized": False}


def load_snapshot(folder: Path) -> tuple[dict, set[tuple[str, str]], int]:
    raw = private_read(folder / REPORT, MAX_REPORT)
    receipt = json.loads(private_read(folder / RECEIPT, 8192))
    version, keys, with_fix = sarif_snapshot(raw)
    require(isinstance(receipt, dict) and receipt.get("schema_version") == 1
            and receipt.get("state") == "complete" and receipt.get("scope") == SCOPE
            and receipt.get("scanner_version") == version
            and receipt.get("report_sha256") == digest(raw)
            and isinstance(receipt.get("project"), str)
            and bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", receipt["project"]))
            and bool(re.fullmatch(r"[0-9a-f]{40}", receipt.get("revision", "")))
            and bool(re.fullmatch(r"[0-9a-f]{64}", receipt.get("rules_sha256", ""))),
            "invalid snapshot receipt")
    return receipt, keys, with_fix


def compare(before: Path, after: Path) -> dict:
    old, old_keys, _ = load_snapshot(before)
    new, new_keys, with_fix = load_snapshot(after)
    fields = ("project", "scope", "rules_sha256", "scanner_version")
    require(all(old[field] == new[field] for field in fields),
            "different project, scanner, scope or rules")
    return {
        "state": "OBSERVED", "new": len(new_keys - old_keys),
        "persisting": len(old_keys & new_keys),
        "not_observed": len(old_keys - new_keys),
        "current": len(new_keys), "with_fix": with_fix,
        "closure_authorized": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    producer = commands.add_parser("scan")
    producer.add_argument("--root", type=Path, required=True)
    producer.add_argument("--output", type=Path, required=True)
    producer.add_argument("--rules", type=Path, required=True)
    producer.add_argument("--rules-sha256", required=True)
    producer.add_argument("--scanner", type=Path, required=True)
    producer.add_argument("--project", required=True)
    diff = commands.add_parser("compare")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "scan":
            result = scan(args.root, args.output, args.rules, args.rules_sha256,
                          args.scanner, args.project)
        else:
            result = compare(args.before, args.after)
    except (ValueError, KeyError, TypeError, AttributeError, OSError,
            subprocess.SubprocessError, RecursionError):
        # Never echo uncontrolled SARIF, source paths, stderr or secret material.
        print('{"state":"INCOMPLETE","closure_authorized":false}', file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
