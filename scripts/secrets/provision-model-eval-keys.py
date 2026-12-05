#!/usr/bin/env python3
"""Provision the free AISEC-02/03 synthetic evaluation keys (fastapi-sample#489).

Run on the operator workstation with Vaultwarden unlocked (BW_SESSION) and the
TrueNAS SSH ControlMaster open. Dry-run by default; key values are never printed.

Only the unpaid keys of config/litellm/model-eval-policy.example.json are
created: paid keys need a separate owner approval of their budgets.

--apply, stopping at the first failure:
1. inside the TrueNAS LiteLLM container (its own master key), find or create the
   ``model-eval-synthetic`` team and generate each missing key from its policy
   proposal (one model, 7-day expiry, RPM/TPM caps, one parallel request);
2. store the keys as hidden fields of the ``nabla/workstation/model-eval`` item,
   outside any runtime manifest: only the workstation runner reads them.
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


def free_keys(policy: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Unpaid key proposals by environment variable name."""
    return {key["env"]: key["proposal"] for key in policy["keys"] if not key["paid"]}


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
    args = parser.parse_args()

    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    wanted = free_keys(policy)
    manifest = load_manifest(HERE.parent.parent / "config" / "secrets" / "manifest.json")
    folder = manifest["folder"]["id"]
    client = BitwardenClient(session=os.environ.get("BW_SESSION", ""), server=manifest["server"])
    client.verify()
    item = find_item(client, folder)
    missing = missing_fields(item, wanted)
    print(f"{ITEM}: {'absent' if item is None else 'present'}; missing fields {missing or 'none'}")
    if not args.apply or not missing:
        print("dry-run: rerun with --apply to create the missing keys" if missing else "nothing to do")
        return 0

    request = json.dumps({"team": policy["teamAlias"], "keys": {env: wanted[env] for env in missing}})
    output = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", args.ssh, "sudo -n docker exec -i litellm python -"],
        input=f"SPEC = {request!r}\n" + KEYGEN,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    values = json.loads(output)
    if set(values) != set(missing) or not all(str(value).startswith("sk-") for value in values.values()):
        raise SystemExit("LiteLLM did not return one virtual key per requested field")
    if item is None:
        payload = {
            "type": 2,
            "secureNote": {"type": 0},
            "name": ITEM,
            "folderId": folder,
            "notes": "AISEC-02/03 synthetic evaluation keys; 7-day expiry, never production. See provision-model-eval-keys.py.",
            "fields": [],
        }
        client._run("create", "item", with_session=True, input_text=client._run("encode", input_text=json.dumps(with_fields(payload, values))))
    else:
        client._run("edit", "item", item["id"], with_session=True, input_text=client._run("encode", input_text=json.dumps(with_fields(item, values))))
    client._run("sync", with_session=True)
    print(f"added {sorted(values)} to {ITEM}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
