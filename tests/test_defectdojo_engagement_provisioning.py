"""Produits et engagements DefectDojo déclarés en code : contrat et réconciliation hors ligne.

Le script tourne contre de faux `curl`, `ssh` et `bw` placés en tête de PATH : aucun accès réseau,
aucun secret réel. L'état de la fausse instance DefectDojo vit dans un fichier JSON.
"""

import json
import os
import shutil
import stat
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/defectdojo/provision-engagements.sh"
CONFIG = ROOT / "config/security/defectdojo-engagements.json"
SECRET = "not-a-real-admin-password"

FAKE_CURL = textwrap.dedent(
    f"""\
    #!/usr/bin/env python3
    import json, os, re, sys
    args = sys.argv[1:]
    state_path = os.environ["FAKE_DD_STATE"]
    state = json.load(open(state_path))
    open(os.environ["FAKE_DD_ARGV"], "a").write(" ".join(args) + "\\n")
    method = args[args.index("-X") + 1]
    path = args[-1].split("31085", 1)[1]
    cfg = args[args.index("-K") + 1]
    assert 'user = "admin:{SECRET}"' in open(cfg).read()
    body = json.loads(sys.stdin.read() or "null") if "--data-binary" in args else None

    def reply(code, payload):
        print(json.dumps(payload) + "\\n" + str(code))
        sys.exit(0)

    if path.startswith("/api/v2/product_types/"):
        reply(200, {{"results": [{{"id": 7, "name": "Nabla homelab"}}]}})
    if path.startswith("/api/v2/products/") and method == "GET":
        reply(200, {{"results": state["products"]}})
    if path.startswith("/api/v2/products/") and method == "POST":
        assert body["prod_type"] == 7 and body["description"]
        row = {{"id": 40 + len(state["products"]), "name": body["name"]}}
        state["products"].append(row)
        json.dump(state, open(state_path, "w"))
        reply(201, row)
    if path.startswith("/api/v2/engagements/") and method == "GET":
        pid = int(re.search(r"product=(\\d+)", path).group(1))
        reply(200, {{"results": [e for e in state["engagements"] if e["product"] == pid]}})
    if path.startswith("/api/v2/engagements/") and method == "POST":
        assert body["engagement_type"] == "CI/CD" and body["deduplication_on_engagement"] is True
        row = {{"id": 4 + len(state["engagements"]), "name": body["name"], "product": body["product"]}}
        state["engagements"].append(row)
        json.dump(state, open(state_path, "w"))
        reply(201, row)
    reply(404, {{}})
    """
)

FAKE_SSH = textwrap.dedent(
    """\
    #!/usr/bin/env python3
    import json, os, sys
    script = sys.stdin.read()
    state_path = os.environ["FAKE_DD_STATE"]
    state = json.load(open(state_path))
    if "if True and" in script:
        state["listed"] = True
        json.dump(state, open(state_path, "w"))
    print("12 objects imported automatically")
    print("LISTED" if state["listed"] else "UNLISTED")
    """
)

FAKE_BW = textwrap.dedent(
    f"""\
    #!/usr/bin/env python3
    import json
    print(json.dumps([{{"name": "nabla/prod/defectdojo", "fields": [
        {{"name": "DD_ADMIN_USER", "value": "admin"}},
        {{"name": "DD_ADMIN_PASSWORD", "value": "{SECRET}"}}]}}]))
    """
)


def _shim(directory: Path, name: str, source: str) -> None:
    path = directory / name
    path.write_text(source, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


@pytest.fixture
def sandbox(tmp_path):
    if shutil.which("jq") is None:
        pytest.skip("jq is required by the provisioning script")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _shim(bin_dir, "curl", FAKE_CURL)
    _shim(bin_dir, "ssh", FAKE_SSH)
    _shim(bin_dir, "bw", FAKE_BW)
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"products": [], "engagements": [], "listed": False}), encoding="utf-8")
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "BW_SESSION": "not-a-real-session",
        "FAKE_DD_STATE": str(state),
        "FAKE_DD_ARGV": str(tmp_path / "argv.log"),
    }
    return env, state, tmp_path / "argv.log"


def _run(mode: str, env: dict, config: Path = CONFIG):
    return subprocess.run(
        ["bash", str(SCRIPT), mode],
        env={**env, "DEFECTDOJO_ENGAGEMENTS_CONFIG": str(config)},
        capture_output=True,
        text=True,
        check=False,
    )


def test_declared_state_targets_bababou_with_the_import_contract():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    allowed = json.loads((ROOT / "config/security/defectdojo-allowed-imports.json").read_text(encoding="utf-8"))
    product = config["products"][0]
    # Le produit porte le même nom que le service d'import (DEFECTDOJO_SERVICE_ID).
    assert product["name"] == "nabla-site-bababou" and product["name"] in allowed["producers"]
    assert config["productType"] == "Nabla homelab" and config["importUser"] == "nabla-import"
    engagement = product["engagements"][0]
    assert engagement["deduplicationOnEngagement"] is True and engagement["engagementType"] == "CI/CD"


def test_script_is_executable_check_apply_only_and_never_prints_or_argv_a_secret():
    source = SCRIPT.read_text(encoding="utf-8")
    assert SCRIPT.stat().st_mode & stat.S_IXUSR
    assert "check | apply" in source and "-X DELETE" not in source and "PATCH" not in source
    assert "-K <(printf '%s\\n' \"${ADMIN}\")" in source and "--data-binary @-" in source
    # Le login admin n'est lu qu'une fois, par la configuration curl : jamais dans un echo ni un argv.
    assert source.count("${ADMIN}") == 1
    assert not [line for line in source.splitlines() if ("admin_secret" in line or "ADMIN}" in line) and "echo" in line]


def test_check_reports_drift_without_writing(sandbox):
    env, state, argv = sandbox
    result = _run("check", env)
    assert result.returncode == 3, result.stderr
    assert "DRIFT product nabla-site-bababou absent" in result.stdout
    assert "status=DRIFT" in result.stdout
    assert json.loads(state.read_text(encoding="utf-8"))["products"] == []
    assert "POST" not in argv.read_text(encoding="utf-8")


def test_apply_creates_product_engagement_and_authorizes_the_importer_idempotently(sandbox):
    env, state, argv = sandbox
    first = _run("apply", env)
    assert first.returncode == 0, first.stderr
    assert "product nabla-site-bababou created id=40" in first.stdout
    # L'instance attribue l'id déclaré en IaC (engagementId) : pas de dérive.
    assert "engagement Bababou security deep (master) created id=4" in first.stdout
    assert "AUTHORIZED nabla-import on nabla-site-bababou" in first.stdout
    assert "status=CONVERGED" in first.stdout

    again = _run("apply", env)
    assert again.returncode == 0 and "created" not in again.stdout
    declared = json.loads(CONFIG.read_text(encoding="utf-8"))["products"]
    expected = [len(declared), sum(len(p["engagements"]) for p in declared)]
    assert [len(json.loads(state.read_text(encoding="utf-8"))[k]) for k in ("products", "engagements")] == expected

    verified = _run("check", env)
    assert verified.returncode == 0 and "status=CONVERGED" in verified.stdout
    # Le mot de passe passe par le fichier de configuration de curl, jamais par argv ni par la sortie.
    assert SECRET not in argv.read_text(encoding="utf-8")
    assert SECRET not in first.stdout + first.stderr


def test_declared_engagement_id_is_the_import_variable_of_bababou():
    engagement = json.loads(CONFIG.read_text(encoding="utf-8"))["products"][0]["engagements"][0]
    assert engagement["importEnv"] == "DEFECTDOJO_SITE_BABABOU_ENGAGEMENT_ID"
    assert type(engagement["engagementId"]) is int and engagement["engagementId"] > 0


@pytest.mark.parametrize("mode", ["check", "apply"])
def test_a_declared_id_that_differs_from_the_instance_is_drift(sandbox, tmp_path, mode):
    env, state, _ = sandbox
    assert _run("apply", env).returncode == 0
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    config["products"][0]["engagements"][0]["engagementId"] = 99
    stale = tmp_path / "stale.json"
    stale.write_text(json.dumps(config), encoding="utf-8")
    result = _run(mode, env, stale)
    assert result.returncode == 3, result.stderr
    assert "engagementId 99 déclaré, 4 sur l'instance" in result.stdout
    assert "status=DRIFT" in result.stdout and "CONVERGED" not in result.stdout
    # Sans id déclaré, rien à comparer : l'état déclaré reste convergé.
    del config["products"][0]["engagements"][0]["engagementId"]
    stale.write_text(json.dumps(config), encoding="utf-8")
    assert _run(mode, env, stale).returncode == 0


def test_unsafe_names_and_missing_product_type_are_refused(sandbox, tmp_path):
    env, _, _ = sandbox
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    config["products"][0]["name"] = 'x"; import os #'
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(config), encoding="utf-8")
    result = _run("apply", env, bad)
    assert result.returncode == 1 and "unsafe name" in result.stderr

    config["products"][0]["name"] = "nabla-site-bababou"
    config["productType"] = "Inexistant"
    missing = tmp_path / "missing.json"
    missing.write_text(json.dumps(config), encoding="utf-8")
    result = _run("apply", env, missing)
    assert result.returncode == 1 and "does not exist" in result.stderr
