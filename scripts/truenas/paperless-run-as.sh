#!/usr/bin/env bash
# Fait tourner Paperless-ngx sous l'UID 1000 de son image, au lieu de l'UID 568 de TrueNAS.
#
# Avec 568, l'image lance `usermod --uid 568` : chown recopie ses 29 000 fichiers dans la
# couche overlay2, et sur ZFS chaque recopie attend une synchronisation du pool (~2 fichiers/s).
# Mesuré le 31/12/2026 : environ 4 h de disques saturés à chaque démarrage, donc chaque nuit.
#
# Usage (root sur TrueNAS) : paperless-run-as.sh check|apply [uid]   (retour arrière : apply 568)
set -euo pipefail
app=paperless-ngx mode="${1:-check}" uid="${2:-1000}"
[[ "${mode}" =~ ^(check|apply)$ && "${uid}" =~ ^(568|1000)$ ]] || { echo "usage: $0 check|apply [568|1000]" >&2; exit 2; }

current() {
  midclt call app.config "${app}" | python3 -c 'import json,sys; r=json.load(sys.stdin)["run_as"]; print(r["user"], r["group"])'
}

trash=/mnt/.ix-apps/app_mounts/${app}/trash
if [[ "$(current)" == "${uid} ${uid}" && "$(stat -c %u "${trash}")" == "${uid}" ]]; then
  echo "OK ${app} run_as=${uid}"
  exit 0
fi
echo "ÉCART ${app} run_as=$(current) corbeille=$(stat -c %u "${trash}"), attendu ${uid}"
[[ "${mode}" == apply ]] || exit 1
dir="$(dirname "${BASH_SOURCE[0]}")"
# shellcheck source=scripts/truenas/operational-profile-guard.sh
source "${dir}/operational-profile-guard.sh"
nabla_profile_guard_legacy_mutation "${dir}" || { echo "BLOQUÉ par le profil opérationnel" >&2; exit 1; }

# Le propriétaire des volumes change : instantané d'abord. Paperless réaligne lui-même data,
# media et consume au démarrage, mais refuse de démarrer si la corbeille n'est pas à lui.
root="$(zfs list -H -o name -r "$(zfs list -H -o name /mnt/.ix-apps)/app_mounts/${app}" -d 0)"
zfs snapshot -r "${root}@run-as-$(date +%Y%m%d-%H%M%S)"
chown -R "${uid}:${uid}" "${trash}"
midclt call -j app.update "${app}" "{\"values\": {\"run_as\": {\"user\": ${uid}, \"group\": ${uid}}}}" >/dev/null
[[ "$(current)" == "${uid} ${uid}" ]] || { echo "ÉCHEC ${app} : run_as inchangé" >&2; exit 1; }
echo "APPLIQUÉ ${app} run_as=${uid}"
