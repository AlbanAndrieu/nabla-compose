from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
CRON = ROOT / "scripts" / "cron.sh"
BOOTSTRAP = ROOT / "bootstrap" / "compose.yaml"
TRUENAS_DOCO = ROOT / "docker-compose-truenas.yml"
WORKSTATION_COMPOSE = ROOT / "docker-compose.yml"
DEV_TOOLS = ROOT / "scripts" / "truenas" / "bootstrap-dev-tools.sh"
DOCKER_PRUNE = ROOT / "scripts" / "truenas" / "prune-docker-images.sh"
DOC = ROOT / "docs" / "truenas-deployment-automation.md"
ROOT_CATALOG = ROOT / "catalog" / "catalog-info.yaml"
GENERATED_SERVICES = ROOT / "catalog" / "generated" / "operator-inventory.json"
GENERATED_TOPOLOGY = ROOT / "catalog" / "generated" / "operator-inventory.json"


def test_cron_is_branch_bounded_and_non_destructive() -> None:
    script = CRON.read_text(encoding="utf-8")

    assert 'DEPLOY_BRANCH="${NABLA_CRON_BRANCH:-master}"' in script
    assert "flock -n 9" in script
    assert 'CURRENT_BRANCH="$(git symbolic-ref --quiet --short HEAD' in script
    assert 'if [[ "${CURRENT_BRANCH}" != "${DEPLOY_BRANCH}" ]]' in script
    assert 'git -c fetch.recurseSubmodules=false fetch origin "${DEPLOY_BRANCH}"' in script
    assert 'git -c submodule.recurse=false merge --ff-only "origin/${DEPLOY_BRANCH}"' in script
    assert "git reset --hard" not in script
    assert "--ignore-submodules=all" in script
    assert "Runtime deployment remains owned by the already-running Doco-CD instance" in script
    assert "docker compose" not in script
    assert "docker image prune" not in script

    syntax = subprocess.run(
        ["bash", "-n", str(CRON)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert syntax.returncode == 0, syntax.stderr


def test_live_truenas_doco_cd_uses_canonical_master_deployments() -> None:
    compose = TRUENAS_DOCO.read_text(encoding="utf-8")

    assert "reference: master" in compose
    assert "apps/vaultwarden/compose.yml" in compose
    assert "apps/garage/compose.yml" in compose
    assert "compose_file: apps/vaultwarden/compose.yml" in compose
    assert "compose_file: apps/garage/compose.yml" in compose
    assert "compose_file: vaultwarden/compose.yml" not in compose
    assert "compose_file: garage/compose.yml" not in compose
    assert "apps/sample/compose.yml" not in compose
    assert "ghcr.io/kimdre/doco-cd:0.85.1" in compose
    assert "ghcr.io/kimdre/doco-cd:latest" not in compose
    assert "SECRET_PROVIDER: webhook" in compose
    assert "DOCKER_HOST: tcp://docker-socket-proxy:2375" in compose
    assert ".doco-cd/1pw_token" not in compose


def test_workstation_compose_is_not_the_truenas_doco_cd_owner() -> None:
    compose = WORKSTATION_COMPOSE.read_text(encoding="utf-8")
    assert compose.startswith(
        "# Workstation-only Compose root. TrueNAS Doco-CD uses docker-compose-truenas.yml."
    )


def test_doco_cd_catalog_authority_is_owned_by_truenas_compose() -> None:
    truenas = yaml.safe_load(TRUENAS_DOCO.read_text(encoding="utf-8"))
    workstation = yaml.safe_load(WORKSTATION_COMPOSE.read_text(encoding="utf-8"))

    truenas_doco = truenas["services"]["doco-cd"]
    self_metadata = truenas_doco["x-nabla"]
    assert self_metadata["id"] == "doco-cd"
    assert self_metadata["criticality"] == "medium"
    assert truenas_doco["labels"]["com.albandrieu.nabla.entity-ref"] == (
        "component:default/doco-cd"
    )
    assert [port["name"] for port in truenas_doco["ports"]] == [
        "webhook",
        "metrics",
    ]

    assert truenas_doco["cap_drop"] == ["ALL"]
    assert truenas_doco["security_opt"] == ["no-new-privileges:true"]

    assert "x-nabla" not in workstation["services"]["doco-cd"]
    assert "labels" not in workstation["services"]["doco-cd"]

    entities = [
        entity
        for entity in yaml.safe_load_all(ROOT_CATALOG.read_text(encoding="utf-8"))
        if isinstance(entity, dict)
    ]
    doco_entity = next(
        entity
        for entity in entities
        if entity.get("kind") == "Component"
        and entity.get("metadata", {}).get("name") == "doco-cd"
    )
    assert doco_entity["spec"]["dependsOn"] == [
        "component:default/docker-socket-proxy"
    ]

    generated = json.loads(GENERATED_SERVICES.read_text(encoding="utf-8"))
    doco_service = next(
        service for service in generated["services"] if service["id"] == "doco-cd"
    )
    assert doco_service["sourcePath"] == "docker-compose-truenas.yml"
    assert doco_service["runtime"]["networks"] == [
        "default",
        "intranet",
        "secrets-backend",
    ]
    topology = json.loads(GENERATED_TOPOLOGY.read_text(encoding="utf-8"))
    doco_node = next(node for node in topology["nodes"] if node["id"] == "doco-cd")
    assert doco_node["sourcePath"] == "docker-compose-truenas.yml"
    assert doco_node["runtime"]["networks"] == [
        "default",
        "intranet",
        "secrets-backend",
    ]
    doco_relations = {
        (relation["type"], relation["target"]): relation
        for relation in topology["relations"]
        if relation["source"] == "doco-cd"
    }
    assert doco_relations[("hostedBy", "docker")]["evidence"] == [
        "docker-compose-truenas.yml:doco-cd.x-nabla.runtime.containerService"
    ]
    assert doco_relations[("dependsOn", "docker-socket-proxy")]["strength"] == "required"


def test_bootstrap_doco_cd_polls_real_master_with_pinned_image() -> None:
    compose = BOOTSTRAP.read_text(encoding="utf-8")

    assert "reference: master" in compose
    assert "reference: main" not in compose
    assert "ghcr.io/kimdre/doco-cd:0.85.1" in compose
    assert "ghcr.io/kimdre/doco-cd:latest" not in compose
    assert "interval: 3600" in compose


def test_truenas_dev_tooling_is_user_space_only() -> None:
    script = DEV_TOOLS.read_text(encoding="utf-8")

    assert "https://mise.run" in script
    assert '${HOME}/.local/bin/mise' in script
    assert 'PRE_COMMIT_VERSION="${NABLA_PRE_COMMIT_VERSION:-4.7.0}"' in script
    assert 'SHELLCHECK_VERSION="${NABLA_SHELLCHECK_VERSION:-0.11.0}"' in script
    # Every bootstrap tool is pinned; uv and PyYAML follow mise.toml/pyproject.
    assert "uv@latest" not in script
    assert 'UV_VERSION="${NABLA_UV_VERSION:-0.14.0}"' in script
    assert 'uv = "0.14.0"' in (ROOT / "mise.toml").read_text(encoding="utf-8")
    assert '"uv@${UV_VERSION}"' in script
    assert 'PYYAML_VERSION="${NABLA_PYYAML_VERSION:-6.0.5}"' in script
    assert '"PyYAML==6.0.5"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"PyYAML==${PYYAML_VERSION}"' in script
    assert '"shellcheck@${SHELLCHECK_VERSION}"' in script
    assert "--no-config" in script
    assert "export MISE_LOCKFILE=false" in script
    assert 'trust "${ROOT}/mise.toml"' not in script
    assert 'PYTEST_VERSION="${NABLA_PYTEST_VERSION:-9.2.0}"' in script
    assert 'JUST_VERSION="${NABLA_JUST_VERSION:-1.60.0}"' in script
    assert '"just@${JUST_VERSION}"' in script
    assert 'PYTHON_DOTENV_VERSION="${NABLA_PYTHON_DOTENV_VERSION:-1.2.4}"' in script
    assert 'JSONSCHEMA_VERSION="${NABLA_JSONSCHEMA_VERSION:-4.26.0}"' in script
    assert '"pre-commit==${PRE_COMMIT_VERSION}" "pytest==${PYTEST_VERSION}"' in script
    assert '"python-dotenv==${PYTHON_DOTENV_VERSION}" "jsonschema==${JSONSCHEMA_VERSION}"' in script
    assert '"jsonschema==${JSONSCHEMA_VERSION}" PyYAML' not in script
    assert 'if [[ -x "${DEV_VENV}/bin/python" ]]' in script
    assert "Reusing existing virtual environment" in script
    assert 'uv venv --clear --python "${PYTHON_BIN}" "${DEV_VENV}"' in script
    assert 'ln -sfn "${JUST_BIN}" "${DEV_VENV}/bin/just"' in script
    assert 'ln -sfn "${SHELLCHECK_BIN}" "${DEV_VENV}/bin/shellcheck"' in script
    assert "The agent quality gate automatically prepends this venv when it exists" in script
    agent_gate = (ROOT / "scripts" / "agent-quality-gate.sh").read_text(
        encoding="utf-8"
    )
    assert 'DEV_VENV="${NABLA_TRUENAS_DEV_VENV:-${HOME}/.cache/nabla-compose/dev-venv}"' in agent_gate
    assert 'export PATH="${DEV_VENV}/bin:${PATH}"' in agent_gate
    assert "install-operator-tools.sh --check" in script
    assert "apt install" not in script
    assert "apt-get" not in script
    assert "sudo " not in script

    syntax = subprocess.run(
        ["bash", "-n", str(DEV_TOOLS)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert syntax.returncode == 0, syntax.stderr


def test_deployment_automation_documents_sample_ownership_boundary() -> None:
    doc = DOC.read_text(encoding="utf-8")

    assert "Layer 0" in doc
    assert "never redeploys a TrueNAS App" in doc
    assert "Layer 1" in doc
    assert "docker-compose-truenas.yml" in doc
    assert "docker-compose.yml,docker-compose.override.yml" in doc
    assert "Doco-CD must not gain an implicit Sample deployment target" in doc
    assert "update-fastapi-sample.sh" in doc
    updater = (ROOT / "scripts" / "truenas" / "update-fastapi-sample.sh").read_text(
        encoding="utf-8",
    )
    # pfSense was retired on 18/11: its RBAC smoke could only warn.
    assert "pfsense" not in updater.lower()
    assert 'release_ref=false' in updater
    assert '[[ "${REF}" =~ ^v?[0-9]+[.][0-9]+[.][0-9]+$ ]]' in updater
    assert "pull-only mode requires a version ref" in updater
    assert "Moving/source ref %s selected; building target commit %s locally" in updater
    syntax = subprocess.run(
        ["bash", "-n", str(ROOT / "scripts" / "truenas" / "update-fastapi-sample.sh")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert syntax.returncode == 0, syntax.stderr
    assert "bootstrap-dev-tools.sh" in doc


def test_docker_image_cleanup_is_separate_bounded_maintenance() -> None:
    script = DOCKER_PRUNE.read_text(encoding="utf-8")
    doc = DOC.read_text(encoding="utf-8")

    assert "NABLA_DOCKER_IMAGE_PRUNE_MIN_AGE_HOURS" in script
    assert "168" in script
    assert 'docker image prune -f --filter "until=' in script
    assert "PREPARING | PREPARED | RESUMED" in script
    assert "forbidden until VERIFIED" in script
    assert "audit-docker-storage-debt.sh" in script
    assert "docker system prune" not in script
    assert "docker network prune" not in script
    assert "docker volume prune" not in script
    assert "docker container prune" not in script
    assert "docker image prune -a" not in script

    assert "separate root job" in doc
    assert "minute=37 hour=4" in doc
    assert "NABLA_DOCKER_IMAGE_PRUNE_MIN_AGE_HOURS=168" in doc

    syntax = subprocess.run(
        ["bash", "-n", str(DOCKER_PRUNE)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert syntax.returncode == 0, syntax.stderr


def test_docker_prune_skips_running_builds_and_bounds_build_cache() -> None:
    # 13/12/2026 : prune pendant un déploiement Sample, 145 Gio de cache de build.
    script = DOCKER_PRUNE.read_text(encoding="utf-8")
    assert "update-fastapi-sample" in script
    assert 'skip "a Docker build or FastAPI Sample update is running"' in script
    assert 'BUILD_CACHE_MIN_AGE_HOURS="${NABLA_DOCKER_BUILD_CACHE_MIN_AGE_HOURS:-0}"' in script
    assert 'docker builder prune -f --filter "until=${BUILD_CACHE_MIN_AGE_HOURS}h"' in script
    assert "docker builder prune -a" not in script
    assert "docker buildx history" not in script
    audit = (ROOT / "scripts/truenas/audit-docker-storage-debt.sh").read_text(encoding="utf-8")
    assert "dangling_images_in_use=" in audit


def test_docker_prune_cron_uses_single_line_without_escaped_spaces() -> None:
    document = DOC.read_text(encoding="utf-8")
    canonical = (
        "env NABLA_DOCKER_IMAGE_PRUNE_MIN_AGE_HOURS=168 "
        "bash /mnt/cpool/compose/nabla-compose/scripts/truenas/prune-docker-images.sh --apply"
    )
    assert "command=" + canonical in document
    assert "env: ‘ ’: No such file or directory" in document
    assert "not yet" in document.lower() or "not confirmed repaired" in document
    script = DOCKER_PRUNE.read_text(encoding="utf-8")
    assert "docker image prune -f --filter" in script
    assert "flock -n 9" in script
    assert "PREPARING | PREPARED | RESUMED" in script
    assert "docker system prune" not in script


# TrueNAS runs bash 5, util-linux flock and Python 3.11+; macOS /usr/bin:/bin has
# bash 3.2 (no mapfile), no flock and Python 3.9. Use the caller's interpreters.
BASH = shutil.which("bash") or "bash"


def _portable_tools(bin_dir: Path) -> None:
    (bin_dir / "bash").symlink_to(BASH)
    # A wrapper, not a symlink: a symlinked venv interpreter loses the venv packages.
    _stub(bin_dir, "python3", f'exec "{sys.executable}" "$@"')
    if not shutil.which("flock", path="/usr/bin:/bin"):
        _stub(bin_dir, "flock", "exit 0")
    if subprocess.run(["date", "-d", "@0"], capture_output=True, check=False).returncode:
        # BSD date: emulate only `date -d <ISO-8601> +FORMAT`, as cron.sh uses it.
        _stub(bin_dir, "date", f'''[ "$1" = -d ] || exec /bin/date "$@"
exec "{sys.executable}" -c '
import datetime, re, sys
value = re.sub(r"\\.[0-9]+", "", sys.argv[1]).replace("Z", "+00:00")
when = datetime.datetime.fromisoformat(value)
print(int(when.timestamp()) if sys.argv[2] == "+%s" else when.astimezone().strftime(sys.argv[2][1:]))
' "$2" "$3"''')


def _stub(bin_dir: Path, name: str, body: str) -> None:
    path = bin_dir / name
    path.write_text("#!/usr/bin/env bash\n" + body + "\n", encoding="utf-8")
    path.chmod(0o755)


def _git(cwd: Path, *args: str) -> str:
    """Use a deterministic Git identity and permit local test submodules."""
    return subprocess.run(
        [
            "git",
            "-c", "user.name=t",
            "-c", "user.email=t@example.invalid",
            "-c", "protocol.file.allow=always",
            *args,
        ],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.mark.parametrize(
    ("health", "expected"),
    [
        pytest.param(
            '{"status":"healthy","components":{"api":{"status":"healthy"}}}',
            "update-fastapi-sample.sh ran",
            id="healthy-cloud-updates",
        ),
        pytest.param(
            '{"status":"healthy","components":{"api":{"status":"healthy"}}}',
            "Reboot transaction active (phase=PREPARED)",
            id="reboot-transaction-skips",
        ),
        pytest.param(
            '{"status":"degraded","components":{"api":{"status":"healthy"},"sensor":{"status":"unhealthy"}}}',
            "FastAPI Cloud is not fully healthy (status=degraded, failing: sensor)",
            id="degraded-cloud-skips",
        ),
        pytest.param(
            '{"status":"healthy","components":{"api":{"status":"healthy"}}}',
            "deferred during the coder night chain (0-23 h Europe/Paris)",
            id="quiet-hours-defers",
        ),
        pytest.param(
            '{"status":"healthy","components":{"api":{"status":"healthy"}}}',
            "image ghcr.io/albanandrieu/fastapi-sample:1.10.0 not available yet; update deferred, no local build",
            id="missing-image-never-builds",
        ),
    ],
)
def test_cron_reports_runtime_and_gates_fastapi_on_cloud_health(tmp_path: Path, health: str, expected: str) -> None:
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    checkout = tmp_path / "checkout"
    _git(tmp_path, "init", "-q", "--bare", "-b", "master", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(seed))
    (seed / "README.md").write_text("seed\n", encoding="utf-8")
    _git(seed, "add", "README.md")
    _git(seed, "commit", "-q", "-m", "seed")
    _git(seed, "push", "-q", "origin", "HEAD:master")
    _git(tmp_path, "clone", "-q", "-b", "master", str(origin), str(checkout))
    (seed / "apps" / "foo").mkdir(parents=True)
    (seed / "apps" / "foo" / "compose.yml").write_text("services: {}\n", encoding="utf-8")
    _git(seed, "add", "apps")
    _git(seed, "commit", "-q", "-m", "feat(foo): add app")
    _git(seed, "push", "-q", "origin", "HEAD:master")

    # A deployed FastAPI Sample checkout behind its remote master.
    sample_remote = tmp_path / "sample.git"
    sample_seed = tmp_path / "sample-seed"
    _git(tmp_path, "init", "-q", "--bare", "-b", "master", str(sample_remote))
    _git(tmp_path, "clone", "-q", str(sample_remote), str(sample_seed))
    (sample_seed / "app.py").write_text("v1\n", encoding="utf-8")
    _git(sample_seed, "add", "app.py")
    _git(sample_seed, "commit", "-q", "-m", "v1")
    _git(sample_seed, "push", "-q", "origin", "HEAD:master")
    _git(tmp_path, "clone", "-q", str(sample_remote), str(checkout / "apps" / "fastapi-sample"))
    (sample_seed / "app.py").write_text("v2\n", encoding="utf-8")
    _git(sample_seed, "commit", "-q", "-am", "v2")
    # 1.10.0 > 1.9.0 (tri de versions) ; un tag annoté vise son commit, un tag non semver est ignoré.
    _git(sample_seed, "tag", "1.9.0", "HEAD~1")
    _git(sample_seed, "tag", "-a", "1.10.0", "-m", "1.10.0")
    _git(sample_seed, "tag", "uat-2099-01-01.1")
    _git(sample_seed, "push", "-q", "--tags", "origin", "HEAD:master")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _portable_tools(bin_dir)
    _stub(bin_dir, "logger", "exit 0")
    _stub(
        bin_dir,
        "sudo",
        """case "$*" in
  "-n env FASTAPI_SAMPLE_REF=1.10.0 FASTAPI_SAMPLE_DEPLOY_MODE=pull bash scripts/truenas/update-fastapi-sample.sh")
    echo "update-fastapi-sample.sh ran" ;;
  "-n docker manifest inspect ghcr.io/albanandrieu/fastapi-sample:1.10.0") exit "${FAKE_MANIFEST_RC:-0}" ;;
  "-n cat "*) exec cat "${@:3}" ;;
  *) echo "sudo must not run: $*" >&2; exit 97 ;;
esac""",
    )
    _stub(
        bin_dir,
        "midclt",
        """echo '[{"id":"foo","state":"RUNNING"},{"id":"bar","state":"STOPPED"}]'""",
    )
    _stub(
        bin_dir,
        "docker",
        """case "$1" in
  info) exit 0 ;;
  ps) echo abc123 ;;
  inspect) echo "/ix-foo-web-1|ix-foo|$(date -u +%Y-%m-%dT%H:%M:%S.000000000Z)|0" ;;
esac""",
    )
    # Like FastAPI Cloud since fastapi-sample #447: only these routes are anonymous.
    _stub(
        bin_dir,
        "curl",
        """for arg in "$@"; do url="$arg"; done
case "$url" in
  */health) printf '%s\\n' "$FAKE_HEALTH" ;;
  */livez | */v2/version) printf 200 ;;
  *) printf 401 ;;
esac""",
    )

    env = {
        "PATH": f"{bin_dir}:/usr/bin:/bin",
        "HOME": str(tmp_path),
        "FAKE_HEALTH": health,
        "NABLA_CRON_LOCK_FILE": str(tmp_path / "cron.lock"),
        "NABLA_CRON_FASTAPI_REMOTE": str(sample_remote),
        "NABLA_CRON_LOG_DIR": str(tmp_path / "logs"),
        # The daily drift plan fires at 09:00 local time: keep this test clock-independent.
        "NABLA_CRON_OPENTOFU_DRIFT_ENABLED": "false",
        # Même raison pour l'import security-audit quotidien de 08:00.
        "NABLA_CRON_SECURITY_AUDIT_IMPORT_ENABLED": "false",
        "NABLA_CRON_CONVERGE_ENABLED": "false",
        "NABLA_REBOOT_STATE_ROOT": str(tmp_path / "reboot"),
        # Plage de report de 0 à 23 h = toujours reportée ; vide = indépendant de l'horloge.
        "NABLA_CRON_FASTAPI_QUIET_HOURS": "0-23" if "deferred during" in expected else "",
        "FAKE_MANIFEST_RC": "1" if "not available yet" in expected else "0",
    }
    if "Reboot transaction active" in expected:
        state = tmp_path / "reboot" / "tx"
        state.mkdir(parents=True)
        (state / "phase").write_text("PREPARED\n", encoding="utf-8")
        (tmp_path / "reboot" / "latest").write_text(f"{state}\n", encoding="utf-8")
    # Déjà récupéré en 600 par un ancien passage ; un secret non suivi garde son mode.
    (checkout / "README.md").chmod(0o600)
    secret = checkout / ".env.secrets"
    secret.write_text("", encoding="utf-8")
    secret.chmod(0o600)
    result = subprocess.run(
        # umask 077 : celui que cron-notify.sh transmet à la tâche.
        [BASH, "-c", 'umask 077; exec "$@"', "_", BASH, str(CRON), str(checkout)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    for path, mode in (("README.md", 0o644), ("apps/foo", 0o755), ("apps/foo/compose.yml", 0o644), (".env.secrets", 0o600)):
        assert (checkout / path).stat().st_mode & 0o777 == mode, path
    out = result.stdout
    assert "Hourly sync of" in out
    assert "1 new commit(s):" in out
    assert "feat(foo): add app" in out
    assert "Updating files" not in out + result.stderr
    assert "Impacted TrueNAS Apps for " in out
    assert "redeploy in dependency order: none" in out
    assert "skipped: foo (not in the service catalog)" in out
    assert "TrueNAS Apps: RUNNING=1, STOPPED=1" in out
    assert "Apps not RUNNING: bar (STOPPED)" in out
    assert "ix-foo-web-1: TrueNAS App foo" in out
    assert expected in out
    assert ("update-fastapi-sample.sh ran" in out) == (expected == "update-fastapi-sample.sh ran")
    assert "sudo must not run" not in result.stderr
    assert _git(checkout, "rev-parse", "HEAD") == _git(seed, "rev-parse", "HEAD")


def test_cron_moves_changed_submodules_but_not_fastapi(tmp_path: Path) -> None:
    script = CRON.read_text(encoding="utf-8")
    start = script.index("sync_submodules() {")
    function = script[start : script.index("\n}\n", start) + 3]
    subs = {}
    for name in ("site", "fastapi"):
        sub = tmp_path / name
        sub.mkdir()
        _git(sub, "init", "-q", "-b", "main")
        _git(sub, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "one")
        subs[name] = sub
    parent = tmp_path / "parent"
    parent.mkdir()
    _git(parent, "init", "-q", "-b", "master")
    for name, sub in subs.items():
        _git(parent, "submodule", "add", "-q", str(sub), f"apps/{name}")
    _git(parent, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    old = _git(parent, "rev-parse", "HEAD")
    for name, sub in subs.items():
        _git(sub, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "two")
        _git(parent / f"apps/{name}", "fetch", "-q", "origin")
        _git(parent / f"apps/{name}", "checkout", "-q", "origin/main")
        _git(parent, "add", f"apps/{name}")
    _git(parent, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "bump")
    for name in subs:  # the checkout as cron.sh leaves it: gitlinks moved, worktrees not
        _git(parent / f"apps/{name}", "checkout", "-q", "HEAD~1")

    run = subprocess.run(
        [BASH, "-c", f'log_info() {{ echo "INFO $*"; }}; log_error() {{ echo "ERROR $*"; }}\n'
         f'FASTAPI_SUBMODULE=apps/fastapi\n{function}\nsync_submodules {old}'],
        cwd=parent, capture_output=True, text=True, check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "GIT_CONFIG_COUNT": "1",
             "GIT_CONFIG_KEY_0": "protocol.file.allow", "GIT_CONFIG_VALUE_0": "always"},
    )

    assert run.returncode == 0, run.stderr
    assert "INFO Submodule apps/site:" in run.stdout and "ERROR" not in run.stdout
    status = _git(parent, "submodule", "status")
    assert not any(line.startswith("+") and "apps/site" in line for line in status.splitlines())
    assert any(line.startswith("+") and "apps/fastapi" in line for line in status.splitlines())
    assert 'sync_submodules "${local_sha}"' in script
