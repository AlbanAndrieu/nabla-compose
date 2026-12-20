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


_OPENGREP_RULE_ID = re.compile(r"[A-Za-z0-9_.-]{1,256}")
# Chemin relatif au dépôt : ni schéma (pas de « : »), ni racine, ni remontée.
_OPENGREP_URI = re.compile(r"[A-Za-z0-9_.@+-][A-Za-z0-9_.@+/-]{0,299}")
_OPENGREP_MAX_RESULTS = 5000


def _opengrep_uri(uri: object) -> str:
    if (not isinstance(uri, str) or not _OPENGREP_URI.fullmatch(uri)
            or any(part in {"", ".", "..", ".git"} for part in uri.split("/"))):
        raise ValueError("SARIF location must be a relative repository path")
    return uri


def validate_opengrep_minimal(document: object) -> int:
    """SARIF OpenGrep importable : chemin relatif, ligne, ruleId, message de règle.

    Toute autre clé (snippet, fixes, codeFlows, properties, uriBaseId, empreintes)
    est refusée, jamais ignorée. Retourne le nombre de résultats (au moins un).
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
    if (not isinstance(driver, dict) or set(driver) != {"name", "semanticVersion", "rules"}
            or driver["name"] != "Opengrep" or not isinstance(driver["semanticVersion"], str)
            or not re.fullmatch(r"[0-9A-Za-z.+-]{1,40}", driver["semanticVersion"])):
        raise ValueError("unexpected SARIF tool")
    rules, results = driver["rules"], runs[0]["results"]
    if (not isinstance(rules, list) or not isinstance(results, list) or not results
            or len(rules) > _OPENGREP_MAX_RESULTS or len(results) > _OPENGREP_MAX_RESULTS):
        raise ValueError("invalid, empty or oversized SARIF lists")
    messages = {}
    for rule in rules:
        if (not isinstance(rule, dict) or set(rule) != {"id", "shortDescription"}
                or not isinstance(rule["id"], str) or not _OPENGREP_RULE_ID.fullmatch(rule["id"])
                or not isinstance(rule["shortDescription"], dict) or set(rule["shortDescription"]) != {"text"}
                or not isinstance(rule["shortDescription"]["text"], str)
                or not 0 < len(rule["shortDescription"]["text"]) <= 2000 or rule["id"] in messages):
            raise ValueError("unexpected SARIF rule fields")
        messages[rule["id"]] = rule["shortDescription"]["text"]
    for item in results:
        if not isinstance(item, dict) or set(item) != {"ruleId", "level", "message", "locations"}:
            raise ValueError("unexpected SARIF result fields")
        if item["ruleId"] not in messages or item["level"] != "error":
            raise ValueError("unknown SARIF rule or level")
        if item["message"] != {"text": messages[item["ruleId"]]}:
            raise ValueError("SARIF message must be the rule message")
        locations = item["locations"]
        if not isinstance(locations, list) or len(locations) != 1 or not isinstance(locations[0], dict) \
                or set(locations[0]) != {"physicalLocation"}:
            raise ValueError("unexpected SARIF location")
        physical = locations[0]["physicalLocation"]
        if (not isinstance(physical, dict) or set(physical) != {"artifactLocation", "region"}
                or not isinstance(physical["artifactLocation"], dict)
                or set(physical["artifactLocation"]) != {"uri"}
                or not isinstance(physical["region"], dict) or set(physical["region"]) != {"startLine"}
                or type(physical["region"]["startLine"]) is not int or physical["region"]["startLine"] < 1):
            raise ValueError("SARIF location carries more than a path and a line")
        _opengrep_uri(physical["artifactLocation"]["uri"])
    return len(results)


def minimize_opengrep(document: object) -> dict | None:
    """Réduit un SARIF OpenGrep brut au profil importable, ou None sans finding `error`.

    Le niveau vient du résultat, sinon de la règle (`defaultConfiguration`),
    sinon `warning` (défaut SARIF). Le message est celui de la règle, jamais
    celui du résultat, qui peut interpoler du code.
    """
    validate_runs(document, "Opengrep")
    run = document["runs"][0]
    driver = run["tool"]["driver"]
    rules = {}
    for rule in driver.get("rules") or []:
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str):
            raise ValueError("invalid SARIF rule")
        level = (rule.get("defaultConfiguration") or {}).get("level", "warning")
        text = (rule.get("fullDescription") or rule.get("shortDescription") or {}).get("text")
        rules[rule["id"]] = (level, text)
    kept = set()
    for item in run["results"]:
        ident = item.get("ruleId")
        if ident not in rules:
            raise ValueError("SARIF result references an unknown rule")
        if item.get("level", rules[ident][0]) != "error":
            continue
        location = (item.get("locations") or [{}])[0].get("physicalLocation") or {}
        uri = _opengrep_uri((location.get("artifactLocation") or {}).get("uri"))
        line = (location.get("region") or {}).get("startLine")
        if type(line) is not int or line < 1:
            raise ValueError("SARIF result without a start line")
        kept.add((uri, line, ident))
    if not kept:
        return None
    used = sorted({ident for _, _, ident in kept})
    minimal = {"version": "2.1.0", "$schema": _NUCLEI_SCHEMA, "runs": [{
        "tool": {"driver": {"name": "Opengrep", "semanticVersion": str(driver.get("semanticVersion")),
                            "rules": [{"id": i, "shortDescription": {"text": rules[i][1]}} for i in used]}},
        "results": [{"ruleId": ident, "level": "error", "message": {"text": rules[ident][1]},
                     "locations": [{"physicalLocation": {"artifactLocation": {"uri": uri},
                                                         "region": {"startLine": line}}}]}
                    for uri, line, ident in sorted(kept)],
    }]}
    validate_opengrep_minimal(minimal)  # auto-contrôle : le profil produit est celui qu'on importe
    return minimal
