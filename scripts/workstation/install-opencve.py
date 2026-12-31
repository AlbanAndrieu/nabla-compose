#!/usr/bin/env python3
"""Prepare/install the pinned upstream OpenCVE stack on the authorized workstation.

Default --check is offline. --prepare and --apply require explicit workstation
approval. Do not use the upstream reset/start wrappers: start prints credentials.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import urllib.request

REPOSITORY = "https://github.com/opencve/opencve.git"
VERSION = "v3.1.0"
REVISION = "ac23bab8eca24c6bc5476c3e34f175a04c022b91"
DEFAULT_DIR = Path.home() / ".local/share/nabla-opencve"
LITELLM = "http://172.17.0.24:4000"
BUDGET_USD = 4
MODEL = "gpt-4.1"
DATA_REPOS = (
    ("https://github.com/opencve/opencve-kb.git", "opencve-kb"),
    ("https://github.com/opencve/opencve-nvd.git", "opencve-nvd"),
    ("https://github.com/opencve/opencve-redhat.git", "opencve-redhat"),
    ("https://github.com/CVEProject/cvelistV5.git", "cvelistV5"),
    ("https://github.com/cisagov/vulnrichment.git", "vulnrichment"),
)


class InstallError(RuntimeError):
    """Opaque error messages only; vendor commands may log credentials."""


def run(cmd, cwd=None, *, label, capture=False, interactive=False, env=None):
    result = subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        check=False,
        stdin=None if interactive else subprocess.DEVNULL,
        stdout=subprocess.PIPE if capture else (None if interactive else subprocess.DEVNULL),
        stderr=None if interactive else subprocess.DEVNULL,
        text=True,
    )
    if result.returncode:
        raise InstallError(f"{label} failed (exit {result.returncode})")
    return result.stdout.strip() if capture else ""


def rewrite(text, values):
    """Replace exactly one assignment per key or append a new one."""
    for key, value in values.items():
        pattern = rf"(?m)^{re.escape(key)}\s*=.*$"
        if len(re.findall(pattern, text)) > 1:
            raise InstallError(f"duplicate upstream configuration field: {key}")
        line = f"{key}={value}"
        text, count = re.subn(pattern, lambda _: line, text)
        if not count:
            text += "\n" + line + "\n"
    return text


def write_config(path, text):
    # Both Django and Airflow run as unprivileged container users. The host
    # checkout is 0700, while bind-mounted file contents must be readable by
    # those container users. Never store this directory in a Git checkout.
    path.write_text(text, encoding="utf-8")
    path.chmod(0o644)


def read_config(path):
    return dict(
        (key.strip(), value.strip().strip("'\""))
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
        for key, sep, value in [line.partition("=")]
        if sep
    )


def hardened_dockerfile(source):
    text = source.read_text(encoding="utf-8")
    clone = 'RUN git clone --depth 1 -b "${OPENCVE_VERSION}" --single-branch "${OPENCVE_REPOSITORY}"'
    if text.count(clone) != 1:
        raise InstallError("unexpected upstream Dockerfile clone contract")
    return text.replace(clone, clone + f'\nRUN test "$(git -C /app/opencve rev-parse HEAD)" = "{REVISION}"')


BUILD_OVERRIDE = """services:
  airflow-webserver:
    build:
      dockerfile: scheduler/Dockerfile.nabla
  airflow-scheduler:
    build:
      dockerfile: scheduler/Dockerfile.nabla
  airflow-worker:
    build:
      dockerfile: scheduler/Dockerfile.nabla
  airflow-init:
    build:
      dockerfile: scheduler/Dockerfile.nabla
  webserver:
    build:
      dockerfile: web/Dockerfile.nabla
"""
BUILD_IGNORE = "**\n!scheduler/\n!scheduler/Dockerfile.nabla\n!web/\n!web/Dockerfile.nabla\n"


def configure(root):
    docker = root / "docker"
    web = root / "web/opencve/conf"
    scheduler = root / "scheduler"
    password = secrets.token_urlsafe(32)
    airflow_password = secrets.token_urlsafe(32)
    fernet = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    pg = f"postgresql://opencve:{password}@postgres:5432/opencve"
    env = rewrite((docker / "conf/.env.example").read_text(), {
        "OPENCVE_VERSION": VERSION,
        "OPENCVE_REPOSITORY": REPOSITORY,
        "OPENCVE_PORT": "127.0.0.1:18080",
        "AIRFLOW_WEBSERVER_PORT": "127.0.0.1:18081",
        "POSTGRES_PASSWORD": password,
        "_AIRFLOW_WWW_USER_PASSWORD": airflow_password,
        "AIRFLOW__CORE__FERNET_KEY": fernet,
        "AIRFLOW__WEBSERVER__SECRET_KEY": secrets.token_urlsafe(32),
        "AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION": "true",
        # Upstream uses these connection IDs. Inject connections without
        # passing the database password in an airflow connections CLI argv.
        "AIRFLOW_CONN_OPENCVE_POSTGRES": pg,
        "AIRFLOW_CONN_OPENCVE_REDIS": "'" + json.dumps(
            {"conn_type": "redis", "host": "redis", "port": 6379, "extra": {"db": 3}},
            separators=(",", ":"),) + "'",
    })
    write_config(docker / ".env", env)
    write_config(web / ".env", rewrite((web / ".env.example").read_text(), {
        "OPENCVE_DATABASE_URL": pg,
        "OPENCVE_V1_DATABASE": pg.rsplit("/", 1)[0] + "/opencve_v1",
        "OPENCVE_SECRET_KEY": secrets.token_urlsafe(48),
        "OPENCVE_WEB_BASE_URL": "http://localhost:18080",
    }))
    write_config(web / "settings.py", (web / "settings.py.example").read_text() +
                 '\nENABLE_REGISTER = False\nALLOWED_HOSTS = ["localhost", "127.0.0.1"]\n')
    today = datetime.now(timezone.utc).date().isoformat()
    airflow = rewrite((scheduler / "airflow.cfg.example").read_text(), {
        "web_base_url": "http://localhost:18080",
        "start_date": today,
        "start_date_summarize_reports": today,
        "start_date_sync_weaknesses": today,
        "llm_api_key": "",
        "llm_api_url": LITELLM + "/v1",
        "llm_model": MODEL,
    })
    write_config(scheduler / "airflow.cfg", airflow)
    for name in ("default.conf.template", "opencve.conf.template"):
        write_config(docker / "conf" / name, (docker / "conf" / (name + ".example")).read_text())
    for directory in ("scheduler", "web"):
        source = root / directory / "Dockerfile"
        write_config(source.with_name("Dockerfile.nabla"), hardened_dockerfile(source))
    write_config(docker / "docker-compose.override.yaml", BUILD_OVERRIDE)
    # Upstream Dockerfiles clone their own source and need no local context.
    # Exclude runtime secrets/AI configuration from the build context.
    write_config(root / ".dockerignore", BUILD_IGNORE)


def verify_source(root):
    if root.is_symlink() or root.stat().st_mode & 0o077:
        raise InstallError("installation directory must be private (0700), not a symlink")
    if run(["git", "rev-parse", "HEAD"], root, label="verify upstream SHA", capture=True) != REVISION:
        raise InstallError("upstream revision differs from pinned release")
    if run(["git", "remote", "get-url", "origin"], root, label="verify upstream origin", capture=True) != REPOSITORY:
        raise InstallError("unexpected upstream origin")
    run(["git", "diff", "--quiet", "HEAD", "--"], root, label="verify tracked upstream source")


def verify_config(root):
    env = read_config(root / "docker/.env")
    web = read_config(root / "web/opencve/conf/.env")
    if (env.get("OPENCVE_VERSION") != VERSION or env.get("OPENCVE_REPOSITORY") != REPOSITORY
            or env.get("OPENCVE_PORT") != "127.0.0.1:18080"
            or env.get("AIRFLOW_WEBSERVER_PORT") != "127.0.0.1:18081"
            or env.get("AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION") != "true"):
        raise InstallError("pinned version, loopback ports or paused DAG policy differs")
    for value in (env.get("POSTGRES_PASSWORD"), env.get("_AIRFLOW_WWW_USER_PASSWORD"),
                  web.get("OPENCVE_SECRET_KEY"), env.get("AIRFLOW__WEBSERVER__SECRET_KEY")):
        if not value or len(value) < 32 or value.startswith("django-insecure"):
            raise InstallError("default or missing generated secret")
    if env.get("POSTGRES_PASSWORD") not in web.get("OPENCVE_DATABASE_URL", ""):
        raise InstallError("database configuration mismatch")
    if not (root / "web/opencve/conf/settings.py").read_text().endswith('\nENABLE_REGISTER = False\nALLOWED_HOSTS = ["localhost", "127.0.0.1"]\n'):
        raise InstallError("private web registration policy differs")
    if ((root / ".dockerignore").read_text() != BUILD_IGNORE
            or (root / "docker/docker-compose.override.yaml").read_text() != BUILD_OVERRIDE
            or any((root / directory / "Dockerfile.nabla").read_text() != hardened_dockerfile(root / directory / "Dockerfile")
                   for directory in ("scheduler", "web"))):
        raise InstallError("pinned build/secret-exclusion configuration differs")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def verify_budget(key, usd_per_eur_floor, max_request_usd):
    # LiteLLM's virtual key budgets are in USD. Use 4 USD, with 1 USD
    # headroom for FX/last request. Refuse AI until the operator has reviewed
    # the conservative conversion and the dedicated key's actual policy.
    if usd_per_eur_floor is None or not usd_per_eur_floor.is_finite() or usd_per_eur_floor < Decimal("1"):
        raise InstallError("reviewed conservative USD/EUR conversion required (>=1 USD/EUR)")
    if (max_request_usd is None or not max_request_usd.is_finite() or max_request_usd <= 0
            or Decimal(BUDGET_USD) + max_request_usd > 5 * usd_per_eur_floor):
        raise InstallError("reviewed maximum request cost must fit the remaining weekly envelope")
    if not key or not re.fullmatch(r"[A-Za-z0-9._-]{20,256}", key):
        raise InstallError("dedicated OpenCVE LiteLLM key required")
    req = urllib.request.Request(LITELLM + "/key/info", headers={"Authorization": "Bearer " + key})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=5) as response:
            payload = response.read(65537)
        if len(payload) > 65536:
            raise ValueError("oversized")
        info = json.loads(payload)["info"]
        if (info["key_alias"] != "opencve-summary" or info["models"] != [MODEL]
                or info["max_budget"] != BUDGET_USD or info["budget_duration"] != "7d"
                or info["max_parallel_requests"] != 1 or info["rpm_limit"] != 6):
            raise ValueError("budget mismatch")
    except (OSError, ValueError, KeyError, TypeError):
        raise InstallError("LiteLLM key policy not verified; AI enablement refused") from None


def docker_environment(root):
    # Compose gives ambient variables precedence over the pinned env file.
    # Do not let another stack override OpenCVE ports, project or credentials.
    excluded = set(read_config(root / "docker/.env"))
    if os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT"):
        raise InstallError("explicit remote Docker host/context is not allowed")
    return {key: value for key, value in os.environ.items()
            if key not in excluded and not key.startswith("COMPOSE_")}


def apply(root, *, enable_ai, usd_per_eur_floor, max_request_usd):
    verify_source(root)
    verify_config(root)
    key = ""
    if enable_ai:
        key = os.environ.get("OPENCVE_LITELLM_API_KEY", "")
        verify_budget(key, usd_per_eur_floor, max_request_usd)
    cfg = root / "scheduler/airflow.cfg"
    write_config(cfg, rewrite(cfg.read_text(), {"llm_api_key": key, "llm_api_url": LITELLM + "/v1", "llm_model": MODEL}))
    cwd = root / "docker"
    docker_env = docker_environment(root)

    def compose(*args, label, capture=False):
        return run(["docker", "compose", "--env-file", ".env", "-f", "docker-compose.yaml",
                    "-f", "docker-compose.override.yaml", *args], cwd, label=label, capture=capture, env=docker_env)

    compose("config", "--quiet", label="Compose configuration")
    compose("up", "-d", "--build", "--wait", label="upstream OpenCVE stack")
    # Reload config for a previously prepared pilot, without restarting Postgres.
    compose("up", "-d", "--wait", "--no-deps", "--force-recreate", "airflow-scheduler", "airflow-worker", label="Airflow configuration")
    compose("exec", "-T", "webserver", "python", "manage.py", "migrate", label="Django migrations")
    compose("exec", "-T", "webserver", "python", "manage.py", "collectstatic", "--no-input", label="static assets")
    for url, name in DATA_REPOS:
        destination = "/home/airflow/repositories/" + name
        state = compose("exec", "-T", "airflow-scheduler", "sh", "-c",
                        'if test -d "$1/.git"; then echo present; elif test -e "$1"; then echo conflict; else echo absent; fi',
                        "sh", destination, label=f"check KB {name}", capture=True)
        if state == "absent":
            compose("exec", "-T", "airflow-scheduler", "git", "clone", url, destination, label=f"clone KB {name}")
        elif state != "present":
            raise InstallError(f"unexpected KB directory state: {name}")
    imported = compose("exec", "-T", "postgres", "psql", "-U", "opencve", "-tAc",
                       "SELECT 1 FROM opencve_cves LIMIT 1", label="check CVE database", capture=True)
    if imported != "1":
        compose("exec", "-T", "webserver", "python", "manage.py", "import_cves", label="import CVE knowledge base")
    for dag in ("opencve", "sync_weaknesses", "clean_reports"):
        compose("exec", "-T", "airflow-scheduler", "airflow", "dags", "unpause", dag, label=f"activate {dag}")
    compose("exec", "-T", "airflow-scheduler", "airflow", "dags", "unpause" if enable_ai else "pause",
            "summarize_reports", label="AI summaries policy")
    print("OpenCVE initialization finished; functionality and budget acceptance still require runtime receipts.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--prepare", action="store_true")
    modes.add_argument("--apply", action="store_true")
    modes.add_argument("--admin", action="store_true")
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--enable-ai", action="store_true")
    parser.add_argument("--usd-per-eur-floor", type=Decimal)
    parser.add_argument("--max-request-usd", type=Decimal, help="reviewed upper bound including retries and fallback policy")
    args = parser.parse_args(argv)
    if args.enable_ai and not args.apply:
        parser.error("--enable-ai requires --apply and verified LiteLLM budget")
    root = args.directory.absolute()
    try:
        if not (args.prepare or args.apply or args.admin):
            if not root.exists():
                print(f"NOT_RUN: OpenCVE {VERSION} is not prepared; no network or Docker access.")
                return 0
            verify_source(root)
            verify_config(root)
            print("Prepared pinned OpenCVE source and private configuration; deployment NOT_VERIFIED.")
            return 0
        if os.environ.get("AGENT_EXECUTION_MODE") != "workstation" or os.environ.get("OPENCVE_APPROVE_INSTALL") != "YES":
            raise InstallError("explicit workstation mode and OPENCVE_APPROVE_INSTALL=YES required")
        os.umask(0o077)
        if args.prepare:
            if root.exists():
                raise InstallError("target exists; use --check, never overwrite/reset")
            # Refuse storing generated runtime secrets under the infrastructure checkout.
            if any((parent / ".git").exists() for parent in root.parents):
                raise InstallError("runtime directory must be outside Git worktrees")
            root.mkdir(mode=0o700, parents=True)
            run(["git", "clone", "--depth", "1", "--branch", VERSION, REPOSITORY, str(root)], label="clone pinned release")
            root.chmod(0o700)
            verify_source(root)
            configure(root)
            verify_config(root)
            print("Prepared upstream OpenCVE (loopback only, AI paused).")
        elif args.apply:
            apply(root, enable_ai=args.enable_ai, usd_per_eur_floor=args.usd_per_eur_floor,
                  max_request_usd=args.max_request_usd)
        else:
            verify_source(root)
            verify_config(root)
            # Interactive native administrator creation, not the upstream
            # install-end command which prints the Airflow password.
            run(["bash", "install.sh", "create-superuser"], root / "docker", label="create admin", interactive=True, env=docker_environment(root))
    except (InstallError, OSError) as exc:
        print(f"ERROR: {exc if isinstance(exc, InstallError) else 'local installation operation failed'}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
