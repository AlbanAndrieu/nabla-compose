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
OASIS_SCHEMA_URI = "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json"
# Official OASIS schema, Git revision 1742a253eb654bf8a4ed7c60eaef7412b2c23553.
OASIS_SCHEMA_SHA256 = "c3b4bb2d6093897483348925aaa73af03b3e3f4bd4ca38cef26dcb4212a2682e"
MAX_FIX_FILES = 10
MAX_FIX_BYTES = 1024 * 1024
MAX_REPLACEMENTS = 100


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


def read_snapshot(folder: Path) -> tuple[dict, bytes, set[tuple[str, str]], int]:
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
    return receipt, raw, keys, with_fix


def load_snapshot(folder: Path) -> tuple[dict, set[tuple[str, str]], int]:
    receipt, _, keys, with_fix = read_snapshot(folder)
    return receipt, keys, with_fix


def comparable(old: dict, new: dict) -> None:
    fields = ("project", "scope", "rules_sha256", "scanner_version")
    require(all(old[field] == new[field] for field in fields),
            "different project, scanner, scope or rules")


def compare(before: Path, after: Path) -> dict:
    old, old_keys, _ = load_snapshot(before)
    new, new_keys, with_fix = load_snapshot(after)
    comparable(old, new)
    return {
        "state": "OBSERVED", "new": len(new_keys - old_keys),
        "persisting": len(old_keys & new_keys),
        "not_observed": len(old_keys - new_keys),
        "current": len(new_keys), "with_fix": with_fix,
        "closure_authorized": False,
    }


def oasis_validator(path: Path):
    """Use only the reviewed, pinned OASIS schema; never resolve a remote URL."""
    try:
        from jsonschema import Draft4Validator
    except ImportError as exc:
        raise ValueError("reviewed jsonschema dependency required") from exc
    require(path.is_absolute() and path.resolve() == path and path.is_file()
            and path.stat().st_size <= 1024 * 1024, "local schema required")
    data = path.read_bytes()
    require(digest(data) == OASIS_SCHEMA_SHA256, "official schema digest mismatch")
    schema = json.loads(data)
    # The pinned schema contains only internal references.
    return Draft4Validator(schema)


def validate_snapshot(folder: Path, schema: Path) -> dict:
    """Validate a complete snapshot before controller admission; no import."""
    validator = oasis_validator(schema)
    receipt, raw, keys, with_fix = read_snapshot(folder)
    require(validator.is_valid(json.loads(raw)), "input not valid OASIS SARIF")
    return {"state": "SCHEMA_VALIDATED", "sarif_version": "2.1.0",
            "sarif_schema_sha256": OASIS_SCHEMA_SHA256,
            "report_sha256": receipt["report_sha256"], "revision": receipt["revision"],
            "project": receipt["project"], "findings": len(keys), "with_fix": with_fix,
            "closure_authorized": False}


def reviewed_blob(root: Path, revision: str, location: dict) -> bytes:
    """Only direct relative URI paths to regular tracked blobs at the exact commit."""
    require(isinstance(location, dict) and set(location) == {"uri"},
            "indirect artifact location needs review")
    uri = location["uri"]
    require(isinstance(uri, str) and bool(re.fullmatch(r"[A-Za-z0-9._/-]{1,512}", uri))
            and all(part not in {"", ".", "..", ".git"} for part in uri.split("/")),
            "unsafe or unsupported artifact URI")
    entry = git(root, "ls-tree", revision, "--", uri)
    match = re.fullmatch(r"(?:100644|100755) blob ([a-f0-9]{40})\t" + re.escape(uri), entry)
    require(match is not None, "artifact not a regular tracked blob")
    blob = match.group(1)
    require(0 < int(git(root, "cat-file", "-s", blob)) <= MAX_FIX_BYTES,
            "artifact too large or empty")
    data = subprocess.check_output(["git", "-C", str(root), "cat-file", "blob", blob],
                                   stderr=subprocess.DEVNULL, timeout=30)
    require(0 < len(data) <= MAX_FIX_BYTES and data.isascii() and b"\r" not in data
            and b"\x00" not in data, "only bounded ASCII LF files supported")
    return data


def simulate_replacements(data: bytes, replacements: list) -> bytes:
    """Simulate a conservative line/column SARIF subset; never write a file."""
    require(isinstance(replacements, list) and 0 < len(replacements) <= MAX_REPLACEMENTS,
            "invalid replacement count")
    lines = data.split(b"\n")
    offsets = [0]
    for line in lines[:-1]:
        offsets.append(offsets[-1] + len(line) + 1)

    def position(line, column):
        require(type(line) is int and type(column) is int
                and 1 <= line <= len(lines) and 1 <= column <= len(lines[line - 1]) + 1,
                "replacement out of bounds")
        return offsets[line - 1] + column - 1

    edits = []
    for replacement in replacements:
        require(isinstance(replacement, dict)
                and set(replacement) in ({"deletedRegion"}, {"deletedRegion", "insertedContent"}),
                "unsupported replacement")
        region = replacement["deletedRegion"]
        require(isinstance(region, dict) and set(region) in (
            {"startLine", "startColumn", "endColumn"},
            {"startLine", "startColumn", "endLine", "endColumn"}),
            "explicit line and column region required")
        start = position(region["startLine"], region["startColumn"])
        end = position(region.get("endLine", region["startLine"]), region["endColumn"])
        require(start <= end, "reversed replacement")
        inserted = replacement.get("insertedContent", {"text": ""})
        require(isinstance(inserted, dict) and set(inserted) == {"text"}
                and isinstance(inserted["text"], str) and inserted["text"].isascii()
                and "\r" not in inserted["text"] and "\x00" not in inserted["text"],
                "unsupported replacement content")
        text = inserted["text"].encode("ascii")
        require(data[start:end] != text, "no-op replacement")
        edits.append((start, end, text))
    edits.sort()
    require(all(a[0] != b[0] and a[1] <= b[0] for a, b in zip(edits, edits[1:])),
            "overlapping or ambiguous replacements")
    require(len(data) + sum(len(text) - (end - start) for start, end, text in edits)
            <= MAX_FIX_BYTES, "candidate exceeds size limit")
    for start, end, text in reversed(edits):
        data = data[:start] + text + data[end:]
    return data


def inspect_fix(folder: Path, root: Path, schema: Path, rule: str,
                fingerprint: str, alternative: int) -> dict:
    """Bind one native fix to a clean checkout and simulate. No patch application."""
    validator = oasis_validator(schema)
    receipt, raw, keys, _ = read_snapshot(folder)
    document = json.loads(raw)
    require(validator.is_valid(document), "input not valid OASIS SARIF")
    require((rule, fingerprint) in keys, "finding identity not found")
    require(root.is_absolute() and root.resolve() == root
            and git(root, "rev-parse", "--show-toplevel") == str(root)
            and git(root, "rev-parse", "HEAD") == receipt["revision"]
            and not git(root, "status", "--porcelain", "--untracked-files=all"),
            "clean checkout at receipt revision required")
    project = receipt["project"]
    require(git(root, "remote", "get-url", "origin").removesuffix(".git") in {
        f"https://github.com/{project}", f"git@github.com:{project}",
        f"ssh://git@github.com/{project}"},
        "repository origin mismatch")
    result = next(r for r in document["runs"][0]["results"]
                  if (r["ruleId"], r["fingerprints"][FINGERPRINT]) == (rule, fingerprint))
    fixes = result.get("fixes", [])
    require(type(alternative) is int and alternative >= 0, "invalid alternative")
    common = {"report_sha256": receipt["report_sha256"], "revision": receipt["revision"],
              "sarif_schema_sha256": OASIS_SCHEMA_SHA256, "apply_authorized": False,
              "closure_authorized": False}
    if not fixes:
        require(alternative == 0, "invalid alternative")
        return {**common, "state": "NO_NATIVE_FIX", "alternatives": 0}
    require(alternative < len(fixes), "invalid alternative")
    fix = fixes[alternative]
    changes = fix["artifactChanges"]
    require(0 < len(changes) <= MAX_FIX_FILES, "too many changed artifacts")
    paths = set()
    fingerprints = []
    for change in changes:
        location = change["artifactLocation"]
        data = reviewed_blob(root, receipt["revision"], location)
        uri = location["uri"]
        require(uri not in paths, "duplicate changed artifact")
        paths.add(uri)
        candidate = simulate_replacements(data, change["replacements"])
        fingerprints.append([uri, digest(data), digest(candidate)])
    require(git(root, "rev-parse", "HEAD") == receipt["revision"]
            and not git(root, "status", "--porcelain", "--untracked-files=all"),
            "checkout changed during review")
    binding = [receipt["project"], receipt["revision"], receipt["report_sha256"],
               rule, fingerprint, alternative, sorted(fingerprints)]
    return {**common, "state": "NATIVE_FIX_SIMULATED", "alternatives": len(fixes),
            "alternative": alternative, "changed_files": len(paths),
            "candidate_sha256": digest(json.dumps(binding, ensure_ascii=True,
                                                   separators=(",", ":")).encode())}


def export_baseline(before: Path, after: Path, output: Path, schema: Path) -> dict:
    """Emit a private, derived OASIS SARIF comparison, never a full scan/import."""
    validator = oasis_validator(schema)
    old, old_raw, old_keys, _ = read_snapshot(before)
    new, new_raw, new_keys, _ = read_snapshot(after)
    comparable(old, new)
    old_doc, new_doc = json.loads(old_raw), json.loads(new_raw)
    require(validator.is_valid(old_doc) and validator.is_valid(new_doc),
            "input not valid OASIS SARIF")

    def index(doc):
        return {(r["ruleId"], r["fingerprints"][FINGERPRINT]): r
                for r in doc["runs"][0]["results"]}

    def signature(result):
        # A line move alone is not a change. Compare message, level and fixes;
        # intentionally do not project snippets or the patches themselves.
        return digest(json.dumps([result["message"], result.get("level", "warning"),
                                  result.get("fixes", [])],
                                 sort_keys=True, ensure_ascii=True).encode())

    previous, current = index(old_doc), index(new_doc)
    counts = dict.fromkeys(("new", "unchanged", "updated", "absent"), 0)
    results = []
    for key in sorted(old_keys | new_keys):
        if key not in previous:
            state = "new"
        elif key not in current:
            state = "absent"
        else:
            state = "unchanged" if signature(previous[key]) == signature(current[key]) else "updated"
        counts[state] += 1
        source = current[key] if key in current else previous[key]
        results.append({
            "ruleId": key[0], "fingerprints": {FINGERPRINT: key[1]},
            "message": {"text": "Derived observation; consult the private source report."},
            "level": source.get("level", "warning"), "baselineState": state,
        })
    document = {
        "$schema": OASIS_SCHEMA_URI, "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "Nabla SARIF baseline", "version": "1"}},
            "results": results,
            "properties": {"nabla": {
                "profile": SCOPE, "scanner": "Opengrep", "scannerVersion": new["scanner_version"],
                "repository": new["project"], "rulesSha256": new["rules_sha256"],
                "beforeRevision": old["revision"], "afterRevision": new["revision"],
                "beforeReportSha256": old["report_sha256"], "afterReportSha256": new["report_sha256"],
                "closureAuthorized": False, "derivedOnly": True,
            }},
        }],
    }
    require(validator.is_valid(document), "output not valid OASIS SARIF")
    data = (json.dumps(document, sort_keys=True, ensure_ascii=True) + "\n").encode()
    require(len(data) <= MAX_REPORT, "baseline size invalid")
    private_directory(output.parent)
    require(output.is_absolute() and output.resolve() == output
            and not output.is_relative_to(before) and not output.is_relative_to(after),
            "new private output outside snapshots required")
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
    return {"state": "OBSERVED", **counts, "closure_authorized": False}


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
    validate = commands.add_parser("validate")
    validate.add_argument("snapshot", type=Path)
    validate.add_argument("--schema", type=Path, required=True)
    fix = commands.add_parser("inspect-fix")
    fix.add_argument("snapshot", type=Path)
    fix.add_argument("--root", type=Path, required=True)
    fix.add_argument("--schema", type=Path, required=True)
    fix.add_argument("--rule-id", required=True)
    fix.add_argument("--fingerprint", required=True)
    fix.add_argument("--alternative", type=int, default=0)
    baseline = commands.add_parser("baseline")
    baseline.add_argument("before", type=Path)
    baseline.add_argument("after", type=Path)
    baseline.add_argument("--schema", type=Path, required=True)
    baseline.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "scan":
            result = scan(args.root, args.output, args.rules, args.rules_sha256,
                          args.scanner, args.project)
        elif args.command == "validate":
            result = validate_snapshot(args.snapshot, args.schema)
        elif args.command == "inspect-fix":
            result = inspect_fix(args.snapshot, args.root, args.schema, args.rule_id,
                                 args.fingerprint, args.alternative)
        elif args.command == "baseline":
            result = export_baseline(args.before, args.after, args.output, args.schema)
        else:
            result = compare(args.before, args.after)
    except (ValueError, KeyError, TypeError, AttributeError, OSError,
            subprocess.SubprocessError, RecursionError):
        # Never echo uncontrolled SARIF, source paths, stderr or secret material.
        print('{"state":"INCOMPLETE","apply_authorized":false,"closure_authorized":false}', file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
