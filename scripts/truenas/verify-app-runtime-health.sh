#!/usr/bin/env bash
set -euo pipefail

APP_ID="${1:-}"
TIMEOUT_SECONDS="${NABLA_APP_HEALTH_TIMEOUT_SECONDS:-300}"
POLL_SECONDS="${NABLA_APP_HEALTH_POLL_SECONDS:-5}"
# Sans healthcheck, « running » depuis moins que ce délai reste en attente : une boucle
# de crash passait pour stable (mcp-cyberbro « Up Less than a second », 13/12/2026).
MIN_UPTIME_SECONDS="${NABLA_APP_MIN_UPTIME_SECONDS:-10}"

# shellcheck source=../lib/common.sh
source "$(dirname -- "${BASH_SOURCE[0]}")/../lib/common.sh"

[[ -n "${APP_ID}" ]] || fail "usage: $0 <app-id>"
[[ "${MIN_UPTIME_SECONDS}" =~ ^[0-9]+$ ]] || fail "NABLA_APP_MIN_UPTIME_SECONDS must be an integer"
for command in docker jq midclt; do
  command -v "${command}" >/dev/null 2>&1 || fail "${command} is required"
done

project="ix-${APP_ID}"
deadline=$((SECONDS + TIMEOUT_SECONDS))

# Un seul docker inspect et un seul jq par cycle (auparavant 4 à 5 appels par
# conteneur, coûteux sous la pression IO d'un resume de 60 Apps).
# - running : healthy OK, none OK après MIN_UPTIME_SECONDS, starting en attente, sinon échec ;
# - exited 0 : initialiseur one-shot accepté ; autre code : échec ;
# - created/restarting : en attente ; tout autre état : échec.
# shellcheck disable=SC2016 # $rows/$alive sont des variables jq, pas shell.
SUMMARY_FILTER='
  map({
    name: (.Name | ltrimstr("/")),
    status: (.State.Status // "unknown"),
    health: (.State.Health.Status // "none"),
    exit: (.State.ExitCode // 0),
    depends: (.Config.Labels["com.docker.compose.depends_on"] // ""),
    up: (try (now - (.State.StartedAt | sub("\\.[0-9]+"; "") | fromdateiso8601)) catch 1e9)
  }) as $rows
  | ($rows | map(select(.status == "running" and .health != "unhealthy")) | map(.name)) as $alive
  | {
      running: ($rows | map(select(.status == "running")) | length),
      pending: ($rows | map(select(
        (.status == "running" and .health == "starting")
        or (.status == "running" and .health == "none" and .up < $min_up)
        or .status == "created" or .status == "restarting")) | length),
      failures: ($rows | map(select(
        (.status == "running" and (.health | IN("healthy", "none", "starting") | not))
        or (.status == "exited" and .exit != 0)
        or (.status | IN("running", "exited", "created", "restarting") | not))) | length),
      # Créé mais jamais démarré alors que ses dépendances tournent : compose up interrompu
      # (crash dockerd du 13/12/2026, App bloquée en DEPLOYING pendant des heures).
      stranded: ($rows | map(select(.status == "created" and .depends != ""
        and ((.depends | split(",") | map(split(":")[0])) - $alive | length) == 0)) | map(.name))
    }'

summarize() {
  local -a ids
  mapfile -t ids < <(docker ps -aq --filter "label=com.docker.compose.project=${project}")
  ((${#ids[@]})) || {
    printf '{"running":0,"pending":0,"failures":0,"stranded":[]}\n'
    return
  }
  docker inspect "${ids[@]}" | jq -c --argjson min_up "${MIN_UPTIME_SECONDS}" "${SUMMARY_FILTER}"
}

summary='{}'
while ((SECONDS < deadline)); do
  app_state="$(
    midclt call app.query "[[\"id\",\"=\",\"${APP_ID}\"]]" |
      jq -r 'if length == 1 then .[0].state else "MISSING" end'
  )"
  summary="$(summarize)"

  if [[ "${app_state}" == "RUNNING" ]] &&
    jq -e '.failures == 0 and .pending == 0 and .running > 0' <<<"${summary}" >/dev/null; then
    printf 'OK: %s RUNNING with stable containers\n' "${APP_ID}"
    docker ps -a --filter "label=com.docker.compose.project=${project}" --format '  {{.Names}}\t{{.Status}}'
    exit 0
  fi

  sleep "${POLL_SECONDS}"
done

printf 'ERROR: %s did not become stable within %ss\n' "${APP_ID}" "${TIMEOUT_SECONDS}" >&2
stranded="$(jq -r '.stranded // [] | join(" ")' <<<"${summary}" 2>/dev/null || true)"
if [[ -n "${stranded}" ]]; then
  printf 'HINT: %s created but never started although its dependencies run: interrupted compose up; app.stop then app.start %s\n' \
    "${stranded}" "${APP_ID}" >&2
fi
midclt call app.query "[[\"id\",\"=\",\"${APP_ID}\"]]" |
  jq 'if length == 1 then .[0] | {id,state,active_workloads} else . end' >&2 || true
docker ps -a --filter "label=com.docker.compose.project=${project}" --format '  {{.Names}}\t{{.Status}}' >&2 || true
exit 1
