# shellcheck shell=bash
# Shared read-only TrueNAS middleware/lifecycle helpers.
#
# This file is sourced by operator scripts. Keep diagnostics bounded and never
# emit environment values or Compose payloads that may contain secrets.

# Résolus au chargement et jamais lus depuis l'environnement : une variable
# héritée ne doit pas pouvoir faire croire que la garde de profil est tenue.
TRUENAS_PROFILE_GUARD_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../truenas" && pwd)"
TRUENAS_PROFILE_GUARD_HELD=false

truenas_lifecycle_mark() {
  local log_path="${TRUENAS_APP_LIFECYCLE_LOG:-/var/log/app_lifecycle.log}"

  if [[ ! -r "${log_path}" ]]; then
    printf '0\n'
    return 0
  fi

  wc -l <"${log_path}" | tr -d '[:space:]'
  printf '\n'
}

truenas_lifecycle_errors_since() {
  local app_id="${1:?TrueNAS app id is required}"
  local mark="${2:-0}"
  local limit="${3:-40}"
  local log_path="${TRUENAS_APP_LIFECYCLE_LOG:-/var/log/app_lifecycle.log}"
  local current_lines start_line evidence

  [[ "${mark}" =~ ^[0-9]+$ ]] || mark=0
  [[ "${limit}" =~ ^[1-9][0-9]*$ ]] || limit=40

  if [[ ! -r "${log_path}" ]]; then
    printf 'INFO: TrueNAS lifecycle log is not readable: %s\n' "${log_path}" >&2
    return 0
  fi

  current_lines="$(wc -l <"${log_path}" | tr -d '[:space:]')"
  [[ "${current_lines}" =~ ^[0-9]+$ ]] || current_lines=0

  # Log rotation/truncation can make a pre-mutation line mark larger than the
  # current file. In that case inspect the current file rather than silently
  # missing fresh evidence.
  if ((mark > current_lines)); then
    mark=0
  fi
  start_line=$((mark + 1))

  evidence="$({
    tail -n "+${start_line}" "${log_path}" 2>/dev/null || true
  } | grep -F "${app_id}" |
    grep -Ei 'error|fail(ed|ure)?|exception|traceback|critical|unable|cannot|tim(e|ed)[ -]?out' |
    tail -n "${limit}" || true)"

  if [[ -z "${evidence}" ]]; then
    printf 'OK: no new TrueNAS lifecycle error evidence for %s\n' "${app_id}"
    return 0
  fi

  printf 'WARNING: new TrueNAS lifecycle error evidence for %s (max %s lines):\n' \
    "${app_id}" "${limit}" >&2
  printf '%s\n' "${evidence}" >&2
  return 1
}

truenas_app_query_by_id() {
  local app_id="${1:?TrueNAS app id is required}"
  midclt call app.query "[[\"id\",\"=\",\"${app_id}\"]]"
}

truenas_app_state() {
  local app_id="${1:?TrueNAS app id is required}"
  truenas_app_query_by_id "${app_id}" |
    jq -r 'if length == 1 then .[0].state else "MISSING" end'
}

truenas_repo_provenance() {
  local repo_root="${1:-.}"
  local head upstream dirty relation counts left right owner
  local -a git_cmd=(git -C "${repo_root}")
  if ((EUID == 0)); then
    owner="$(stat -c '%U' -- "${repo_root}")"
    if [[ -z "${owner}" || "${owner}" == root || "${owner}" == UNKNOWN ]] ||
      ! command -v runuser >/dev/null 2>&1; then
      printf 'ERROR: privileged Git provenance requires non-root checkout owner and runuser\n' >&2
      return 1
    fi
    git_cmd=(runuser -u "${owner}" -- git -C "${repo_root}")
  fi

  head="$("${git_cmd[@]}" rev-parse --short=12 HEAD 2>/dev/null || printf 'unknown')"
  if [[ -n "$("${git_cmd[@]}" status --porcelain 2>/dev/null || true)" ]]; then
    dirty="dirty"
  else
    dirty="clean"
  fi

  upstream="$("${git_cmd[@]}" rev-parse --abbrev-ref --symbolic-full-name '@{upstream}' 2>/dev/null || true)"
  relation="no-upstream"
  if [[ -n "${upstream}" ]]; then
    counts="$("${git_cmd[@]}" rev-list --left-right --count "HEAD...${upstream}" 2>/dev/null || true)"
    left="${counts%%[[:space:]]*}"
    right="${counts##*[[:space:]]}"
    if [[ "${left}" =~ ^[0-9]+$ && "${right}" =~ ^[0-9]+$ ]]; then
      case "${left}:${right}" in
        0:0) relation="synced" ;;
        0:*) relation="behind-${right}" ;;
        *:0) relation="ahead-${left}" ;;
        *) relation="diverged-${left}-${right}" ;;
      esac
    fi
  fi

  printf 'INFO: repository head=%s tree=%s upstream=%s relation=%s\n' \
    "${head}" "${dirty}" "${upstream:-none}" "${relation}" >&2
}

# Garde TP-03 de toute mutation passant par truenas_job_compact. En root, le verrou
# partagé reste tenu jusqu'à la fin du shell appelant (ou de son sous-shell).
truenas_profile_guard() {
  [[ "${TRUENAS_PROFILE_GUARD_HELD}" == true ]] && return 0
  # shellcheck source=../truenas/operational-profile-guard.sh
  source "${TRUENAS_PROFILE_GUARD_DIR}/operational-profile-guard.sh" || return 2
  nabla_profile_guard_legacy_mutation "${TRUENAS_PROFILE_GUARD_DIR}" || return 2
  TRUENAS_PROFILE_GUARD_HELD=true
}

truenas_job_compact() {
  local method="${1:?TrueNAS middleware job method is required}"
  shift
  local tail_lines="${TRUENAS_JOB_LOG_TAIL:-40}"
  local verbose="${TRUENAS_DEPLOY_VERBOSE:-false}"
  local tmp rc
  local -a job_cmd=(midclt call -j)

  [[ "${tail_lines}" =~ ^[1-9][0-9]*$ ]] || tail_lines=40
  if ((EUID != 0)) && command -v sudo >/dev/null 2>&1; then
    # Le verrou est réservé à root : la garde et le job partagent le même shell
    # privilégié, qui reste parent de midclt et tient le verrou jusqu'à sa fin.
    # shellcheck disable=SC2016
    job_cmd=(sudo bash -c '
      source "$1/operational-profile-guard.sh" &&
        nabla_profile_guard_legacy_mutation "$1" || {
        echo "REFUSED: operational profile guard blocked TrueNAS job" >&2
        exit 2
      }
      shift
      midclt call -j "$@"
      exit "$?"
    ' nabla-truenas-job "${TRUENAS_PROFILE_GUARD_DIR}")
  elif ! truenas_profile_guard; then
    printf 'REFUSED: operational profile guard blocked TrueNAS job %s\n' "${method}" >&2
    return 2
  fi

  case "${verbose}" in
    1 | true | TRUE | yes | YES)
      "${job_cmd[@]}" "${method}" "$@"
      return
      ;;
  esac

  tmp="$(mktemp "${TMPDIR:-/tmp}/nabla-truenas-job.XXXXXX")"
  if "${job_cmd[@]}" "${method}" "$@" >"${tmp}" 2>&1; then
    rm -f "${tmp}"
    printf 'OK: TrueNAS job %s completed\n' "${method}"
    return 0
  else
    rc=$?
  fi
  printf 'ERROR: TrueNAS job %s failed (exit=%s); last %s lines follow\n' \
    "${method}" "${rc}" "${tail_lines}" >&2
  tr '\r' '\n' <"${tmp}" | tail -n "${tail_lines}" >&2 || true
  rm -f "${tmp}"
  return "${rc}"
}

truenas_compose_container_id() {
  local app_id="${1:?TrueNAS app id is required}"
  local service="${2:?Compose service name is required}"
  local container_id

  container_id="$(
    docker ps -aq \
      --filter "label=com.docker.compose.project=ix-${app_id}" \
      --filter "label=com.docker.compose.service=${service}" |
      head -n 1
  )"

  if [[ -z "${container_id}" ]]; then
    container_id="$(
      docker ps -aq --filter "name=^ix-${app_id}-${service}-1$" |
        head -n 1
    )"
  fi

  printf '%s\n' "${container_id}"
}

truenas_app_summary() {
  local app_id="${1:?TrueNAS app id is required}"

  truenas_app_query_by_id "${app_id}" |
    jq -r --arg app_id "${app_id}" '
      if length == 1 then
        .[0]
        | "OK: TrueNAS app \(.id) state=\(.state // "UNKNOWN") containers=\(.active_workloads.containers // 0)"
      else
        "WARNING: TrueNAS app not found: \($app_id)"
      end
    '
}

truenas_reconcile_custom_config() {
  local app_id="${1:?TrueNAS app id is required}"
  local kind="${2:?Compose kind is required}"
  local compose="${3:?Compose declaration is required}"
  local after_update="${4:-}"
  local apps count payload wrapper

  [[ "${app_id}" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || return 2
  [[ -z "${after_update}" || "${after_update}" == --redeploy-existing ]] || return 2
  case "${kind}" in
  include)
    [[ -f "${compose}" && ! -L "${compose}" ]] || {
      printf 'ERROR: missing or symlinked Compose file: %s\n' "${compose}" >&2
      return 1
    }
    wrapper="$(printf 'include:\n  - %s\n' "${compose}")"
    ;;
  yaml) wrapper="${compose}" ;;
  json)
    # DSOMM renders a single Compose object; preserve the structured update.
    jq -se 'length == 1 and (.[0] | type == "object")' <<<"${compose}" >/dev/null || return 1
    wrapper="${compose}"
    ;;
  *) return 2 ;;
  esac

  # A failed query, duplicate ID or catalog App is not a missing Custom App.
  apps="$(truenas_app_query_by_id "${app_id}")" || return 1
  count="$(jq -ser --arg id "${app_id}" '
    if length != 1 or (.[0] | type) != "array" then error("invalid App query")
    else .[0] | if length == 0 then 0
      elif length == 1 and .[0].id == $id and .[0].custom_app == true then 1
      else error("ambiguous or non-Custom App") end end
  ' <<<"${apps}")" || return 1

  if [[ "${count}" == 1 ]]; then
    if [[ "${kind}" == include ]]; then
      payload="$(jq -cn --arg include "${compose}" '{custom_compose_config: {include: [$include]}}')" || return 1
    elif [[ "${kind}" == json ]]; then
      payload="$(jq -cn --argjson compose "${wrapper}" '{custom_compose_config: $compose}')" || return 1
    else
      payload="$(jq -cn --arg compose "${wrapper}" '{custom_compose_config_string: $compose}')" || return 1
    fi
    truenas_job_compact app.update "${app_id}" "${payload}" || return
    if [[ "${after_update}" == --redeploy-existing ]]; then
      truenas_job_compact app.redeploy "${app_id}"
    fi
  else
    payload="$(jq -cn --arg app_name "${app_id}" --arg compose "${wrapper}" '{app_name: $app_name, custom_app: true, custom_compose_config_string: $compose}')" || return 1
    truenas_job_compact app.create "${payload}"
  fi
}

truenas_reconcile_custom_app() {
  truenas_reconcile_custom_config "$1" include "$2" "${3:-}"
}

truenas_reconcile_custom_yaml() {
  truenas_reconcile_custom_config "$1" yaml "$2"
}

truenas_wait_app_running() {
  local app_id="${1:?TrueNAS app id is required}"
  local timeout_seconds="${2:-600}"
  local poll_seconds="${3:-4}"
  local deadline state
  deadline=$((SECONDS + timeout_seconds))
  while ((SECONDS < deadline)); do
    state="$(truenas_app_state "${app_id}")"
    case "${state}" in
      RUNNING) return 0 ;;
      CRASHED | ERROR | MISSING)
        printf 'ERROR: %s converged to %s\n' "${app_id}" "${state}" >&2
        return 1
        ;;
    esac
    sleep "${poll_seconds}"
  done
  printf 'ERROR: %s did not reach RUNNING within %ss (state=%s)\n' \
    "${app_id}" "${timeout_seconds}" "$(truenas_app_state "${app_id}")" >&2
  return 1
}

truenas_dataset_query_by_id() {
  local dataset_id="${1:?TrueNAS dataset id is required}"
  midclt call pool.dataset.query "[[\"id\",\"=\",\"${dataset_id}\"]]"
}

truenas_nfs_share_count_for_path() {
  local share_path="${1:?TrueNAS NFS share path is required}"
  midclt call sharing.nfs.query |
    jq --arg path "${share_path}" '
      [
        .[]
        | select(
            (.path? == $path)
            or (((.paths? // []) | index($path)) != null)
          )
      ]
      | length
    '
}

truenas_docker_status() {
  midclt call docker.status 2>/dev/null |
    jq -r '.status // "UNKNOWN"'
}
