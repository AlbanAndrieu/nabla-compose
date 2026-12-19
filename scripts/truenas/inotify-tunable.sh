#!/usr/bin/env bash
# Tunable SYSCTL persistant fs.inotify.max_user_instances (défaut 128).
# Root dépasse 120 instances (conteneurs, syslog-ng, systemd) : au redémarrage
# du 19/12/2026, Traefik n'a pas pu créer son watcher (« too many open files »),
# son fournisseur file est resté arrêté et toutes les routes @file ont disparu.
# usage : inotify-tunable.sh check|apply   (sur l'hôte, ou : ssh truenas 'sudo -n bash -s apply' < ce fichier)
set -euo pipefail
VAR=fs.inotify.max_user_instances
WANT=${NABLA_INOTIFY_MAX_USER_INSTANCES:-1024}
mode=${1:-check}

tunable() { midclt call tunable.query "[[\"var\",\"=\",\"${VAR}\"]]" '{"select":["id","value","enabled"]}'; }

check() {
  local live current
  live=$(cat /proc/sys/fs/inotify/max_user_instances)
  current=$(tunable)
  echo "live=${live} tunable=${current} want=${WANT}"
  if [[ "${live}" -ge "${WANT}" && "${current}" == *"\"${WANT}\""* ]]; then
    echo CONVERGED
    return 0
  fi
  echo DRIFT
  return 1
}

case "${mode}" in
  check) check ;;
  apply)
    id=$(tunable | sed -nE 's/.*"id": ([0-9]+).*/\1/p')
    if [[ -n "${id}" ]]; then
      midclt call -j tunable.update "${id}" "{\"value\":\"${WANT}\",\"enabled\":true}" >/dev/null
    else
      midclt call -j tunable.create "{\"type\":\"SYSCTL\",\"var\":\"${VAR}\",\"value\":\"${WANT}\",\"enabled\":true,\"comment\":\"nabla-compose scripts/truenas/inotify-tunable.sh\"}" >/dev/null
    fi
    check ;;
  *) echo "usage: $0 check|apply" >&2; exit 2 ;;
esac
