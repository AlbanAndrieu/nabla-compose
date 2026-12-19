#!/usr/bin/env bash
# Retrait définitif de l'App sentry-clickhouse (décision propriétaire du 19/12/2026, H05) :
# Sentry utilise le ClickHouse partagé et repart à vide, les anciennes données sont inutiles.
# Supprime l'App TrueNAS, le dataset cpool/sentry-clickhouse (snapshots compris) et
# le répertoire de secrets runtime. Irréversible.
# usage : ssh truenas 'sudo -n bash -s check|apply' < scripts/truenas/retire-sentry-clickhouse.sh
set -euo pipefail
APP=sentry-clickhouse
DATASET=cpool/sentry-clickhouse
SECRETS=/mnt/cpool/secrets/runtime/sentry-clickhouse
mode=${1:-check}

state() {
  local app dataset
  app=$(midclt call app.query "[[\"name\",\"=\",\"${APP}\"]]" '{"select":["state"]}')
  dataset=$(midclt call pool.dataset.query "[[\"id\",\"=\",\"${DATASET}\"]]" '{"select":["id"]}')
  echo "app=${app} dataset=${dataset} secrets=$([[ -e "${SECRETS}" ]] && echo present || echo absent)"
  [[ "${app}" == "[]" && "${dataset}" == "[]" && ! -e "${SECRETS}" ]]
}

case "${mode}" in
  check)
    if state; then echo CONVERGED; else echo DRIFT; exit 1; fi ;;
  apply)
    app=$(midclt call app.query "[[\"name\",\"=\",\"${APP}\"]]" '{"select":["state"]}')
    if [[ "${app}" != "[]" ]]; then
      # L'App doit être arrêtée : ne jamais supprimer une base en service.
      [[ "${app}" == *STOPPED* ]] || { echo "refus : ${APP} n'est pas STOPPED (${app})" >&2; exit 1; }
      midclt call -j app.delete "${APP}" '{"remove_images":false,"remove_ix_volumes":false}' >/dev/null
    fi
    if [[ "$(midclt call pool.dataset.query "[[\"id\",\"=\",\"${DATASET}\"]]" '{"select":["id"]}')" != "[]" ]]; then
      midclt call pool.dataset.delete "${DATASET}" '{"recursive":true,"force":true}' >/dev/null
    fi
    rm -rf -- "${SECRETS}"
    if state; then echo CONVERGED; else echo DRIFT; exit 1; fi ;;
  *) echo "usage: $0 check|apply" >&2; exit 2 ;;
esac
