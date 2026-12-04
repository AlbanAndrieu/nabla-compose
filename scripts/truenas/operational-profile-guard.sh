#!/usr/bin/env bash
# shellcheck shell=bash
# Hold a shared lifecycle guard for the lifetime of the calling script.
# Future managed transitions must take the same lock exclusively.
nabla_profile_guard_legacy_mutation() {
  local guard_dir="$1" lock=/run/nabla-operational-profile.lock
  command -v flock >/dev/null && command -v python3 >/dev/null || return 2
  [[ "${EUID}" == 0 ]] || return 2
  [[ ! -L "${lock}" ]] || return 2
  (umask 077; : >>"${lock}") || return 2
  [[ -f "${lock}" && "$(stat -c '%u:%a' "${lock}")" == 0:600 ]] || return 2
  exec {NABLA_PROFILE_LOCK_FD}<>"${lock}" || return 2
  flock -s -n "${NABLA_PROFILE_LOCK_FD}" || return 2
  python3 "${guard_dir}/operational_profile_state.py" guard || return 2
}
