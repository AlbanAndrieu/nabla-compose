"""Read-only TrueNAS CTEM daily refresh using the existing scoped GitHub App.

No new scanners, imports, service credentials in stdout, or public publishing.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

ROOT = Path('/mnt/cpool/compose/nabla-compose')
SECURITY = ROOT / 'scripts/security'
DEST = Path('/mnt/cpool/defectdojo/ctem-evidence')
COMMANDS = {
    'github': SECURITY / 'report-github-controls.py',
    'private': SECURITY / 'reconcile-defectdojo-evidence.py',
    'dashboard': SECURITY / 'ctem-private-dashboard.py',
    'crypto': SECURITY / 'crypto-scan-evidence.py',
    'tls': SECURITY / 'pull-ctem-tls-artifact.py',
}


def require_private_dir(path: Path) -> None:
    if path.is_symlink():
        raise ValueError('symlink output directory')
    if not path.exists():
        path.mkdir(mode=0o700, parents=True)
        # ACL NFSv4 héritées (aclinherit=passthrough) : le mode de mkdir est ignoré.
        os.chmod(path, 0o700)
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
            or info.st_mode & 0o077):
        raise ValueError('private output directory needs root 0700')


def execute(args: list[str], *, capture: bool = False) -> bytes:
    done = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=300, check=False)
    if done.returncode or len(done.stdout) > 256_000:
        raise ValueError('CTEM collection or validation unavailable')
    return done.stdout if capture else b''


def run() -> None:
    if os.geteuid() != 0 or ROOT.is_symlink() or not ROOT.is_dir():
        raise ValueError('canonical TrueNAS root checkout required')
    if not all(path.is_file() and not path.is_symlink() for path in COMMANDS.values()):
        raise ValueError('missing collector dependencies')
    os.umask(0o077)
    require_private_dir(DEST)
    # Use a private temporary directory; never expose raw scan contents in Actions.
    with tempfile.TemporaryDirectory(prefix='.ctem-refresh-', dir=DEST) as temp:
        scratch = Path(temp)
        execute([sys.executable, str(COMMANDS['github']), '--fetch-app',
                 '--output-dir', str(scratch)])
        # Le collecteur GitHub écrit sans fchmod ; sous ACL NFSv4 héritées ses fichiers
        # naissent en 770, refusés par le rendu privé. chmod explicite (umask sans effet).
        for produced in scratch.iterdir():
            if produced.is_file() and not produced.is_symlink():
                os.chmod(produced, 0o600)
        private = execute([sys.executable, str(COMMANDS['private']), '--report'],
                          capture=True)
        if not private or len(private) > 256_000:
            raise ValueError('private evidence report missing')
        # Fail before rendering if private inventory is not a JSON object.
        if not isinstance(json.loads(private), dict):
            raise ValueError('invalid private evidence report')
        file = scratch / 'private-evidence.json'
        with file.open('xb') as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(private)
        # Both runtime vantages are independent from CI and DefectDojo.
        for key, name, extra in (
            ('crypto', 'crypto-status.json', ['--evidence-dir', str(DEST / 'crypto')]),
            ('tls', 'external-tls-status.json', []),
        ):
            data = execute([sys.executable, str(COMMANDS[key]), '--report', *extra],
                           capture=True)
            if not isinstance(json.loads(data), dict):
                raise ValueError('invalid crypto evidence summary')
            path = scratch / name
            with path.open('xb') as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.write(data)
        execute([sys.executable, str(COMMANDS['dashboard']), '--render',
                 '--github-json', str(scratch / 'security-controls.json'),
                 '--private-json', str(file), '--crypto-json', str(scratch / 'crypto-status.json'),
                 '--external-tls-json', str(scratch / 'external-tls-status.json'),
                 '--output-dir', str(DEST)])
        for name in ('crypto-status.json', 'external-tls-status.json'):
            os.replace(scratch / name, DEST / name)
    print('CTEM_PRIVATE_REFRESH_COMPLETE (no live scan or finding attestation)')


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--run', action='store_true')
    opts = p.parse_args()
    if opts.check:
        print('CTEM_REFRESH_CONTRACT_OK; requires root TrueNAS and private GitHub App')
        return 0
    run()
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.TimeoutExpired, json.JSONDecodeError):
        raise SystemExit('CTEM_PRIVATE_REFRESH_REJECTED') from None
