#!/usr/bin/env bash
# TrueNAS hourly Cron entrypoint for approved bounded active CTEM discovery.
# A single run produces one private candidate JSON and one counts-only report.
set -euo pipefail
umask 077

MODE="${1:---check}"
ROOT=/mnt/cpool/compose/nabla-compose
STORE=/mnt/cpool/ctem/amass
BINARY="${STORE}/bin/amass"
REPORTS=/mnt/cpool/nabla-ops/reports/ctem/amass
COMPOSE="${ROOT}/config/security/ctem/amass-job.compose.yml"

if [[ "${MODE}" == --check ]]; then
  echo "CHECK: Amass v5.1.3; Docker namespace, no host port 4000 binding"
  echo "CHECK: TrueNAS binary /mnt/cpool/ctem/amass/bin, private reports ${REPORTS} mode 0700"
  echo "CHECK: active DNS/TLS/web probes on reviewed domain scope, only ports 80/443"
  echo "CHECK: PostgreSQL assetdb uses existing TrueNAS App, verify-full TLS"
  echo "CHECK: enrolled Amass producers require the shared exclusive fence"
  echo "CHECK: no probe, docker, remote API or filesystem mutation"
  exit 0
fi
if [[ "${MODE}" != --run || ${EUID} -ne 0 ]]; then
  echo "REJECTED: usage --check or root --run" >&2
  exit 2
fi
if [[ "${CTEM_AMASS_ACTIVE_APPROVED:-}" != YES ]]; then
  echo "REJECTED: CTEM_AMASS_ACTIVE_APPROVED=YES required for active probes" >&2
  exit 2
fi
SECRET=/mnt/cpool/secrets/runtime/ctem-amass/.env.secrets
if [[ ! -f "${SECRET}" || -L "${SECRET}" || "$(stat -c '%u:%a' "${SECRET}")" != "0:600" ]]; then
  echo "REJECTED: PostgreSQL CTEM env must be root-owned 0600" >&2
  exit 2
fi
python3 "${ROOT}/scripts/security/prepare-nabla-ops-reports.py" --apply
if [[ -L "${ROOT}" || ! -f "${COMPOSE}" ||
      -L "${STORE}" || -L "${BINARY}" || ! -f "${BINARY}" ||
      ! -x "${BINARY}" || -L "${REPORTS}" || ! -d "${REPORTS}" ]]; then
  echo "REJECTED: missing or unsafe CTEM installation" >&2
  exit 2
fi
# Only root should see passive-discovery candidate assets. Do not print them.
if [[ "$(stat -c '%u:%a' "${REPORTS}")" != "0:700" ]]; then
  echo "REJECTED: report directory must be owned by root, mode 0700" >&2
  exit 2
fi
exec 9>"${REPORTS}/.ctem-amass.lock"
if ! flock -n 9; then
  echo "REJECTED: CTEM discovery already running" >&2
  exit 75
fi
# Before enrollment the existing cron keeps its local lock. Enrollment is
# deliberately separate: the owner provisions the shared fence and durable
# local marker while no old producer/container is running.
# Once enrolled, missing/unmounted fence data must NOT fall back to legacy.
FENCE=/mnt/cpool/nabla-ops/ctem-amass-fence
REQUIRED="${REPORTS}/.producer-fence-required"
if [[ -e "${FENCE}" || -L "${FENCE}" || -e "${REQUIRED}" || -L "${REQUIRED}" ]]; then
  # The guard holds the same POSIX byte-range lock as the NFS worker for
  # the whole scan AND publication; local flock and NFS fcntl are not mixed.
  python3 "${ROOT}/scripts/security/ctem_amass_fence.py" --directory "${FENCE}"
else
  bash "${ROOT}/scripts/security/run-ctem-amass-truenas-worker.sh"
fi
