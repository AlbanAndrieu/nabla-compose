#!/usr/bin/env python3
"""Read-only by default: verify a USD budget dedicated to OpenWebUI site-support.

The OpenWebUI v0.11 account site-support@albandrieu.com sends
X-OpenWebUI-User-Email; LiteLLM config maps it to customer/end_user.
Apply creates a missing customer or sets the budget of one that has none,
never overwrites an existing budget,
then registers the policy's missing guardrails (OpenAI moderation, then a
gpt-4.1-mini judge, that the Open WebUI site-support model requests per call;
never default-on) and updates a registered one whose settings drifted.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
import urllib.parse

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "config/litellm/site-support-budget.json"
CONFIG = ROOT / "apps/litellm/config.yaml"
WEBUI = ROOT / "apps/openwebui/compose.yml"
LIB_PATH = Path(__file__).with_name("provision-openclaw-litellm-keys.py")
spec = importlib.util.spec_from_file_location("site_support_litellm_lib", LIB_PATH)
lib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lib)


def policy_check() -> dict:
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    litellm = CONFIG.read_text(encoding="utf-8")
    openwebui = WEBUI.read_text(encoding="utf-8")
    if "ENABLE_FORWARD_USER_INFO_HEADERS=true" not in openwebui:
        raise ValueError("OpenWebUI identity forwarding disabled")
    if ("header_name: X-OpenWebUI-User-Email" not in litellm
            or "litellm_user_role: customer" not in litellm):
        raise ValueError("LiteLLM customer identity mapping absent")
    if not (policy["endUserId"] == "site-support@albandrieu.com"
            and policy["budgetUsd"] > 0
            and policy["budgetUsd"] <= 3
            and policy["duration"] == "30d"):
        raise ValueError("Unexpected site-support budget policy")
    if any(g["litellm_params"].get("default_on") is not False for g in policy.get("guardrails", [])):
        raise ValueError("site-support guardrails must not be default-on")
    return policy


def guardrail_drift(master: str, policy: dict) -> tuple[list[dict], list[tuple[str, dict]]] | None:
    """(missing, stale) policy guardrails; None when the list is unreadable.

    The v2 list is used because v1 /guardrails/list stopped returning database
    guardrails on LiteLLM 1.111 (05/12). Stale means a policy setting differs;
    the stored API key is not compared since LiteLLM may resolve or mask it.
    """
    status, payload = lib.request("/v2/guardrails/list", master)
    if status != 200 or not isinstance(payload, dict):
        return None
    known = {g.get("guardrail_name"): g for g in payload.get("guardrails") or []}
    missing, stale = [], []
    for guard in policy.get("guardrails", []):
        current = known.get(guard["guardrail_name"])
        if current is None:
            missing.append(guard)
            continue
        params = current.get("litellm_params") or {}
        if any(params.get(k) != v for k, v in guard["litellm_params"].items() if k != "api_key"):
            stale.append((current.get("guardrail_id"), guard))
    return missing, stale


def query(master: str, end_user_id: str) -> tuple[int, object]:
    return lib.request("/customer/info?" + urllib.parse.urlencode(
        {"end_user_id": end_user_id}), master)


def matches(payload: object, policy: dict) -> bool:
    if not isinstance(payload, dict):
        return False
    info = payload.get("info", payload)
    if not isinstance(info, dict):
        return False
    # LiteLLM 1.111 keeps a customer's budget in litellm_budget_table, not at the top level.
    budget = info.get("litellm_budget_table") or info
    return (info.get("end_user_id", info.get("user_id")) == policy["endUserId"]
            and budget.get("max_budget") == policy["budgetUsd"]
            and budget.get("budget_duration") == policy["duration"])


def budgetless(payload: object) -> bool:
    """An existing customer without any budget: setting one overwrites nothing."""
    info = payload.get("info", payload) if isinstance(payload, dict) else None
    if not isinstance(info, dict):
        return False
    budget = info.get("litellm_budget_table") or {}
    return info.get("max_budget") is None and budget.get("max_budget") is None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="offline code policy only")
    parser.add_argument("--apply", action="store_true", help="create a missing budget")
    args = parser.parse_args(argv)
    policy = policy_check()
    if args.check:
        print("site_support_budget=CODED; amount_usd=3; duration=30d; runtime=NOT_VERIFIED")
        return 0
    master = (lib.container_environment() or {}).get("LITELLM_MASTER_KEY")
    if not master:
        print("site_support_budget=UNVERIFIED; reason=master_unavailable")
        return 2
    drift = guardrail_drift(master, policy)
    if args.apply and drift and (drift[0] or drift[1]):
        for guard in drift[0]:
            lib.request("/guardrails", master, {"guardrail": guard})
        for guardrail_id, guard in drift[1]:
            lib.request("/guardrails/" + urllib.parse.quote(str(guardrail_id), safe=""), master, {"guardrail": guard}, method="PUT")
        drift = guardrail_drift(master, policy)
    missing = None if drift is None else drift[0] + [guard for _, guard in drift[1]]
    print("site_support_guardrails=" + ("UNVERIFIED" if drift is None else "MISSING" if drift[0] else "STALE" if drift[1] else "VERIFIED"))
    status, record = query(master, policy["endUserId"])
    if status == 200 and args.apply and budgetless(record):
        # 05/12: the customer existed with no budget, so the 3 USD cap was never enforced.
        # LiteLLM 1.111 keeps it in a budget object linked by budget_id (/customer/update
        # rejects budget_duration); an existing object of that id is reused, never changed.
        budget_id = "site-support-%susd-%s" % (policy["budgetUsd"], policy["duration"])
        lib.request("/budget/new", master, {"budget_id": budget_id, "max_budget": policy["budgetUsd"],
                                            "budget_duration": policy["duration"]})
        lib.request("/customer/update", master, {"user_id": policy["endUserId"], "budget_id": budget_id})
        status, record = query(master, policy["endUserId"])
    if status == 200:
        valid = matches(record, policy) and missing == []
        print("site_support_budget=" + ("VERIFIED" if matches(record, policy) else "MISMATCH"))
        return 0 if valid else 2
    if status != 404 or not args.apply:
        print("site_support_budget=" + ("MISSING" if status == 404 else "UNVERIFIED"))
        return 2
    created, _ = lib.request("/customer/new", master, {
        "end_user_id": policy["endUserId"],
        "max_budget": policy["budgetUsd"],
        "budget_duration": policy["duration"],
    })
    if created not in (200, 201):
        print("site_support_budget=CREATE_FAILED")
        return 2
    status, record = query(master, policy["endUserId"])
    valid = status == 200 and matches(record, policy)
    print("site_support_budget=" + ("VERIFIED" if valid else "UNVERIFIED"))
    return 0 if valid else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError) as exc:
        print("site_support_budget=INVALID_POLICY; " + type(exc).__name__)
        sys.exit(2)
