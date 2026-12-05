#!/usr/bin/env python3
"""Provision the two AISEC-01 secrets of FastAPI Sample (fastapi-sample#486).

Run on the operator workstation with Vaultwarden unlocked (BW_SESSION) and the
TrueNAS SSH ControlMaster open. Dry-run by default; values are never printed.

--apply, in order, stopping at the first failure:
1. refuse unless the installed fastapisample runtime matches Vaultwarden, so
   the later render cannot silently overwrite runtime drift;
2. create a LiteLLM virtual key allowed only on ``qwen-abliterated`` (inside
   the TrueNAS LiteLLM container, with its own master key);
3. add MODEL_SECURITY_EVAL_ACCESS_KEY and MODEL_SECURITY_EVAL_LITELLM_KEY to the
   ``nabla/prod/fastapisample`` item, keeping every other field;
4. render and install the runtime file over SSH (materialize_runtime helpers).
Fields already present are kept: rerunning never rotates them.

--widen adds the owner-only ``uncensored`` group (fastapi-sample pentest route,
owner decision 05/12) to the existing key, by hashed token; it never narrows.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from materialize_runtime import install_over_ssh, temporary_parent  # noqa: E402
from render_from_bitwarden import BitwardenClient, load_manifest, write_env_file  # noqa: E402

APP = "fastapisample"
ACCESS = "MODEL_SECURITY_EVAL_ACCESS_KEY"
LITELLM = "MODEL_SECURITY_EVAL_LITELLM_KEY"
MODEL = "qwen-abliterated"
KEY_ALIAS = "fastapi-sample-model-security-eval"
MODELS = [MODEL, "uncensored"]  # uncensored: owner-only pentest route of fastapi-sample
# Runs inside the LiteLLM container; prints only the generated key.
KEYGEN = f"""
import json, os, urllib.request
body = {{"models": {json.dumps(MODELS)}, "key_alias": "{KEY_ALIAS}",
        "metadata": {{"owner": "fastapi-sample", "purpose": "AISEC-01"}}}}
req = urllib.request.Request("http://127.0.0.1:4000/key/generate",
    data=json.dumps(body).encode(),
    headers={{"Authorization": "Bearer " + os.environ["LITELLM_MASTER_KEY"],
             "Content-Type": "application/json"}})
print(json.load(urllib.request.urlopen(req, timeout=30))["key"])
"""


def missing_fields(item: dict[str, Any]) -> list[str]:
    names = {field.get("name") for field in item.get("fields") or []}
    return [name for name in (ACCESS, LITELLM) if name not in names]


def with_fields(item: dict[str, Any], values: dict[str, str]) -> dict[str, Any]:
    """Return a copy of the item with hidden fields added; existing ones are kept."""
    updated = json.loads(json.dumps(item))
    fields = updated.setdefault("fields", []) or []
    present = {field.get("name") for field in fields}
    for name, value in values.items():
        if name not in present:
            fields.append({"name": name, "value": value, "type": 1})
    updated["fields"] = fields
    return updated


def run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
    return subprocess.run(argv, check=True, text=True, **kwargs)


def materialize(mode: str, host: str, app_spec: dict[str, Any], item: dict[str, Any]) -> None:
    """Render the item for app_spec and install or byte-compare it on host."""
    env = {k: v for k, v in os.environ.items() if k != "BW_SESSION"}
    with tempfile.TemporaryDirectory(prefix=f"nabla-{APP}-", dir=temporary_parent()) as temp_dir:
        os.chmod(temp_dir, 0o700)
        rendered = write_env_file(app_spec=app_spec, item=item, target=Path(temp_dir) / ".env.secrets")
        install_over_ssh(host, mode, APP, rendered, env)


def without_new_entries(app_spec: dict[str, Any]) -> dict[str, Any]:
    """The runtime installed before provisioning has neither new variable."""
    return {**app_spec, "secrets": [s for s in app_spec["secrets"] if s["env"] not in (ACCESS, LITELLM)]}


def widen(host: str) -> int:
    """Same in-container widening as the fastapi-sample key (provision-fastapi-litellm-keys.py)."""
    import importlib.util  # noqa: PLC0415

    path = HERE.parent / "workstation" / "provision-fastapi-litellm-keys.py"
    spec = importlib.util.spec_from_file_location("fastapi_keys", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = run(["ssh", "-o", "BatchMode=yes", host, "sudo -n docker exec -i litellm python -"],
                 input=f"SPEC = {json.dumps(json.dumps({'alias': KEY_ALIAS, 'models': MODELS}))}\n" + module.WIDEN,
                 capture_output=True)
    status = result.stdout.strip()
    print(f"status={status} alias={KEY_ALIAS} models={','.join(MODELS)}")
    return 0 if status in ("already", "widened") else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--ssh", default="truenas", metavar="HOST")
    parser.add_argument("--widen", action="store_true", help="add MODELS to the existing key, never narrow")
    args = parser.parse_args()
    if args.widen:
        return widen(args.ssh)

    manifest = load_manifest(HERE.parent.parent / "config" / "secrets" / "manifest.json")
    spec = next(item for item in manifest["items"] if item["app"] == APP)
    client = BitwardenClient(session=os.environ.get("BW_SESSION", ""), server=manifest["server"])
    client.verify()
    item = client.get_exact_item(spec["item"], manifest["folder"]["id"])
    missing = missing_fields(item)
    print(f"{spec['item']}: missing fields {missing or 'none'}")
    if not args.apply:
        print("dry-run: rerun with --apply to create the missing fields and install the runtime")
        return 0

    if missing:
        materialize("--verify", args.ssh, without_new_entries(spec), item)
        values: dict[str, str] = {}
        if ACCESS in missing:
            values[ACCESS] = secrets.token_urlsafe(48)
        if LITELLM in missing:
            values[LITELLM] = run(
                ["ssh", "-o", "BatchMode=yes", args.ssh,
                 "sudo -n docker exec -i litellm python -"],
                input=KEYGEN, capture_output=True,
            ).stdout.strip()
            if not values[LITELLM].startswith("sk-"):
                raise SystemExit("LiteLLM did not return a virtual key")
        client._run("edit", "item", item["id"], with_session=True,
                    input_text=client._run("encode", input_text=json.dumps(with_fields(item, values))))
        client._run("sync", with_session=True)
        print(f"added {sorted(values)} to {spec['item']}")
        item = client.get_exact_item(spec["item"], manifest["folder"]["id"])
    materialize("--install", args.ssh, spec, item)
    print("runtime installed; restart the fastapi-sample App to load it")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
