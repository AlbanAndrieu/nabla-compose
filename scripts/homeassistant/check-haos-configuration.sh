#!/usr/bin/env bash
# Run INSIDE HAOS (official Terminal & SSH app, via Ingress), not on TrueNAS.
# Read-only version, Supervisor health and integration registration checks.
# Never output configuration entries, API tokens, entity IDs or device names.
set +x # never trace Supervisor responses
set -euo pipefail

expect_overkiz=0
validate_config=0
usage() {
  echo 'Usage: bash check-haos-configuration.sh [--check] [--expect-overkiz] [--validate-config]'
}
while (($#)); do
  case "$1" in
  --check) ;;
  --expect-overkiz) expect_overkiz=1 ;;
  --validate-config) validate_config=1 ;;
  --help | -h)
    usage
    exit 0
    ;;
  *)
    usage >&2
    exit 2
    ;;
  esac
  shift
done
for cmd in ha jq timeout; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    printf 'ERROR missing=%s (run in official HAOS Terminal app)\n' "${cmd}" >&2
    exit 2
  fi
done

failures=0
# Supervisor CLI raw responses contain URLs and host information. Filter locally,
# and suppress CLI errors (which may include configuration data).
read_info() {
  timeout 30 ha "$@" --raw-json --no-progress 2>/dev/null |
    jq -ce 'select(.result == "ok" and (.data | type == "object")) | .data' 2>/dev/null
}
version() {
  jq -er '.version | select(type == "string" and test("^[0-9]+(\\.[0-9]+){0,3}([a-z0-9.-]{0,20})?$"))' 2>/dev/null
}

for component in os supervisor core; do
  if info="$(read_info "${component}" info)" && release="$(version <<<"${info}")"; then
    printf '%s_version=%s\n' "${component}" "${release}"
    if [[ "${component}" == supervisor ]]; then
      if jq -e '.healthy == true and .supported == true' >/dev/null <<<"${info}"; then
        echo 'supervisor_health=HEALTHY_SUPPORTED'
      else
        echo 'supervisor_health=NOT_VERIFIED'
        failures=$((failures + 1))
      fi
    fi
  else
    printf '%s_version=NOT_VERIFIED\n' "${component}"
    failures=$((failures + 1))
  fi
done

if ((validate_config)); then
  # Supported CLI validation job, no restart. Do not disclose raw error output.
  if timeout 180 ha core check --no-progress >/dev/null 2>&1; then
    echo 'core_config=VALID'
  else
    echo 'core_config=NOT_VERIFIED (inspect locally in HA)'
    failures=$((failures + 1))
  fi
else
  echo 'core_config=NOT_RUN (optional --validate-config)'
fi

# In the official Terminal app /config maps to the guest's HA configuration.
# Read the registries only, do not edit or copy them. Registration is not a
# successful gateway request, live sensor reading or device compatibility proof.
config_dir="${NABLA_HAOS_CONFIG_DIR:-/config}"
entries="${config_dir}/.storage/core.config_entries"
entities="${config_dir}/.storage/core.entity_registry"
if [[ -r "${entries}" && -r "${entities}" ]] &&
  counts="$(jq -er -n --slurpfile entries "${entries}" --slurpfile entities "${entities}" '
    def identifier: type == "string" and length > 0;
    def unique_ids: length == (unique | length);
    if ($entries | length) != 1 or ($entities | length) != 1
    then error("unsupported registry schema") else . end |
    ($entries[0].data.entries | select(type == "array")) as $e |
    ($entities[0].data.entities | select(type == "array")) as $r |
    if (all($e[]; type == "object" and (.entry_id | identifier) and
        (.domain | identifier)) and
        all($r[]; type == "object" and (.entity_id | identifier) and
          (.config_entry_id == null or (.config_entry_id | identifier))) and
        ([$e[].entry_id] | unique_ids) and ([$r[].entity_id] | unique_ids)) | not
    then error("unsupported registry schema") else . end |
    ([$e[].entry_id]) as $entry_ids |
    if all($r[]; .config_entry_id == null or
        (.config_entry_id as $id | $entry_ids | index($id) != null)) | not
    then error("inconsistent registry identity") else . end |
    ["overkiz", "enocean", "zha", "mqtt"][] as $domain |
    [$e[] | select(.domain == $domain and .disabled_by == null) | .entry_id | select(type == "string")] as $ids |
    [$r[] | select(.disabled_by == null and (.config_entry_id as $id | $ids | index($id) != null))] as $enabled |
    "domain=\($domain) enabled_entries=\($ids | length) enabled_entities=\($enabled | length)"
  ' 2>/dev/null)"; then
  printf '%s\n' "${counts}"
  if grep -Eq '^domain=overkiz enabled_entries=[1-9][0-9]* enabled_entities=[1-9][0-9]*$' <<<"${counts}"; then
    echo 'overkiz_registration=PRESENT'
  else
    echo 'overkiz_registration=NOT_VERIFIED'
    if ((expect_overkiz)); then failures=$((failures + 1)); fi
  fi
else
  echo 'integration_registration=NOT_VERIFIED (finish onboarding)'
  failures=$((failures + 1))
fi

# This cannot establish that backups are encrypted/restorable or that an
# entity is live. These require the operator's UI/isolated restore evidence.
echo 'backup_restore=NOT_VERIFIED (configure encrypted backups and test restore in UI)'
echo 'radio_readback=NOT_VERIFIED (observe a sensor and non-critical blind in UI)'
((failures == 0))
