#!/usr/bin/env bash
# Interrupteur des LLM externes (payants) de LiteLLM : Anthropic, OpenAI et relais Azure de la
# workstation. « off » relance LiteLLM sur ses seules routes GPU (model_info.nabla_local dans
# apps/litellm/config.yaml), « on » rétablit la config complète, « check » ne modifie rien.
# Sur TrueNAS : sudo bash scripts/truenas/litellm-external-llm.sh check|off|on
# Runbook : docs/runbooks/litellm-external-llm-switch.md
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/common.sh
source "${SCRIPT_DIR}/../lib/common.sh"

APP_ID=litellm
# Non secret ; monté en lecture seule dans le conteneur (apps/litellm/compose.yml).
SWITCH_DIR=/mnt/cpool/litellm/switch
SWITCH_FILE="${SWITCH_DIR}/external-llm"

usage() {
  printf 'usage: sudo bash scripts/truenas/litellm-external-llm.sh check|off|on\n' >&2
  exit 2
}

report() {
  local wanted running
  wanted="$(cat "${SWITCH_FILE}" 2>/dev/null || true)"
  info "demandé : ${wanted:-on (fichier absent)} (${SWITCH_FILE})"
  # Première ligne de la config générée par apps/litellm/external-llm-filter.py.
  running="$(docker exec "${APP_ID}" head -1 /tmp/litellm-config.yaml 2>/dev/null || true)"
  info "en cours : ${running:-inconnu (conteneur arrêté ou lancé avant le filtre)}"
}

[[ "$#" -eq 1 ]] || usage
case "$1" in
check | off | on) ;;
*) usage ;;
esac
require_root "lancer en root : sudo bash scripts/truenas/litellm-external-llm.sh $1"

if [[ "$1" != check ]]; then
  install -d -m 755 "${SWITCH_DIR}"
  printf '%s\n' "$1" >"${SWITCH_FILE}.tmp"
  chmod 644 "${SWITCH_FILE}.tmp"
  mv "${SWITCH_FILE}.tmp" "${SWITCH_FILE}"
  # Le filtre ne relit l'interrupteur qu'au démarrage du conteneur.
  # shellcheck source=../lib/truenas.sh
  source "${SCRIPT_DIR}/../lib/truenas.sh"
  truenas_job_compact app.redeploy "${APP_ID}"
fi
report
