#!/usr/bin/env python3
"""Provision the AISEC-02/03 synthetic evaluation keys (fastapi-sample#489).

Run on the operator workstation with Vaultwarden unlocked (BW_SESSION) and the
TrueNAS SSH ControlMaster open. Dry-run by default; key values are never printed.

Unpaid keys of config/litellm/model-eval-policy.example.json by default;
--paid adds the budgeted GPT/Claude keys (owner approval of their caps, 05/12).
--policy selects another workstation key policy with the same layout, e.g.
config/litellm/workstation-ide-keys.json (OpenCode); its "vaultItem" names the
Vaultwarden item.

--apply, stopping at the first failure:
0. register the policy's evaluation-only aliases (``evalModels``: base models of
   the derived candidates) and guardrails (``evalGuardrails``: GPT-4.1
   llm_as_a_judge on request and response, never default-on, requested per call
   by the runner) in the LiteLLM database when absent, never in the production
   config.yaml;
1. inside the TrueNAS LiteLLM container (its own master key), find or create the
   ``model-eval-synthetic`` team and generate each missing key from its policy
   proposal (one model, no expiry, RPM/TPM caps, one parallel request);
2. store the keys as hidden fields of the ``nabla/workstation/model-eval`` item,
   outside any runtime manifest: only the workstation runner reads them;
3. remove the expiry of keys created earlier with one, found by key alias
   (owner decision 05/12: evaluation keys do not expire);
4. widen an existing key to the models its proposal declares (20/12: the IDE
   group gained gpt-6-astra). Never removes a model; a key with an empty
   scope (all models) is left alone.
Fields already present are kept: rerunning never rotates them.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from render_from_bitwarden import BitwardenClient, SecretsError, load_manifest  # noqa: E402

POLICY = HERE.parent.parent / "config" / "litellm" / "model-eval-policy.example.json"
ITEM = "nabla/workstation/model-eval"
# Runs inside the LiteLLM container after a `SPEC = <json>` line; prints only
# a JSON object of the generated keys.
KEYGEN = """
import json, os, urllib.request
spec = json.loads(SPEC)
def api(path, body=None):
    req = urllib.request.Request("http://127.0.0.1:4000" + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + os.environ["LITELLM_MASTER_KEY"],
                 "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))
teams = [t for t in api("/team/list") if t.get("team_alias") == spec["team"]]
if len(teams) > 1:
    raise SystemExit("several teams share the evaluation alias")
team = teams[0]["team_id"] if teams else api("/team/new", {"team_alias": spec["team"]})["team_id"]
print(json.dumps({env: api("/key/generate", {**body, "team_id": team})["key"]
                  for env, body in spec["keys"].items()}))
"""
# Same container, after a `SPEC = <json list of model entries>` line: adds the
# missing aliases through /model/new and prints how many were added.
REGISTER = """
import json, os, urllib.request
def api(path, body=None):
    req = urllib.request.Request("http://127.0.0.1:4000" + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + os.environ["LITELLM_MASTER_KEY"],
                 "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))
known = {entry["model_name"] for entry in api("/model/info")["data"]}
added = 0
for entry in json.loads(SPEC):
    if entry["model_name"] not in known:
        api("/model/new", entry)
        added += 1
print(added)
"""
# Same container, after a `SPEC = <json list of guardrail entries>` line: creates
# the missing guardrails through /guardrails (never default-on) and prints how many.
REGISTER_GUARDRAILS = """
import json, os, urllib.request
def api(path, body=None):
    req = urllib.request.Request("http://127.0.0.1:4000" + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + os.environ["LITELLM_MASTER_KEY"],
                 "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))
# v1 /guardrails/list stopped listing database guardrails (main-stable, 05/12): POST then 500s.
known = {entry.get("guardrail_name") for entry in api("/v2/guardrails/list")["guardrails"]}
added = 0
for entry in json.loads(SPEC):
    if entry["litellm_params"].get("default_on") is not False:
        raise SystemExit("evaluation guardrails must not be default-on")
    if entry["guardrail_name"] not in known:
        api("/guardrails", {"guardrail": entry})
        added += 1
print(added)
"""
# Same container, after a `SPEC = <json list of aliases>` line: clears the expiry
# of every key with one of these aliases, addressed by hashed token only.
UNEXPIRE = """
import json, os, urllib.parse, urllib.request
def api(path, body=None):
    req = urllib.request.Request("http://127.0.0.1:4000" + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + os.environ["LITELLM_MASTER_KEY"],
                 "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))
done = 0
for alias in json.loads(SPEC):
    query = urllib.parse.urlencode({"key_alias": alias, "return_full_object": "true"})
    for key in api("/key/list?" + query)["keys"]:
        if key.get("key_alias") == alias and key.get("expires"):
            api("/key/update", {"key": key["token"], "duration": None})
            done += 1
print(done)
"""

# Même conteneur, SPEC = {alias: modèles déclarés} : ajoute les modèles manquants, sans en retirer.
WIDEN = """
import json, os, urllib.parse, urllib.request
def api(path, body=None):
    req = urllib.request.Request("http://127.0.0.1:4000" + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + os.environ["LITELLM_MASTER_KEY"],
                 "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))
done = 0
for alias, models in json.loads(SPEC).items():
    query = urllib.parse.urlencode({"key_alias": alias, "return_full_object": "true"})
    for key in api("/key/list?" + query)["keys"]:
        current = key.get("models") or []
        # Un périmètre vide vaut « tous les modèles » : l'élargir le restreindrait.
        missing = [m for m in models if m not in current]
        if key.get("key_alias") == alias and current and missing:
            api("/key/update", {"key": key["token"], "models": current + missing})
            done += 1
print(done)
"""


def free_keys(policy: dict[str, Any], paid: bool = False) -> dict[str, dict[str, Any]]:
    """Key proposals by environment variable name; paid ones only on request."""
    return {key["env"]: key["proposal"] for key in policy["keys"] if paid or not key["paid"]}


def missing_fields(item: dict[str, Any] | None, wanted: dict[str, Any]) -> list[str]:
    names = {field.get("name") for field in (item or {}).get("fields") or []}
    return [env for env in wanted if env not in names]


def with_fields(item: dict[str, Any], values: dict[str, str]) -> dict[str, Any]:
    """Return a copy of the item with hidden fields added; existing ones are kept."""
    updated = json.loads(json.dumps(item))
    fields = updated.setdefault("fields", []) or []
    present = {field.get("name") for field in fields}
    fields.extend({"name": name, "value": value, "type": 1} for name, value in values.items() if name not in present)
    updated["fields"] = fields
    return updated


def find_item(client: BitwardenClient, folder_id: str) -> dict[str, Any] | None:
    # ITEM follows --policy (vaultItem); every caller reads the module global.
    try:
        return client.get_exact_item(ITEM, folder_id)
    except SecretsError:
        raw = client._run("list", "items", "--search", ITEM, "--folderid", folder_id, with_session=True)
        if any(entry.get("name") == ITEM for entry in json.loads(raw)):
            raise  # duplicates: refuse rather than pick one
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--ssh", default="truenas", metavar="HOST")
    parser.add_argument("--paid", action="store_true", help="also create the budgeted GPT/Claude keys")
    parser.add_argument("--policy", type=Path, default=POLICY, help="workstation key policy (default: model evaluation)")
    args = parser.parse_args()

    global ITEM
    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    ITEM = policy.get("vaultItem", ITEM)
    wanted = free_keys(policy, paid=args.paid)
    manifest = load_manifest(HERE.parent.parent / "config" / "secrets" / "manifest.json")
    folder = manifest["folder"]["id"]
    client = BitwardenClient(session=os.environ.get("BW_SESSION", ""), server=manifest["server"])
    client.verify()
    item = find_item(client, folder)
    missing = missing_fields(item, wanted)
    print(f"{ITEM}: {'absent' if item is None else 'present'}; missing fields {missing or 'none'}")
    if not args.apply:
        print("dry-run: rerun with --apply to create the missing keys, clear key expiry and widen key scopes")
        return 0
    added = in_litellm(args.ssh, REGISTER, policy.get("evalModels", [])).strip()
    print(f"evaluation aliases added: {added}")
    guarded = in_litellm(args.ssh, REGISTER_GUARDRAILS, policy.get("evalGuardrails", [])).strip()
    print(f"evaluation guardrails added: {guarded}")
    if missing:
        create_keys(client, folder, item, policy, {env: wanted[env] for env in missing}, args.ssh)
    aliases = [proposal["key_alias"] for proposal in wanted.values()]
    cleared = in_litellm(args.ssh, UNEXPIRE, aliases).strip()
    print(f"expiry cleared on {cleared} key(s)")
    scopes = {proposal["key_alias"]: proposal["models"] for proposal in wanted.values()}
    widened = in_litellm(args.ssh, WIDEN, scopes).strip()
    print(f"scope widened on {widened} key(s)")
    return 0


def in_litellm(host: str, source: str, spec: Any) -> str:
    """Run source in the TrueNAS LiteLLM container with SPEC bound to spec's JSON."""
    return subprocess.run(
        ["ssh", "-o", "BatchMode=yes", host, "sudo -n docker exec -i litellm python -"],
        input=f"SPEC = {json.dumps(spec)!r}\n" + source,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def create_keys(client: BitwardenClient, folder: str, item: dict[str, Any] | None, policy: dict[str, Any], requested: dict[str, Any], host: str) -> None:

    values = json.loads(in_litellm(host, KEYGEN, {"team": policy["teamAlias"], "keys": requested}))
    if set(values) != set(requested) or not all(str(value).startswith("sk-") for value in values.values()):
        raise SystemExit("LiteLLM did not return one virtual key per requested field")
    if item is None:
        payload = {
            "type": 2,
            "secureNote": {"type": 0},
            "name": ITEM,
            "folderId": folder,
            "notes": "AISEC-02/03 synthetic evaluation keys; no expiry, never production. See provision-model-eval-keys.py.",
            "fields": [],
        }
        client._run("create", "item", with_session=True, input_text=client._run("encode", input_text=json.dumps(with_fields(payload, values))))
    else:
        client._run("edit", "item", item["id"], with_session=True, input_text=client._run("encode", input_text=json.dumps(with_fields(item, values))))
    client._run("sync", with_session=True)
    print(f"added {sorted(values)} to {ITEM}")


if __name__ == "__main__":
    raise SystemExit(main())
