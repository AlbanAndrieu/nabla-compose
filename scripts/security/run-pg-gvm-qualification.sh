#!/usr/bin/env bash
# A local Docker qualification, no network/host volumes/secrets and no deploy.
set -euo pipefail

case "${1:---check}" in
  --check)
    [[ "$#" -le 1 ]] || exit 2
    echo "CHECK: pinned PG18.6 / pg-gvm / pgTAP; isolated fixture-only qualification"
    echo "CHECK: local reviewed image ID; no pull, network, host mounts or production PostgreSQL"
    echo "CHECK: SQL-only PASS cannot qualify gvmd runtime or a shared database"
    exit 0
    ;;
  --run)
    [[ "$#" -eq 2 ]] || exit 2
    ;;
  *)
    exit 2
    ;;
esac
if [[ "${PG_GVM_QUALIFICATION_APPROVED:-}" != YES ]]; then
  echo "REFUSED: explicit disposable qualification approval required" >&2
  exit 2
fi
if [[ "${AGENT_EXECUTION_MODE:-offline}" != workstation &&
      ! ( "${GITHUB_ACTIONS:-}" == true &&
          ( "${GITHUB_EVENT_NAME:-}" == workflow_dispatch || "${GITHUB_EVENT_NAME:-}" == pull_request ) ) ]]; then
  echo "REFUSED: qualification requires workstation or hosted PR/approved dispatch" >&2
  exit 2
fi
if [[ ! "$2" =~ ^sha256:[0-9a-f]{64}$ ]]; then
  echo "REFUSED: reviewed local image ID required" >&2
  exit 2
fi
# Explicitly bind to a local daemon, never a DOCKER_HOST/remote context.
unset DOCKER_HOST DOCKER_CONTEXT DOCKER_TLS_VERIFY DOCKER_CERT_PATH
exec docker --host unix:///var/run/docker.sock run --rm --pull=never --network none \
  --read-only --user 999:999 --cap-drop ALL --security-opt no-new-privileges \
  --init --stop-timeout 15 --pids-limit 128 --cpus 1 --memory 1g --memory-swap 1g \
  --tmpfs /work:rw,nosuid,nodev,noexec,size=512m,uid=999,gid=999,mode=0700 \
  --tmpfs /var/lib/postgresql:rw,nosuid,nodev,noexec,size=16m,uid=999,gid=999,mode=0700 \
  --tmpfs /run/postgresql:rw,nosuid,nodev,noexec,size=4m,uid=999,gid=999,mode=0700 \
  "$2"
