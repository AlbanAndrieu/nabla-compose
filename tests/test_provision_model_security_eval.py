"""Offline contract of the AISEC-01 secret provisioning helper."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/secrets/provision-model-security-eval.py"
spec = importlib.util.spec_from_file_location("provision_model_security_eval", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_added_fields_keep_existing_ones_and_never_rotate() -> None:
    item = {"id": "x", "fields": [{"name": "MCP_OPS_KEY", "value": "keep", "type": 1},
                                  {"name": module.ACCESS, "value": "old", "type": 1}]}
    assert module.missing_fields(item) == [module.LITELLM]
    updated = module.with_fields(item, {module.ACCESS: "new", module.LITELLM: "sk-1"})
    values = {f["name"]: f["value"] for f in updated["fields"]}
    assert values == {"MCP_OPS_KEY": "keep", module.ACCESS: "old", module.LITELLM: "sk-1"}
    assert item["fields"][1]["value"] == "old"  # input not mutated


def test_pre_provision_verify_renders_without_the_new_entries() -> None:
    manifest = json.loads((ROOT / "config/secrets/manifest.json").read_text())
    app = next(i for i in manifest["items"] if i["app"] == module.APP)
    names = {s["env"] for s in app["secrets"]}
    assert {module.ACCESS, module.LITELLM} <= names
    kept = {s["env"] for s in module.without_new_entries(app)["secrets"]}
    assert kept == names - {module.ACCESS, module.LITELLM}


def test_litellm_key_is_scoped_to_the_evaluator_model_only() -> None:
    # 05/12: plus the owner-only uncensored group of the fastapi-sample pentest route.
    assert '"models": ["qwen-abliterated", "uncensored"]' in module.KEYGEN
    assert "print(" in module.KEYGEN and module.KEYGEN.count("print(") == 1
