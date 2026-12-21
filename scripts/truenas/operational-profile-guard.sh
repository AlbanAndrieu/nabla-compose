# shellcheck shell=bash
# Hold a shared lifecycle guard for the lifetime of the calling script.
# Future managed transitions must take the same lock exclusively.
nabla_profile_guard_legacy_mutation() {
  local guard_dir="$1" lock=/run/nabla-operational-profile.lock
  command -v flock >/dev/null && command -v python3 >/dev/null || return 2
  [[ "${EUID}" == 0 ]] || return 2
  [[ ! -L "${lock}" ]] || return 2
  if [[ ! -e "${lock}" ]]; then
    (umask 077; set -o noclobber; : >"${lock}") 2>/dev/null || [[ -f "${lock}" ]] || return 2
  fi
  [[ ! -L "${lock}" && -f "${lock}" && "$(stat -c '%u:%g:%a:%h' "${lock}")" == 0:0:600:1 ]] || return 2
  exec {NABLA_PROFILE_LOCK_FD}<>"${lock}" || return 2
  flock -s -n "${NABLA_PROFILE_LOCK_FD}" || return 2
  python3 "${guard_dir}/operational_profile_state.py" guard || return 2
}

# Vrai (0) quand une transaction de reboot est en cours (PREPARING, PREPARED, RESUMED) :
# les jobs planifiés ne démarrent ni n'arrêtent d'App avant VERIFIED. Le 14/12/2026
# (upgrade 27.0.0), la fenêtre de nuit a démarré 5 Apps hors manifeste en pleine reprise.
nabla_reboot_transaction_active() {
  local root="${NABLA_REBOOT_STATE_ROOT:-/mnt/cpool/var/nabla/reboot}" latest phase
  latest="$(cat "${root}/latest" 2>/dev/null)" || return 1
  phase="$(cat "${latest%/}/phase" 2>/dev/null)" || return 1
  case "${phase}" in
    PREPARING | PREPARED | RESUMED)
      # Reboot observé et dette différée acceptée (--accept-deferred) : --verify
      # ne peut plus passer, la transaction est close pour les jobs planifiés
      # (18-21/12/2026 : cron horaire, fenêtre de nuit et ClamAV gelés 3 jours).
      if [[ -f "${latest%/}/operator-acceptance.json" ]] &&
        [[ "$(cat "${latest%/}/boot-id-before" 2>/dev/null)" != \
          "$(cat "${NABLA_BOOT_ID_FILE:-/proc/sys/kernel/random/boot_id}" 2>/dev/null)" ]]; then
        return 1
      fi
      printf '%s\n' "${phase}"
      return 0
      ;;
  esac
  return 1
}
