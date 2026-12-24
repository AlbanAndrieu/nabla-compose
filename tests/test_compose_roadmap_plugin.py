"""PT-01 : l'extension pass-triage de Compose, exécutée comme le moteur commun, en parité avec le triage natif."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "scripts/agent_plugins/compose_roadmap.py"
IDENTITY = {"schema": "pass-triage-plugin/v1", "plugin": "compose-roadmap-v1", "repo": "nabla-compose",
            "head": "0" * 40, "base": "1" * 40}


def run(phase, text):
    """Même appel que plugin_checks du moteur : interpréteur isolé, code passé par -c, JSON sur stdin."""
    request = dict(IDENTITY, phase=phase, mode="offline", sources={"docs/roadmap.md": text})
    out = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", PLUGIN.read_text(encoding="utf-8")],
                         input=json.dumps(request), capture_output=True, text=True, check=True,
                         env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    return json.loads(out.stdout)


def native_priorities():
    spec = importlib.util.spec_from_file_location("agent_pass_triage", ROOT / "scripts/agent-pass-triage.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return list(module.PROJECTS["nabla-compose"]["priorities"])


def index():
    return (ROOT / "docs/roadmap.md").read_text(encoding="utf-8")


def test_index_order_matches_native_priorities():
    spec = importlib.util.spec_from_file_location("compose_roadmap", PLUGIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert [ident for ident, _ in module.queue(index())] == native_priorities()


def test_h17_is_collected_with_anchored_evidence():
    collect = run("collect", index())
    assert collect["status"] == "PASS" and collect["checks"] == []
    (candidate,) = collect["candidates"]
    assert candidate["id"] == "H17" == native_priorities()[0]
    assert "H17" in index().splitlines()[candidate["line"] - 1]
    for phase, check in (("validate", "priority-order"), ("evidence", "roadmap-source")):
        fact = run(phase, index())
        assert fact["candidates"] == []
        assert fact["checks"] == [{"id": check, "status": "PASS", "source": "docs/roadmap.md",
                                   "line": candidate["line"]}]
        assert {k: fact[k] for k in IDENTITY} == IDENTITY


def test_ambiguous_order_is_not_run_without_facts():
    rows = "| **1** | **H17 — a** |\n| **2** | **H05 — b** |\n"
    assert run("collect", rows)["candidates"][0]["id"] == "H17"
    for broken in ("", rows.replace("**2**", "**3**"), rows.replace("H05", "H17")):
        fact = run("collect", broken)
        assert (fact["status"], fact["candidates"], fact["checks"]) == ("NOT_RUN", [], [])
