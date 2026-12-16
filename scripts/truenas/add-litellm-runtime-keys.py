#!/usr/bin/env python3
"""Add provider keys, read from stdin, to the TrueNAS LiteLLM runtime file.

Run as root on TrueNAS with NAME=value lines on stdin, for example from the
Workstation (values never reach argv or stdout):

    ( set -a; . ~/.litellm/.env; set +a
      printf 'NABLA_FREE_OPENAI_API_KEY=%s\\n' "$NABLA_FREE_OPENAI_API_KEY" ) \\
      | ssh truenas 'sudo -n python3 /path/add-litellm-runtime-keys.py --apply'

Plan by default. A missing name is appended; a different existing value is
refused unless --replace names it (rotation stays explicit). Each write keeps a
0600 backup and the owner and mode of the file. Prints names and states only.
LiteLLM reads the file when its container is created: redeploy the App after.
"""
import argparse
import datetime
import os
from pathlib import Path
import re
import sys
import tempfile

LITELLM_ENV = Path("/mnt/cpool/secrets/runtime/litellm/.env.secrets")
# Provider keys that apps/litellm/config.yaml reads and config/secrets/manifest.json maps.
NAMES = ("NABLA_FREE_OPENAI_API_KEY", "NABLA_PLUS_OPENAI_API_KEY", "ANTHROPIC_API_KEY")
VALUE = re.compile(r"[A-Za-z0-9_-]{20,512}")


# Copy of scripts/secrets/audit_dotenv_quoting.py:dotenv_value (root-run script, no import).
def dotenv_value(raw):
    """Value as Docker Compose reads it: one quoted string, or bare text up to ` #`.

    None when Compose could read the line differently (unterminated quote, text
    after the closing quote, backslash escapes): callers fail closed.
    """
    raw = raw.strip()
    if raw[:1] in ("'", '"'):
        end = raw.find(raw[0], 1)
        rest = raw[end + 1:].lstrip() if end > 0 else "?"
        if (rest and not rest.startswith("#")) or "\\" in raw[1:end]:
            return None
        return raw[1:end]
    return re.split(r"\s+#", raw, maxsplit=1)[0].rstrip()


def parse_input(text):
    """NAME=value lines from stdin; fails closed on any unexpected name or value."""
    values = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        name, separator, value = line.partition("=")
        if not separator or name not in NAMES or not VALUE.fullmatch(value) or name in values:
            raise ValueError("stdin: expected one NAME=value line per allowed name")
        values[name] = value
    if not values:
        raise ValueError("stdin: no key")
    return values


def plan(content, values, replace=()):
    """State per name and the new file content (None when nothing changes)."""
    current = {}
    for line in content.splitlines():
        name, separator, raw = line.strip().partition("=")
        if separator and name in values:
            current[name] = dotenv_value(raw)
    states, lines = {}, content.splitlines()
    for name, value in values.items():
        if name not in current:
            states[name] = "append"
            lines.append(f"{name}={value}")
        elif current[name] == value:
            states[name] = "present"
        elif name in replace:
            states[name] = "replace"
            lines = [f"{name}={value}" if line.strip().partition("=")[0] == name else line
                     for line in lines]
        else:
            states[name] = "differs_refused"
    changed = any(state in ("append", "replace") for state in states.values())
    return states, ("\n".join(lines) + "\n" if changed else None)


def atomic_write(path, data, mode, uid, gid):
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        os.fchmod(fd, mode)
        os.fchown(fd, uid, gid)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def remove(path, names, apply):
    """Retire les lignes NAME= du fichier runtime, avec la même sauvegarde 0600 que l'ajout."""
    stat = path.stat()
    content = path.read_text(encoding="utf-8")
    lines = content.splitlines()
    kept = [line for line in lines if line.strip().partition("=")[0] not in names]
    present = {line.strip().partition("=")[0] for line in lines} & set(names)
    for name in names:
        print(f"{name}={'remove' if name in present else 'absent'}")
    if not present:
        print("runtime_file=already_aligned")
        return 0
    if not apply:
        print("runtime_file=plan_only (rerun with --apply)")
        return 0
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    atomic_write(path.with_name(f"{path.name}.bak-{stamp}"), content, 0o600, stat.st_uid, stat.st_gid)
    atomic_write(path, "\n".join(kept) + "\n", stat.st_mode & 0o777, stat.st_uid, stat.st_gid)
    print("runtime_file=updated (redeploy the litellm App to load it)")
    return 0


def main(argv=None, stdin=sys.stdin, path=LITELLM_ENV):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--replace", action="append", default=[], choices=NAMES)
    # Coupe un fournisseur sans lire stdin (décision du 16/12/2026 : plus d'Anthropic).
    parser.add_argument("--remove", action="append", default=[], choices=NAMES)
    args = parser.parse_args(argv)
    if args.remove:
        return remove(path, args.remove, args.apply)
    try:
        values = parse_input(stdin.read())
    except ValueError as error:
        print(f"input=refused ({error})")
        return 2
    stat = path.stat()
    content = path.read_text(encoding="utf-8")
    states, new = plan(content, values, args.replace)
    for name, state in states.items():
        print(f"{name}={state}")
    if "differs_refused" in states.values():
        print("runtime_file=unchanged (a different value exists: --replace NAME to rotate it)")
        return 2
    if new is None:
        print("runtime_file=already_aligned")
        return 0
    if not args.apply:
        print("runtime_file=plan_only (rerun with --apply)")
        return 0
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    atomic_write(path.with_name(f"{path.name}.bak-{stamp}"), content, 0o600, stat.st_uid, stat.st_gid)
    atomic_write(path, new, stat.st_mode & 0o777, stat.st_uid, stat.st_gid)
    print("runtime_file=updated (redeploy the litellm App to load it)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
