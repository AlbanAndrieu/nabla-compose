"""Every repository script able to start or recreate a workload is classified (TP-03).

Textual detection: it catches the middleware verbs and Docker commands used in
this repository. It proves neither the installed revision nor actors outside Git.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "scripts/lib/truenas.sh"
ACTOR = re.compile(
    r"""^[^#\n]*(?:
        \bmidclt\b.*\b(?:app|vm|docker|system|service)\.(?:start|restart|create|update|redeploy|upgrade|rollback|reboot|control)\b
      | \bdocker\s+(?:start|restart|run)\b
      | \bdocker\s+compose\b.*\s(?:up|restart|start)\b
      | ["'](?:app|vm)\.(?:start|restart|create|update|redeploy|upgrade|rollback)["']
      | ["'](?:app|vm)\.(?:\{|\$)  # verb built at run time
      | \btruenas_job_compact\s+app\.
      | \btruenas_reconcile_custom_(?:app|yaml|config)\s
      | \bapp_deploy_reconcile\s
    )""", re.VERBOSE | re.MULTILINE)
DIRECT = re.compile(r"nabla_profile_guard_legacy_mutation|with legacy_mutation\(\)")
THROUGH_LIB = re.compile(r"truenas_job_compact|truenas_reconcile_custom_|app_deploy_reconcile")

# Reviewed exceptions. OPEN entries still block TP-03 acceptance.
EXEMPT = {
    "scripts/lib/app-deploy.sh": "library: delegates to scripts/lib/truenas.sh",
    "scripts/truenas/kill-switch.py": "OPEN: ARM must stay available; DISARM needs its own frame",
    "scripts/truenas/prepare-talos-factory-worker.py":
        "OPEN: piped over stdin without its checkout; edits VM settings, never starts one",
    "scripts/truenas/migrate-homeassistant-openwebui-names.sh":
        "OPEN: standalone Compose, refuses TrueNAS-managed Apps",
    "scripts/truenas/apisix.sh": "OPEN: isolated lab, manual operator command",
    "scripts/truenas/apply-keycloak-config.sh": "one-shot configuration container",
    "scripts/truenas/reconcile-sentry-system-secret.sh": "one-shot container without network",
}


def actors():
    for path in sorted((ROOT / "scripts").rglob("*")):
        parts = path.relative_to(ROOT).parts
        if path.suffix in {".sh", ".py"} and parts[1] in {"truenas", "lib"}:
            text = path.read_text(encoding="utf-8")
            if ACTOR.search(text):
                yield path.relative_to(ROOT).as_posix(), text


def test_every_actor_is_guarded_or_explicitly_exempt():
    found = dict(actors())
    unguarded = {
        name for name, text in found.items()
        if not DIRECT.search(text) and not THROUGH_LIB.search(text)
    }
    unguarded |= EXEMPT.keys() & found.keys()
    assert unguarded == set(EXEMPT), "classify new actors, remove stale exemptions"


def test_library_users_have_no_direct_bypass():
    bypass = re.compile(
        r"^[^#\n]*\bmidclt call (?:-j )?(?:app|vm)\.(?:start|create|update|redeploy)\b",
        re.MULTILINE)
    assert not [
        name for name, text in actors()
        if name != LIB.relative_to(ROOT).as_posix()
        and THROUGH_LIB.search(text) and not DIRECT.search(text) and bypass.search(text)
    ]


@pytest.mark.parametrize("env", [{}, {"TRUENAS_PROFILE_GUARD_HELD": "true"}])
@pytest.mark.parametrize("verbose", ["false", "true"])
@pytest.mark.parametrize("status", [0, 2])
def test_shared_job_helper_runs_only_behind_the_guard(tmp_path, env, verbose, status):
    called = tmp_path / "called"
    (tmp_path / "operational-profile-guard.sh").write_text(
        f"nabla_profile_guard_legacy_mutation() {{ return {status}; }}\n")
    script = """
source "$1"
sudo() { "$@"; }
midclt() { printf '%s\\n' "$*" >>"${CALLED}"; }
export -f midclt
TRUENAS_PROFILE_GUARD_DIR="$2"
truenas_job_compact app.start demo
"""
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(LIB), str(tmp_path)],
        env={**os.environ, **env, "CALLED": str(called), "TRUENAS_DEPLOY_VERBOSE": verbose},
        capture_output=True, text=True, timeout=10, check=False)
    assert result.returncode == status, result.stderr
    assert called.exists() is (status == 0)
    if status:
        assert "operational profile guard blocked" in result.stderr
    else:
        assert called.read_text() == "call -j app.start demo\n"
