"""Private Opengrep SARIF pilot: scan snapshots and compare observed findings.

No network services, uploads, edits, LLM calls or vulnerability closure.
The caller supplies a reviewed installed scanner and local rules in a sandbox.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nabla_ops import private_io  # noqa: E402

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
PILOT_PROJECT = "AlbanAndrieu/fastapi-sample"
PILOT_ENTITY = "component:default/fastapi-sample"
PILOT_BRANCH = "master"
CATALOG = Path(__file__).resolve().parents[2] / "catalog/generated/entities.json"
# Avertissements Opengrep limités à un fichier (non analysable, ou une règle en erreur
# interne sur ce fichier, vu sur curl-eval en 2.1.0), pas un scan en échec.
PARSE_WARNINGS = frozenset({"Lexical error", "Syntax error", "Other syntax error",
                            "Internal matching error"})
# SARIF parser name and report-defined Test Type per official DefectDojo docs.
DOJO_PARSER = "SARIF"
DOJO_TEST_TYPE = "Opengrep (SARIF)"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strict_json(data: bytes):
    def unique(pairs):
        value = {}
        for key, item in pairs:
            require(key not in value, "duplicate JSON key")
            value[key] = item
        return value

    def reject_constant(_value):
        raise ValueError("non-JSON number")
    return json.loads(data, object_pairs_hook=unique, parse_constant=reject_constant)


def canonical_digest(value: object) -> str:
    return digest(json.dumps(value, sort_keys=True, ensure_ascii=True,
                             separators=(",", ":"), allow_nan=False).encode())


def private_directory(path: Path) -> None:
    require(path.is_absolute() and path.resolve() == path and path.is_dir()
            and path.stat().st_uid == os.geteuid() and not path.stat().st_mode & 0o077,
            "private canonical directory required")


def private_read(path: Path, limit: int) -> bytes:
    private_directory(path.parent)
    data = private_io.read_private_bytes(path, limit)
    require(bool(data), "report size invalid")
    return data


def parse_warnings(invocation: dict) -> int:
    """Fichiers non analysés en entier (gabarits Helm, erreur interne d'une règle).

    Seuls ces avertissements ne rendent pas le scan incomplet : ils sont comptés,
    jamais ignorés. Toute autre notification (timeout, règle invalide…) le bloque.
    """
    notes = invocation.get("toolExecutionNotifications") or []
    require(isinstance(notes, list) and all(
        isinstance(n, dict) and n.get("level") == "warning"
        and isinstance(n.get("descriptor"), dict) and n["descriptor"].get("id") in PARSE_WARNINGS
        for n in notes), "incomplete scan or scanner notification")
    return len(notes)


def sarif_snapshot(data: bytes) -> tuple[str, set[tuple[str, str]], int]:
    """Strict pilot profile, not an exhaustive OASIS schema validator."""
    document = strict_json(data)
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
            and not invocations[0].get("toolConfigurationNotifications"),
            "incomplete scan or scanner notification")
    require(parse_warnings(invocations[0]) >= 0, "incomplete scan or scanner notification")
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
            # Opengrep 2.x a retiré télémétrie et vérification de version, et leurs
            # options --metrics/--disable-version-check ; le cron l'isole du réseau.
            # Pas de --strict : il sort en 2 sur un simple fichier non analysable ;
            # sarif_snapshot refuse toute autre notification (parse_warnings).
            subprocess.run(
                [str(scanner), "scan", "--config", str(rule_copy), "--sarif",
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
    warnings = parse_warnings(strict_json(data)["runs"][0]["invocations"][0])
    return {"state": "OBSERVED", "findings": len(keys), "with_fix": with_fix,
            "parse_warnings": warnings, "closure_authorized": False}


def read_snapshot(folder: Path) -> tuple[dict, bytes, set[tuple[str, str]], int]:
    raw = private_read(folder / REPORT, MAX_REPORT)
    receipt = strict_json(private_read(folder / RECEIPT, 8192))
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
    require(validator.is_valid(strict_json(raw)), "input not valid OASIS SARIF")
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
    document = strict_json(raw)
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
    # Bind both native and absent fixes to the exact finding, not only the report.
    finding_sha256 = canonical_digest([project, rule, fingerprint])
    common = {"report_sha256": receipt["report_sha256"], "revision": receipt["revision"],
              "finding_sha256": finding_sha256,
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


def exact(value, fields, message):
    require(isinstance(value, dict) and set(value) == fields, message)


def positive_id(value):
    return type(value) is int and 0 < value <= 2147483647


def hex_value(value, length):
    return isinstance(value, str) and bool(re.fullmatch(r"[a-f0-9]{%d}" % length, value))


def load_catalog(path: Path) -> dict:
    # Reuse Compose's existing canonical V2 integrity and active-entity validation.
    spec = importlib.util.spec_from_file_location(
        "sast_catalog", Path(__file__).resolve().with_name("crypto-scan-evidence.py"))
    require(spec is not None and spec.loader is not None, "catalog validator unavailable")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.load_catalog(path)


def require_unique_parser_fingerprints(document: dict) -> None:
    """Only the qualified one-fingerprint-per-result parser profile."""
    results = document["runs"][0]["results"]
    fingerprints = [r["fingerprints"][FINGERPRINT] for r in results]
    require(len(set(fingerprints)) == len(fingerprints) and all(
        set(r["fingerprints"]) == {FINGERPRINT} and not r.get("partialFingerprints")
        for r in results), "ambiguous parser fingerprint")


def prepare_reimport(folder: Path, schema: Path, binding_path: Path,
                     observation_path: Path, *, catalog_path: Path = CATALOG,
                     now: datetime | None = None) -> dict:
    """Prepare a strictly private SARIF reimport preview, never a transport or approval.

    Controller receipts are declared evidence, not authenticated observations.
    A repeated/ambiguous attempt requires reconciliation, never automatic retry.
    """
    validator = oasis_validator(schema)
    receipt, raw, keys, _ = read_snapshot(folder)
    document = strict_json(raw)
    require(validator.is_valid(document), "input not valid OASIS SARIF")
    require_unique_parser_fingerprints(document)
    binding = strict_json(private_read(binding_path, 8192))
    exact(binding, {"schema_version", "project", "entityRef", "catalogRevision", "branch",
                    "scope", "rules_sha256", "scanner_version", "test_id", "engagement_id",
                    "product_id", "dojo_image_digest", "scan_type", "test_type"},
          "unexpected binding")
    require(type(binding["schema_version"]) is int and binding["schema_version"] == 1
            and binding["project"] == receipt["project"] == PILOT_PROJECT
            and binding["entityRef"] == PILOT_ENTITY and binding["branch"] == PILOT_BRANCH
            and binding["scope"] == receipt["scope"]
            and binding["rules_sha256"] == receipt["rules_sha256"]
            and binding["scanner_version"] == receipt["scanner_version"]
            and all(positive_id(binding[k]) for k in ("test_id", "engagement_id", "product_id"))
            and isinstance(binding["dojo_image_digest"], str)
            and bool(re.fullmatch(r"sha256:[a-f0-9]{64}", binding["dojo_image_digest"]))
            and binding["scan_type"] == DOJO_PARSER and binding["test_type"] == DOJO_TEST_TYPE,
            "project, scanner, scope or Test binding mismatch")
    catalog = load_catalog(catalog_path)
    require(binding["catalogRevision"] == catalog["revision"]
            and PILOT_ENTITY in catalog["active_refs"], "catalog drift or missing entity")
    binding_sha = canonical_digest(binding)

    observed = strict_json(private_read(observation_path, 8192))
    exact(observed, {"schema_version", "binding_sha256", "report_sha256", "revision",
                     "observed_at", "branch_head", "test_id", "engagement_id", "product_id",
                     "test_type", "dojo_image_digest", "parser_fixture_verified",
                     "fingerprint_dedup_verified", "coverage_reviewed",
                     "exclusive_writer_verified", "history_complete", "latest_import",
                     "matching_revision_imports"},
          "unexpected controller observation")
    require(type(observed["schema_version"]) is int and observed["schema_version"] == 1
            and observed["binding_sha256"] == binding_sha
            and observed["report_sha256"] == receipt["report_sha256"]
            and observed["revision"] == observed["branch_head"] == receipt["revision"]
            and all(type(observed[k]) is type(binding[k]) and observed[k] == binding[k]
                    for k in ("test_id", "engagement_id", "product_id", "test_type", "dojo_image_digest"))
            and all(observed[k] is True for k in (
                "parser_fixture_verified", "fingerprint_dedup_verified", "coverage_reviewed",
                "exclusive_writer_verified", "history_complete")),
            "unreconciled or incomplete controller observation")
    timestamp = datetime.fromisoformat(observed["observed_at"].replace("Z", "+00:00"))
    now = now or datetime.now(timezone.utc)
    require(timestamp.tzinfo is not None
            and timedelta(0) <= now - timestamp <= timedelta(minutes=15),
            "stale or future controller observation")

    common = {"schema_version": 1, "project": PILOT_PROJECT, "entityRef": PILOT_ENTITY,
              "catalogRevision": catalog["revision"], "branch": PILOT_BRANCH,
              "test_id": binding["test_id"], "engagement_id": binding["engagement_id"],
              "product_id": binding["product_id"], "binding_sha256": binding_sha,
              "revision": receipt["revision"], "report_sha256": receipt["report_sha256"],
              "sarif_schema_sha256": OASIS_SCHEMA_SHA256, "observed_findings": len(keys),
              "request_key": canonical_digest([binding_sha, receipt["revision"], receipt["report_sha256"]]),
              "runtime_verified": False, "import_authorized": False, "closure_authorized": False}
    def validate_import(item):
        exact(item, {"import_id", "state", "revision", "report_sha256"}, "invalid import observation")
        require(positive_id(item["import_id"]) and item["state"] in (
                    "PROCESSED", "PENDING", "FAILED", "UNKNOWN")
                and hex_value(item["revision"], 40) and hex_value(item["report_sha256"], 64),
                "invalid import observation")

    previous = observed["latest_import"]
    matches = observed["matching_revision_imports"]
    require(isinstance(matches, list) and len(matches) <= 100, "invalid import history")
    for item in matches:
        validate_import(item)
        require(item["revision"] == receipt["revision"], "invalid revision history")
    require(len({item["import_id"] for item in matches}) == len(matches), "duplicate import identity")
    if previous is not None:
        validate_import(previous)
        if previous["revision"] == receipt["revision"]:
            require(previous in matches, "latest import omitted from history")
        else:
            require(all(item["import_id"] != previous["import_id"] for item in matches),
                    "latest import conflicts with history")
    else:
        require(not matches, "history without latest import")
    if (previous is not None and previous["state"] != "PROCESSED") or any(
            item["state"] != "PROCESSED" for item in matches):
        return {**common, "state": "RECONCILE_REQUIRED"}
    if matches:
        return {**common, "state": (
            "ALREADY_OBSERVED_REVIEW_REQUIRED" if all(
                item["report_sha256"] == receipt["report_sha256"] for item in matches)
            else "CONFLICTING_SNAPSHOT_REVIEW_REQUIRED")}

    # This is intentionally a preview, NOT accepted by the existing import script.
    # No automatic context creation, no title/name lookup and no close-old-findings default.
    return {**common, "state": "PREPARED_NOT_RUN", "request_preview": {
        "method": "POST", "path": "/api/v2/reimport-scan/", "file": REPORT,
        "form": {"test": binding["test_id"], "scan_type": DOJO_PARSER,
                 "branch_tag": PILOT_BRANCH, "commit_hash": receipt["revision"],
                 "build_id": common["request_key"],
                 "minimum_severity": "Info", "active": True, "verified": False,
                 "background_import": False, "auto_create_context": False,
                 "close_old_findings": False, "do_not_reactivate": False},
    }}


def reconcile_reimport(plan_path: Path, response_path: Path, test_path: Path,
                       history_path: Path, *, selected_finding_id: int | None = None) -> dict:
    """Compare archived API evidence, never fetch a Test or retry a submission.

    Only the Test Import ID from the synchronous response is accepted, not
    the newest import of a Test. The private controller must authenticate
    and archive responses and verify the submitted bytes independently.
    """
    plan = strict_json(private_read(plan_path, 8192))
    exact(plan, {"schema_version", "project", "entityRef", "catalogRevision", "branch",
                 "test_id", "engagement_id", "product_id", "binding_sha256", "revision",
                 "report_sha256", "sarif_schema_sha256", "observed_findings", "request_key",
                 "runtime_verified", "import_authorized", "closure_authorized", "state",
                 "request_preview"}, "invalid prepared plan")
    require(type(plan["schema_version"]) is int and plan["schema_version"] == 1
            and plan["state"] == "PREPARED_NOT_RUN" and plan["project"] == PILOT_PROJECT
            and plan["entityRef"] == PILOT_ENTITY and plan["branch"] == PILOT_BRANCH
            and isinstance(plan["catalogRevision"], str)
            and bool(re.fullmatch(r"sha256:[a-f0-9]{64}", plan["catalogRevision"]))
            and all(positive_id(plan[k]) for k in ("test_id", "engagement_id", "product_id"))
            and hex_value(plan["binding_sha256"], 64) and hex_value(plan["revision"], 40)
            and hex_value(plan["report_sha256"], 64)
            and plan["sarif_schema_sha256"] == OASIS_SCHEMA_SHA256
            and type(plan["observed_findings"]) is int and plan["observed_findings"] >= 0
            and all(plan[k] is False for k in ("runtime_verified", "import_authorized", "closure_authorized"))
            and plan["request_key"] == canonical_digest(
                [plan["binding_sha256"], plan["revision"], plan["report_sha256"]]),
            "unreconciled plan")
    expected = {"method": "POST", "path": "/api/v2/reimport-scan/", "file": REPORT,
                "form": {"test": plan["test_id"], "scan_type": DOJO_PARSER, "branch_tag": PILOT_BRANCH,
                         "commit_hash": plan["revision"], "build_id": plan["request_key"],
                         "minimum_severity": "Info", "active": True, "verified": False,
                         "background_import": False, "auto_create_context": False,
                         "close_old_findings": False, "do_not_reactivate": False}}
    require(canonical_digest(plan["request_preview"]) == canonical_digest(expected),
            "unexpected request preview")

    common = {"model": "nabla-sast-reimport-v1", "project": PILOT_PROJECT,
              "entityRef": PILOT_ENTITY, "catalogRevision": plan["catalogRevision"],
              "revision": plan["revision"], "report_sha256": plan["report_sha256"],
              "request_key": plan["request_key"], "test_id": plan["test_id"],
              "import_id": None, "action_counts": None, "runtime_verified": False,
              "provenance_verified": False, "closure_authorized": False, "retry_authorized": False}
    response = strict_json(private_read(response_path, 1024 * 1024))
    require(isinstance(response, dict) and all(type(response.get(k)) is int
                and response[k] == plan[k] for k in ("test_id", "engagement_id", "product_id")),
            "import response context mismatch")
    if response.get("background_import") is not False:
        return {**common, "state": "RECONCILE_REQUIRED"}
    import_id = response.get("test_import_id")
    if not positive_id(import_id) or response.get("deduplication_complete") is not True:
        return {**common, "state": "RECONCILE_REQUIRED"}
    common["import_id"] = import_id
    test = strict_json(private_read(test_path, 1024 * 1024))
    require(isinstance(test, dict) and type(test.get("id")) is int
            and test["id"] == plan["test_id"] and type(test.get("engagement")) is int
            and test["engagement"] == plan["engagement_id"], "Test identity mismatch")
    if test.get("status") != "Processed" or test.get("processing") is not False:
        return {**common, "state": "RECONCILE_REQUIRED"}
    history = strict_json(private_read(history_path, 20 * 1024 * 1024))
    require(isinstance(history, dict) and type(history.get("id")) is int
            and history["id"] == import_id and type(history.get("test")) is int
            and history["test"] == plan["test_id"]
            and history.get("type") == "reimport"
            and history.get("commit_hash") == plan["revision"]
            and history.get("branch_tag") == PILOT_BRANCH
            and history.get("build_id") == plan["request_key"], "import history mismatch")
    actions = history.get("test_import_finding_action_set")
    require(isinstance(actions, list) and len(actions) <= 10000, "missing or excessive action history")
    names = {"N": "new", "C": "closed", "R": "reactivated", "U": "untouched"}
    counts = dict.fromkeys(names.values(), 0)
    seen = set()
    for item in actions:
        require(isinstance(item, dict) and positive_id(item.get("finding"))
                and isinstance(item.get("action"), str) and item["action"] in names
                and item["finding"] not in seen, "malformed or duplicate finding action")
        seen.add(item["finding"])
        counts[names[item["action"]]] += 1
    settings = history.get("import_settings")
    require(isinstance(settings, dict), "import settings missing")
    if settings.get("close_old_findings") is not False or counts["closed"]:
        return {**common, "state": "POLICY_VIOLATION_REVIEW_REQUIRED", "action_counts": counts}
    if selected_finding_id is not None:
        require(positive_id(selected_finding_id) and selected_finding_id in seen,
                "finding absent from exact import history")
    return {**common, "state": "PROCESSED_OBSERVED_UNVERIFIED", "action_counts": counts}


def finding_mapping(receipt: dict, keys: set[tuple[str, str]], finding: dict,
                    reconciled: dict, finding_id: int) -> dict:
    """Construct the existing OpenClaw mapping from independently archived data."""
    require(reconciled["state"] == "PROCESSED_OBSERVED_UNVERIFIED"
            and positive_id(reconciled["import_id"])
            and receipt["project"] == reconciled["project"] == PILOT_PROJECT
            and receipt["revision"] == reconciled["revision"]
            and receipt["report_sha256"] == reconciled["report_sha256"],
            "unreconciled snapshot or import")
    require(isinstance(finding, dict) and positive_id(finding_id)
            and type(finding.get("id")) is int and finding["id"] == finding_id
            and type(finding.get("test")) is int and finding["test"] == reconciled["test_id"]
            and all(finding.get(k) is True for k in ("active", "verified", "static_finding"))
            and all(finding.get(k) is False for k in (
                "false_p", "duplicate", "out_of_scope", "risk_accepted", "is_mitigated")),
            "finding not eligible for remediation")
    fingerprint = finding.get("unique_id_from_tool")
    require(isinstance(fingerprint, str), "native fingerprint missing")
    matches = [(rule, fp) for rule, fp in keys if fp == fingerprint]
    require(len(matches) == 1, "native fingerprint not unique in report")
    rule, fp = matches[0]
    return {"finding_id": finding_id, "project": receipt["project"],
            "revision": receipt["revision"], "report_sha256": receipt["report_sha256"],
            "rule_id": rule, "fingerprint": fp}


def prepare_finding_mapping(folder: Path, schema: Path, plan_path: Path,
                            response_path: Path, test_path: Path, history_path: Path,
                            finding_path: Path, finding_id: int, output: Path) -> dict:
    """Offline evidence consistency only; no authenticated transport or permission."""
    validator = oasis_validator(schema)
    receipt, raw, keys, _ = read_snapshot(folder)
    document = strict_json(raw)
    require(validator.is_valid(document), "input not valid OASIS SARIF")
    require_unique_parser_fingerprints(document)
    finding = strict_json(private_read(finding_path, 1024 * 1024))
    reconciled = reconcile_reimport(plan_path, response_path, test_path, history_path,
                                    selected_finding_id=finding_id)
    mapping = finding_mapping(receipt, keys, finding, reconciled, finding_id)
    private_directory(output.parent)
    require(output.is_absolute() and output.resolve() == output
            and not output.is_relative_to(folder), "mapping must be outside snapshot")
    data = (json.dumps(mapping, sort_keys=True, ensure_ascii=True) + "\n").encode()
    private_io.write_private_bytes(output, data, 8192)
    return {"state": "MAPPING_OBSERVED_UNVERIFIED", "finding_id": finding_id,
            "finding_sha256": canonical_digest([mapping["project"], mapping["rule_id"],
                                                mapping["fingerprint"]]),
            "mapping_sha256": digest(data), "runtime_verified": False,
            "provenance_verified": False, "start_authorized": False,
            "publication_authorized": False, "closure_authorized": False}


def export_baseline(before: Path, after: Path, output: Path, schema: Path) -> dict:
    """Emit a private, derived OASIS SARIF comparison, never a full scan/import."""
    validator = oasis_validator(schema)
    old, old_raw, old_keys, _ = read_snapshot(before)
    new, new_raw, new_keys, _ = read_snapshot(after)
    comparable(old, new)
    old_doc, new_doc = strict_json(old_raw), strict_json(new_raw)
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
    private_io.write_private_bytes(output, data, MAX_REPORT)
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
    reimport = commands.add_parser("prepare-reimport")
    reimport.add_argument("snapshot", type=Path)
    reimport.add_argument("--schema", type=Path, required=True)
    reimport.add_argument("--binding", type=Path, required=True)
    reimport.add_argument("--observation", type=Path, required=True)
    reconcile = commands.add_parser("reconcile-reimport")
    reconcile.add_argument("--plan", type=Path, required=True)
    reconcile.add_argument("--response", type=Path, required=True)
    reconcile.add_argument("--test", type=Path, required=True)
    reconcile.add_argument("--history", type=Path, required=True)
    mapping = commands.add_parser("prepare-finding-mapping")
    mapping.add_argument("snapshot", type=Path)
    mapping.add_argument("--schema", type=Path, required=True)
    for name in ("plan", "response", "test", "history", "finding", "output"):
        mapping.add_argument("--" + name, type=Path, required=True)
    mapping.add_argument("--finding-id", type=int, required=True)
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
        elif args.command == "prepare-reimport":
            result = prepare_reimport(args.snapshot, args.schema, args.binding, args.observation)
        elif args.command == "reconcile-reimport":
            result = reconcile_reimport(args.plan, args.response, args.test, args.history)
        elif args.command == "prepare-finding-mapping":
            result = prepare_finding_mapping(args.snapshot, args.schema, args.plan, args.response,
                                             args.test, args.history, args.finding, args.finding_id,
                                             args.output)
        elif args.command == "baseline":
            result = export_baseline(args.before, args.after, args.output, args.schema)
        else:
            result = compare(args.before, args.after)
    except (ValueError, KeyError, TypeError, AttributeError, OSError,
            subprocess.SubprocessError, RecursionError):
        # Never echo uncontrolled SARIF, source paths, stderr or secret material.
        print('{"state":"INCOMPLETE","apply_authorized":false,"import_authorized":false,"closure_authorized":false}', file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
