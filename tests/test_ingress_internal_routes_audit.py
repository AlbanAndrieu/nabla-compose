"""Audit hors ligne des routes Traefik LAN contre le catalogue V2 généré."""
from contextlib import redirect_stdout
from pathlib import Path
import importlib.util
import io
import json
import subprocess
import sys
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ingress/audit-internal-routes.py"
spec = importlib.util.spec_from_file_location("nabla_ingress_audit", SCRIPT)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def run_on(tmp_path: Path) -> tuple[int, dict]:
    out = io.StringIO()
    with mock.patch.multiple(
        module, ROOT=tmp_path, APPS=tmp_path / "apps", CATALOG=tmp_path / "entities.json"
    ), mock.patch.object(sys, "argv", ["audit", "--strict"]), redirect_stdout(out):
        code = module.main()
    return code, json.loads(out.getvalue())


def write_tree(tmp_path: Path, routes: dict[str, str], hostnames: list[str]) -> None:
    for app, host in routes.items():
        compose = tmp_path / "apps" / app / "compose.yml"
        compose.parent.mkdir(parents=True)
        compose.write_text(f'- "traefik.http.routers.{app}.rule=Host(`{host}`)"\n', encoding="utf-8")
    exposure = {
        "visibility": "lan",
        "protocol": "HTTP",
        "hostnames": hostnames,
        "backend": {"appProtocol": "http", "host": "172.17.0.24", "port": 30001},
        "source": "apps/web/compose.yml#services/web",
    }
    entities = [{"metadata": {"name": "web"}, "x-nabla": {"exposure": [exposure]}}]
    (tmp_path / "entities.json").write_text(json.dumps({"entities": entities}), encoding="utf-8")


def test_current_catalog_passes_strict_offline() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--strict"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    output = json.loads(result.stdout)
    assert output["public_dns_mutations"] is False
    assert output["duplicate_hostnames"] == {}
    assert output["catalog_internal_hostnames_without_route"] == []
    assert "s3.int.albandrieu.com" in output["declared_internal_routes"]


def test_duplicate_hostname_fails_strict(tmp_path: Path) -> None:
    write_tree(tmp_path, {"web": "web.int.albandrieu.com", "other": "web.int.albandrieu.com"}, [])
    code, output = run_on(tmp_path)
    assert code == 1
    assert output["duplicate_hostnames"] == {
        "web.int.albandrieu.com": ["apps/other/compose.yml", "apps/web/compose.yml"]
    }


def test_catalog_internal_hostname_without_route_fails_strict(tmp_path: Path) -> None:
    write_tree(tmp_path, {"other": "other.int.albandrieu.com"}, ["web.int.albandrieu.com"])
    code, output = run_on(tmp_path)
    assert code == 1
    assert output["catalog_internal_hostnames_without_route"] == ["web.int.albandrieu.com"]
    assert output["catalog_lan_web_candidates_for_manual_review"][0]["origin"] == "http://172.17.0.24:30001"


def test_routed_lan_service_is_not_a_candidate(tmp_path: Path) -> None:
    write_tree(tmp_path, {"web": "web.int.albandrieu.com"}, ["web.int.albandrieu.com"])
    code, output = run_on(tmp_path)
    assert code == 0
    assert output["catalog_lan_web_candidates_for_manual_review"] == []
