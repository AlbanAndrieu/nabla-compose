"""Shared SARIF run identity and structural checks; full schema validation is separate."""
from __future__ import annotations

import re

_NUCLEI_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
_NUCLEI_RULE_ID = re.compile(r"[A-Za-z0-9_.-]{1,128}")
_NUCLEI_MAX_ITEMS = 1000
# Noms qui n'ont rien à faire dans un identifiant de gabarit : fuite d'hôte probable.
_NUCLEI_FORBIDDEN_IN_ID = ("bababou", "albandrieu")


def validate_runs(document: object, tool: str) -> None:
    if not isinstance(document, dict) or document.get("version") != "2.1.0":
        raise ValueError("invalid SARIF version")
    runs = document.get("runs")
    if not isinstance(runs, list) or not runs:
        raise ValueError("missing SARIF runs")
    for run in runs:
        if not isinstance(run, dict):
            raise ValueError("invalid SARIF run")
        component = run.get("tool")
        driver = component.get("driver") if isinstance(component, dict) else None
        if not isinstance(driver, dict) or driver.get("name") != tool:
            raise ValueError("unexpected SARIF tool")
        results = run.get("results")
        if not isinstance(results, list) or any(not isinstance(item, dict) for item in results):
            raise ValueError("missing or malformed SARIF results")
        if "invocations" in run:
            invocations = run["invocations"]
            if not isinstance(invocations, list) or not invocations or any(
                not isinstance(item, dict) or item.get("executionSuccessful") is not True
                for item in invocations
            ):
                raise ValueError("incomplete SARIF invocation")


def minimize_nuclei(document: object, hosts) -> dict | None:
    """Reconstruit le SARIF Nuclei assaini de Bababou, ou lève ValueError.

    Le producteur (`nuclei-safe-report.mjs`) ne publie que l'identifiant du
    gabarit, un niveau et un titre dérivé de l'identifiant. Toute autre clé
    (emplacement, URL, preuve HTTP, jeton) est refusée, jamais ignorée en
    silence. Retourne None quand il n'y a aucun résultat à importer.
    """
    if not isinstance(document, dict) or set(document) != {"version", "$schema", "runs"}:
        raise ValueError("unexpected SARIF envelope")
    if document["version"] != "2.1.0" or document["$schema"] != _NUCLEI_SCHEMA:
        raise ValueError("unexpected SARIF version or schema")
    runs = document["runs"]
    if (not isinstance(runs, list) or len(runs) != 1 or not isinstance(runs[0], dict)
            or set(runs[0]) != {"tool", "results"}):
        raise ValueError("expected exactly one minimal SARIF run")
    tool = runs[0]["tool"]
    driver = tool.get("driver") if isinstance(tool, dict) and set(tool) == {"driver"} else None
    if (not isinstance(driver, dict) or set(driver) != {"name", "rules"}
            or driver["name"] != "Nuclei"):
        raise ValueError("unexpected SARIF tool")
    raw_rules, raw_results = driver["rules"], runs[0]["results"]
    if (not isinstance(raw_rules, list) or not isinstance(raw_results, list)
            or len(raw_rules) > _NUCLEI_MAX_ITEMS or len(raw_results) > _NUCLEI_MAX_ITEMS):
        raise ValueError("invalid or oversized SARIF lists")
    forbidden = tuple(str(host).lower() for host in hosts) + _NUCLEI_FORBIDDEN_IN_ID

    rules, known = [], set()
    for rule in raw_rules:
        if not isinstance(rule, dict) or set(rule) != {"id", "shortDescription"}:
            raise ValueError("unexpected SARIF rule fields")
        ident = rule["id"]
        if not isinstance(ident, str) or not _NUCLEI_RULE_ID.fullmatch(ident):
            raise ValueError("invalid SARIF rule identity")
        # Un identifiant ne doit ni nommer un hôte ni ressembler à un jeton.
        if any(name in ident.lower() for name in forbidden) or re.search(r"[A-Za-z0-9]{32,}", ident):
            raise ValueError("SARIF rule identity looks like a host or a secret")
        title = f"Nuclei template {ident}"
        short = rule["shortDescription"]
        if not isinstance(short, dict) or set(short) != {"text"} or short["text"] != title:
            raise ValueError("unexpected SARIF rule description")
        if ident in known:
            raise ValueError("duplicate SARIF rule")
        known.add(ident)
        rules.append({"id": ident, "shortDescription": {"text": title}})

    results = []
    for item in raw_results:
        if not isinstance(item, dict) or set(item) != {"ruleId", "level", "message"}:
            raise ValueError("unexpected SARIF result fields")
        ident = item["ruleId"]
        if not isinstance(ident, str) or ident not in known or item["level"] not in {"error", "warning"}:
            raise ValueError("unknown SARIF rule or level")
        message = item["message"]
        if (not isinstance(message, dict) or set(message) != {"text"}
                or message["text"] != f"Nuclei template {ident}"):
            raise ValueError("unexpected SARIF message")
        results.append({"ruleId": ident, "level": item["level"],
                        "message": {"text": message["text"]}})
    if not results:
        return None
    return {"version": "2.1.0", "$schema": _NUCLEI_SCHEMA,
            "runs": [{"tool": {"driver": {"name": "Nuclei", "rules": rules}}, "results": results}]}
