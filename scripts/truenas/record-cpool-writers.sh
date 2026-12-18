#!/usr/bin/env bash
# Enregistreur en lecture seule des écritures de cpool, par dataset (H05).
#
# Pourquoi : la saturation IO de cpool vient de rafales qu'un échantillon de
# 60 s ne montre pas. On relève toutes les INTERVAL secondes, pendant
# DURATION_HOURS, les compteurs kstat de chaque objset et les latences du pool,
# pour corréler ensuite les rafales avec le cron, les scans et les sauvegardes.
#
# Aucune écriture ZFS ni changement de configuration : lecture de
# /proc/spl/kstat et de `zpool iostat`, sortie CSV dans OUT_DIR (une ligne par
# dataset actif et par intervalle, plus une ligne __pool__).
#
# Usage (sur TrueNAS, détaché) :
#   sudo -n systemd-run --unit=nabla-cpool-writers --collect \
#     bash /mnt/cpool/compose/nabla-compose/scripts/truenas/record-cpool-writers.sh
# Arrêt anticipé : sudo -n systemctl stop nabla-cpool-writers
set -euo pipefail

POOL="${POOL:-cpool}"
INTERVAL="${INTERVAL:-60}"
DURATION_HOURS="${DURATION_HOURS:-72}"
OUT_DIR="${OUT_DIR:-/mnt/cpool/var/nabla/ops-logs/cpool-writers}"
KSTAT_DIR="${KSTAT_DIR:-/proc/spl/kstat/zfs/${POOL}}"
# Nombre max d'échantillons (0 = limité par la durée seule) ; sert aux tests.
SAMPLES="${SAMPLES:-0}"

[[ "${INTERVAL}" =~ ^[1-9][0-9]*$ ]] || { echo "INTERVAL invalide: ${INTERVAL}" >&2; exit 2; }
[[ "${DURATION_HOURS}" =~ ^[1-9][0-9]*$ ]] || { echo "DURATION_HOURS invalide: ${DURATION_HOURS}" >&2; exit 2; }
[[ "${SAMPLES}" =~ ^[0-9]+$ ]] || { echo "SAMPLES invalide: ${SAMPLES}" >&2; exit 2; }
[[ -d "${KSTAT_DIR}" ]] || { echo "kstat absent: ${KSTAT_DIR}" >&2; exit 2; }

mkdir -p "${OUT_DIR}"
OUT="${OUT_DIR}/${POOL}-writers-$(date -u +%Y%m%dT%H%MZ).csv"
echo "ts,dataset,write_bytes,write_ops,read_bytes,read_ops,pool_write_wait_ns,pool_sync_write_wait_ns" > "${OUT}"
echo "sortie: ${OUT}"

# Compteurs cumulés : "dataset nwritten writes nread reads" par objset.
snapshot() {
  for f in "${KSTAT_DIR}"/objset-*; do
    awk '/^dataset_name/{n=$3} /^nwritten/{wb=$3} /^writes/{wo=$3} /^nread/{rb=$3} /^reads/{ro=$3}
         END{if (n != "") print n, wb+0, wo+0, rb+0, ro+0}' "${f}" 2>/dev/null || true
  done | sort
}

prev="$(snapshot)"
end=$(( $(date +%s) + DURATION_HOURS * 3600 ))
n=0
while (( $(date +%s) < end )) && (( SAMPLES == 0 || n < SAMPLES )); do
  n=$(( n + 1 ))
  # `zpool iostat ... INTERVAL 2` sert de pause : la 2e ligne couvre l'intervalle.
  # Colonnes -Hpl : ... 9=total_wait(w) ... 13=syncq_wait(w) (ns, « - » si vide).
  pool="$(zpool iostat -Hpl "${POOL}" "${INTERVAL}" 2 | tail -1)"
  cur="$(snapshot)"
  ts="$(date -u +%FT%TZ)"
  join <(printf '%s\n' "${prev}") <(printf '%s\n' "${cur}") \
    | awk -v ts="${ts}" '{wb=$6-$2; wo=$7-$3; rb=$8-$4; ro=$9-$5;
        if (wo > 0 || ro > 0) printf "%s,%s,%d,%d,%d,%d,,\n", ts, $1, wb, wo, rb, ro}' >> "${OUT}"
  awk -v ts="${ts}" '{w=($9=="-")?"":$9; s=($13=="-")?"":$13;
      printf "%s,__pool__,%s,%s,%s,%s,%s,%s\n", ts, $7, $5, $6, $4, w, s}' <<<"${pool}" >> "${OUT}"
  prev="${cur}"
done
echo "terminé: ${OUT}"
