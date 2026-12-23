from __future__ import annotations

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REBOOT = ROOT / "scripts/truenas/reboot-homelab.sh"


def function_source(name: str) -> str:
    text = REBOOT.read_text(encoding="utf-8")
    match = re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", text, re.M | re.S)
    assert match, name
    return match.group(0)


class RebootParallelStopTests(unittest.TestCase):
    """Les fonctions réelles du script, avec midclt/app_state simulés."""

    def run_waves(self, waves: list[list[str]], parallel: int, failing: str = "", prelude: str = "") -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "shutdown-plan.json").write_text(json.dumps({"stop_waves": waves}), encoding="utf-8")
            (root / "bin").mkdir()
            midclt = root / "bin" / "midclt"
            midclt.write_text(f"""#!/usr/bin/env bash
app="${{@: -1}}"
touch {root}/active-$app
echo "start $app $(ls {root} | grep -c '^active-')" >>{root}/events
sleep 0.3
rm -f {root}/active-$app
[[ "$app" == "{failing}" ]] && exit 1
touch {root}/stopped-$app
""", encoding="utf-8")
            midclt.chmod(0o755)
            harness = f"""
set -euo pipefail
STOP_PARALLEL={parallel}
APP_JOB_TIMEOUT=5
AUTO_RECOVER_GHOSTS=false
GHOST_RECOVERY=/nonexistent
LOG={root}/events
fail() {{ echo "FAIL: $*" >&2; exit 1; }}
warn() {{ echo "WARN: $*" >&2; }}
diagnose_app_runtime() {{ :; }}
app_state() {{ [[ -f {root}/stopped-$1 ]] && echo STOPPED || echo RUNNING; }}
wait_app_stopped() {{ app_state "$1" | grep -q STOPPED; }}
export PATH="{root}/bin:$PATH"
{function_source("stop_one_app")}
{function_source("stop_apps_by_wave")}
{prelude}
stop_apps_by_wave {root}
"""
            result = subprocess.run(["bash", "-c", harness], text=True, capture_output=True, check=False)
            events = (root / "events").read_text(encoding="utf-8") if (root / "events").exists() else ""
            result.stdout += "\n#EVENTS\n" + events
            return result

    @staticmethod
    def started(result: subprocess.CompletedProcess[str]) -> list[tuple[str, int]]:
        events = result.stdout.split("#EVENTS\n", 1)[1].splitlines()
        return [(line.split()[1], int(line.split()[2])) for line in events if line.startswith("start ")]

    def test_waves_are_sequential_and_bounded_in_parallel(self) -> None:
        result = self.run_waves([["a1", "a2", "a3", "a4", "a5"], ["b1", "b2"]], parallel=2)
        self.assertEqual(result.returncode, 0, result.stderr)
        started = self.started(result)
        order = [app for app, _ in started]
        self.assertEqual(set(order[:5]), {"a1", "a2", "a3", "a4", "a5"})
        self.assertEqual(set(order[5:]), {"b1", "b2"})
        # Exactement 2 arrêts simultanés au plus fort : parallèle, et borné.
        self.assertEqual(max(active for _, active in started), 2)
        self.assertIn("STOPPED a5 in", result.stdout)

    def test_failed_app_stops_before_next_wave(self) -> None:
        result = self.run_waves([["a1", "a2"], ["b1"]], parallel=4, failing="a2")
        self.assertEqual(result.returncode, 1)
        self.assertIn("stop wave 1 failed for: a2", result.stderr)
        self.assertNotIn("b1", [app for app, _ in self.started(result)])

    def test_stop_missed_by_wait_n_keeps_its_real_exit_code(self) -> None:
        """bash 5.2 : `wait -n` rend 127 sans PID si l'arrêt s'est terminé juste avant."""
        missed = 'wait() { [[ "$1" != -n ]] || { unset reaped; return 127; }; builtin wait "$@"; }'
        result = self.run_waves([["a1", "a2", "a3"], ["b1"]], parallel=2, prelude=missed)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({app for app, _ in self.started(result)}, {"a1", "a2", "a3", "b1"})

        result = self.run_waves([["a1", "a2"], ["b1"]], parallel=2, failing="a2", prelude=missed)
        self.assertEqual(result.returncode, 1)
        self.assertIn("stop wave 1 failed for: a2;", result.stderr)
        self.assertNotIn("b1", [app for app, _ in self.started(result)])

    def test_already_stopped_app_is_skipped(self) -> None:
        with tempfile.TemporaryDirectory():
            result = self.run_waves([["a1"]], parallel=1)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
