#!/usr/bin/env python3
"""Register the per-application LiteLLM virtual keys of config/litellm/app-keys.json.

Run with sudo on TrueNAS from the canonical checkout. Each value is read from the
consumer's runtime file, so its Vaultwarden item stays the only source; LiteLLM
stores the key once. Default is a read-only plan; --apply registers only the keys
LiteLLM answers 404 for and never regenerates one. --apply also widens the scope of
an existing key to the declared models when it lacks some (a renamed route,
05/12 qwen -> bonsai). It never removes a model: undeclared live models are kept
and reported as `_model_scope_extra`, unless --prune (with --apply) narrows the key
to exactly the declared models. Never prints credentials.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config/litellm/app-keys.json"
_spec = importlib.util.spec_from_file_location(
    "openclaw_litellm_keys", Path(__file__).with_name("provision-openclaw-litellm-keys.py"))
lib = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lib)


def runtime_value(path, variable):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    value = None
    for line in text.splitlines():
        name, separator, raw = line.strip().partition("=")
        if separator and name == variable:
            value = lib.dotenv_value(raw)
    return value or None


def register(spec, master, apply, prune=False):
    label = spec["alias"].replace("-", "_")
    value = runtime_value(spec["runtimeFile"], spec["variable"])
    if not value:
        print(label + "_value=missing_in_runtime_file")
        return 2
    if value == master:
        print(label + "_credential_separation=failed")
        return 2
    key_id = hashlib.sha256(value.encode("utf-8")).hexdigest()
    status, payload = lib.request("/key/info?key=" + key_id, master)
    info = payload.get("info") if isinstance(payload, dict) else None
    if status == 200 and isinstance(info, dict):
        current = set(info.get("models") or [])
        print(label + "_presence=existing")
        if current == set(spec["models"]):
            print(label + "_model_scope=verified")
            return 0
        extra = sorted(current - set(spec["models"]))
        if extra:  # model names only; the owner decides whether to drop them
            print(label + "_model_scope_extra=" + ",".join(extra))
        if apply and prune and extra:  # owner-approved narrowing to exactly the declared models
            code, _ = lib.request("/key/update", master, {"key": key_id, "models": spec["models"]})
            print(label + "_model_scope_pruned_http=" + str(code or "unavailable"))
            return 0 if code == 200 else 2
        if not (apply and set(spec["models"]) - current):
            print(label + "_model_scope=" + ("widen_planned" if set(spec["models"]) - current else "mismatch"))
            return 2
        code, _ = lib.request("/key/update", master, {"key": key_id, "models": spec["models"] + extra})
        print(label + "_model_scope_widened_http=" + str(code or "unavailable"))
        return 0 if code == 200 else 2
    if status != 404:
        print(label + "_presence=unverified")
        return 2
    print(label + "_presence=missing")
    if not apply:
        print(label + "_registration=planned")
        return 0
    code, _ = lib.request("/key/generate", master, {
        "key": value,
        "key_alias": spec["alias"],
        "models": spec["models"],
        "max_budget": spec["maxBudgetUsd"],
        "budget_duration": spec["budgetDuration"],
        "metadata": {"managed_by": "nabla-compose", "purpose": spec["alias"]},
    })
    print(label + "_registration_http=" + str(code or "unavailable"))
    return 0 if code in (200, 201) else 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--alias", help="only this alias")
    parser.add_argument("--prune", action="store_true",
                        help="with --apply, also drop undeclared models (owner decision, e.g. retired routes)")
    args = parser.parse_args(argv)
    specs = [spec for spec in json.loads(CONFIG.read_text(encoding="utf-8"))["keys"]
             if args.alias in (None, spec["alias"])]
    if not specs:
        print("app_keys=none_selected")
        return 2
    master = (lib.container_environment() or {}).get("LITELLM_MASTER_KEY")
    if not master:
        print("litellm_master_key=unavailable")
        return 2
    return max(register(spec, master, args.apply, args.prune) for spec in specs)


if __name__ == "__main__":
    sys.exit(main())
