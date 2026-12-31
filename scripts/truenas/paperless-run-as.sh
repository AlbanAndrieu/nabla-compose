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

if [[ "$(current)" == "${uid} ${uid}" ]]; then
  echo "OK ${app} run_as=${uid}"
  exit 0
fi
echo "ÉCART ${app} run_as=$(current), attendu ${uid}"
[[ "${mode}" == apply ]] || exit 1

# Le conteneur « permissions » de l'application change le propriétaire des volumes : instantané d'abord.
root="$(zfs list -H -o name -r "$(zfs list -H -o name /mnt/.ix-apps)/app_mounts/${app}" -d 0)"
zfs snapshot -r "${root}@run-as-$(date +%Y%m%d-%H%M%S)"
midclt call -j app.update "${app}" "{\"values\": {\"run_as\": {\"user\": ${uid}, \"group\": ${uid}}}}" >/dev/null
[[ "$(current)" == "${uid} ${uid}" ]] || { echo "ÉCHEC ${app} : run_as inchangé" >&2; exit 1; }
echo "APPLIQUÉ ${app} run_as=${uid}"
