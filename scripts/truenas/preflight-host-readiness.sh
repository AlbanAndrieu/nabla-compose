#!/usr/bin/env bash
# Preflight hôte en lecture seule avant reboot ou upgrade TrueNAS :
# pools ZFS, espace boot/Apps, réseau LAN et DNS. Signale tous les écarts puis
# échoue une seule fois, pour qu'un opérateur voie la liste complète.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"
# shellcheck source=../lib/probe.sh
source "${SCRIPT_DIR}/../lib/probe.sh"

MAX_POOL_CAP="${NABLA_PREFLIGHT_MAX_POOL_CAP_PERCENT:-85}"
MIN_BOOT_FREE_GIB="${NABLA_PREFLIGHT_MIN_BOOT_FREE_GIB:-10}"
APPS_DATASET="${NABLA_PREFLIGHT_APPS_DATASET:-cpool/ix-apps}"
MIN_APPS_FREE_GIB="${NABLA_PREFLIGHT_MIN_APPS_FREE_GIB:-50}"
LAN_INTERFACE="${NABLA_PREFLIGHT_LAN_INTERFACE:-br0}"
LAN_ADDRESS="${NABLA_PREFLIGHT_LAN_ADDRESS:-172.17.0.24/24}"
DNS_NAMES="${NABLA_PREFLIGHT_DNS_NAMES:-github.com ghcr.io}"
HTTPS_PROBES="${NABLA_PREFLIGHT_HTTPS_HOSTS:-github.com:443 ghcr.io:443}"
GIB=$((1024 * 1024 * 1024))

failures=()
problem() {
  failures+=("$*")
  warn "$*"
}

check_pools() {
  local name health cap seen=0
  while IFS=$'\t' read -r name health cap; do
    seen=1
    cap="${cap%\%}"
    [[ "${health}" == ONLINE ]] || problem "pool ${name} health=${health}"
    if [[ "${cap}" =~ ^[0-9]+$ ]] && ((cap >= MAX_POOL_CAP)); then
      problem "pool ${name} capacity=${cap}% >= ${MAX_POOL_CAP}%"
    else
      ok "pool ${name} ${health} capacity=${cap}%"
    fi
  done < <(zpool list -H -o name,health,cap)
  ((seen)) || problem "zpool list returned no pool"
}

check_free() {
  local label="$1" bytes="$2" min_gib="$3"
  [[ "${bytes}" =~ ^[0-9]+$ ]] || {
    problem "${label}: free space unreadable (${bytes:-empty})"
    return
  }
  if ((bytes < min_gib * GIB)); then
    problem "${label}: $((bytes / GIB)) GiB free < ${min_gib} GiB"
  else
    ok "${label}: $((bytes / GIB)) GiB free (min ${min_gib} GiB)"
  fi
}

check_space() {
  # Un upgrade TrueNAS crée un boot environment (~6 GiB) en plus de l'image.
  check_free "boot-pool" "$(zpool list -Hp -o free boot-pool 2>/dev/null || true)" \
    "${MIN_BOOT_FREE_GIB}"
  check_free "${APPS_DATASET}" \
    "$(zfs get -Hp -o value available "${APPS_DATASET}" 2>/dev/null || true)" \
    "${MIN_APPS_FREE_GIB}"
}

check_network() {
  local gateway name target
  if ip -4 -o addr show dev "${LAN_INTERFACE}" 2>/dev/null |
    awk '{print $4}' | grep -Fxq "${LAN_ADDRESS}"; then
    ok "${LAN_INTERFACE} carries ${LAN_ADDRESS}"
  else
    problem "${LAN_INTERFACE} does not carry ${LAN_ADDRESS}"
  fi

  gateway="$(ip -4 route show default 2>/dev/null | awk '/^default/{print $3; exit}')"
  if [[ -z "${gateway}" ]]; then
    problem "no IPv4 default route"
  elif ping -c 1 -W 2 "${gateway}" >/dev/null 2>&1; then
    ok "default gateway ${gateway} answers"
  else
    problem "default gateway ${gateway} does not answer ping"
  fi

  for name in ${DNS_NAMES}; do
    if probe_dns_success "${name}" 5; then
      ok "DNS resolves ${name}"
    else
      problem "DNS does not resolve ${name}"
    fi
  done
  for target in ${HTTPS_PROBES}; do
    if probe_tcp_success "${target%:*}" "${target##*:}" 5; then
      ok "TCP ${target} reachable"
    else
      problem "TCP ${target} unreachable"
    fi
  done
}

main() {
  require_commands zpool zfs ip ping awk getent timeout
  section "Host readiness preflight (read-only)"
  check_pools
  check_space
  check_network
  if ((${#failures[@]})); then
    fail "host readiness preflight: ${#failures[@]} problem(s): $(IFS=';'; printf '%s' "${failures[*]}")"
  fi
  ok "host readiness preflight passed"
}

[[ "${BASH_SOURCE[0]}" != "$0" ]] || main "$@"
