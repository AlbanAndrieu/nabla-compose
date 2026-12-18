"""Contrat hors ligne de l'enregistreur des écritures de cpool (H05)."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/truenas/record-cpool-writers.sh"

# Faux `zpool` : simule l'intervalle en faisant écrire le dataset « cpool/app ».
FAKE_ZPOOL = """#!/bin/bash
f="$KSTAT_DIR/objset-0x1"
n=$(awk '/^writes/{print $3}' "$f")
sed -i "s/^writes .*/writes 4 $((n + 7))/; s/^nwritten .*/nwritten 4 $(((n + 7) * 4096))/" "$f"
printf 'cpool\\t1\\t2\\t3\\t7\\t11\\t28672\\t0\\t900\\t0\\t0\\t0\\t450\\t-\\t-\\n'
"""


def objset(name: str, writes: int) -> str:
    return (f"dataset_name 7 {name}\nwrites 4 {writes}\nnwritten 4 {writes * 4096}\n"
            "reads 4 0\nnread 4 0\n")


def run(tmp_path: Path, **env: str) -> subprocess.CompletedProcess:
    kstat, bin_dir, out = tmp_path / "kstat", tmp_path / "bin", tmp_path / "out"
    kstat.mkdir(exist_ok=True)
    bin_dir.mkdir(exist_ok=True)
    (kstat / "objset-0x1").write_text(objset("cpool/app", 10))
    (kstat / "objset-0x2").write_text(objset("cpool/idle", 5))
    zpool = bin_dir / "zpool"
    zpool.write_text(FAKE_ZPOOL)
    zpool.chmod(0o755)
    base = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "KSTAT_DIR": str(kstat),
            "OUT_DIR": str(out), "INTERVAL": "1", "SAMPLES": "2"}
    return subprocess.run(["bash", str(SCRIPT)], env={**base, **env},
                          capture_output=True, text=True, timeout=30)


def test_script_is_executable_and_read_only():
    # S_IXUSR : le bit « autres » dépend de l'umask du checkout (007 sur la workstation).
    assert SCRIPT.stat().st_mode & stat.S_IXUSR
    text = SCRIPT.read_text()
    for forbidden in ("zfs set", "zpool set", "midclt", "docker"):
        assert forbidden not in text


def test_records_only_active_datasets_and_pool_latency(tmp_path):
    result = run(tmp_path)
    assert result.returncode == 0, result.stderr
    (csv,) = (tmp_path / "out").glob("cpool-writers-*.csv")
    lines = csv.read_text().splitlines()
    rows = [line.split(",") for line in lines[1:]]
    app = [r for r in rows if r[1] == "cpool/app"]
    assert [r[2:4] for r in app] == [["28672", "7"], ["28672", "7"]]
    assert not [r for r in rows if r[1] == "cpool/idle"]
    pool = [r for r in rows if r[1] == "__pool__"]
    assert pool[0][2:] == ["28672", "7", "11", "3", "900", "450"]


def test_rejects_invalid_interval(tmp_path):
    result = run(tmp_path, INTERVAL="0")
    assert result.returncode == 2
    assert "INTERVAL invalide" in result.stderr
