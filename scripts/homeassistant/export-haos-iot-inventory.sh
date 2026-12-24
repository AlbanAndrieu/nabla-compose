#!/usr/bin/env bash
# Private read-only projection of the HAOS device registry for a NetBox review.
# Run in official HAOS Terminal app via Ingress. No API credentials, no writes
# to HA registries, no NetBox calls, no scans, no device control.
set +x
set -euo pipefail

scope=''
output=''
check_only=0
# Official HA integrations for already requested devices; a domain does not
# establish its radio or network protocol. Additional domains are explicit.
domains=(overkiz zha enocean mqtt hue roborock samsungtv)
usage() {
  echo 'Usage: bash export-haos-iot-inventory.sh --scope <stable-ha-instance-slug> [--domain <approved-ha-domain>] [--check | --output <new-private-file.json>]'
}
while (($#)); do
  case "$1" in
  --scope | --output)
    [[ $# -ge 2 ]] || {
      usage >&2
      exit 2
    }
    if [[ "$1" == --scope ]]; then scope="$2"; else output="$2"; fi
    shift 2
    ;;
  --domain)
    if [[ $# -lt 2 || ! "$2" =~ ^[a-z][a-z0-9_]{0,62}$ ]]; then
      usage >&2
      exit 2
    fi
    domains+=("$2")
    shift 2
    ;;
  --check)
    check_only=1
    shift
    ;;
  --help | -h)
    usage
    exit 0
    ;;
  *)
    usage >&2
    exit 2
    ;;
  esac
done
if ((check_only)) && [[ -n "${output}" ]]; then
  echo 'ERROR --check and --output are mutually exclusive' >&2
  exit 2
fi
# Stable, operator-assigned namespace. Do not reuse it for independent HA
# installations; it is not an IP address, account or household name.
[[ "${scope}" =~ ^[a-z][a-z0-9-]{0,39}$ ]] || {
  usage >&2
  exit 2
}
command -v jq >/dev/null 2>&1 || {
  echo 'ERROR jq required in HAOS Terminal' >&2
  exit 2
}
config_dir="${NABLA_HAOS_CONFIG_DIR:-/config}"
devices="${config_dir}/.storage/core.device_registry"
entries="${config_dir}/.storage/core.config_entries"
[[ -r "${devices}" && -r "${entries}" ]] || {
  echo 'inventory=NOT_VERIFIED (finish onboarding and add integrations)' >&2
  exit 1
}
# The .storage format is internal, not a public API. Validate the expected
# structure and fail closed on schema drift, duplicate IDs or malformed data.
# Don't include integration .data, names, locations, network/physical
# identifiers, serials, entity state, tokens, or arbitrary other raw fields.
domain_json="$(printf '%s\n' "${domains[@]}" | jq -Rsc 'split("\n") | map(select(length > 0)) | unique')"
if ! manifest="$(jq -ce -n --arg scope "${scope}" --argjson approved_domains "${domain_json}" --slurpfile devices "${devices}" --slurpfile entries "${entries}" '
  def opaque_id: type == "string" and test("^[a-f0-9]{32}$");
  def safe_text: if type == "string" and length <= 200 and length > 0 then . else null end;
  def known_domain: . as $domain | ($approved_domains | index($domain)) != null;
  def source_ref($id): "ha:" + $scope + ":" + $id;
  def unique_ids($items): ($items | length) == ($items | unique | length);
  if ($devices | length) != 1 or ($entries | length) != 1 then error("invalid storage") else . end |
  ($devices[0].data.devices | select(type == "array")) as $d |
  ($entries[0].data.entries | select(type == "array")) as $e |
  if (all($d[]; type == "object" and (.id | opaque_id) and
      (.config_entries | type == "array" and all(.[]; type == "string")) and
      (.via_device_id == null or (.via_device_id | opaque_id))) and
      all($e[]; type == "object" and (.entry_id | type == "string") and (.domain | type == "string")) and
      unique_ids([$d[].id]) and unique_ids([$e[].entry_id])) | not
  then error("unsupported storage schema") else . end |
  ($e | map({key: .entry_id, value: .domain}) | from_entries) as $domains |
  ([$d[].id]) as $device_ids |
  if all($d[]; . as $device |
      all(.config_entries[]; length > 0 and $domains[.] != null) and
      (.via_device_id == null or
        (.via_device_id != .id and (.via_device_id as $parent | $device_ids | index($parent) != null)))) | not
  then error("inconsistent registry identity") else . end |
  {
    schema_version: 1,
    source: "homeassistant-device-registry",
    source_scope: $scope,
    generated_at: (now | todateiso8601),
    devices: [
      $d[] | select(.entry_type != "service") |
      . as $device |
      [$device.config_entries[] | $domains[.] | select(known_domain)] | unique as $integrations |
      select($integrations | length > 0) |
      {
        source_ref: source_ref($device.id),
        parent_source_ref: (if $device.via_device_id == null then null else source_ref($device.via_device_id) end),
        integration_domains: $integrations,
        protocol_hint: (if $integrations == ["zha"] then "zigbee" elif $integrations == ["enocean"] then "enocean" else "unknown" end),
        manufacturer: ($device.manufacturer | safe_text),
        model: ($device.model | safe_text),
        model_id: ($device.model_id | safe_text),
        hardware_version: ($device.hw_version | safe_text),
        firmware_version: ($device.sw_version | safe_text),
        registry_enabled: ($device.disabled_by == null),
        registration: "REVIEW_REQUIRED"
      }
    ] | sort_by(.source_ref)
  }
' 2>/dev/null)"; then
  echo 'inventory=NOT_VERIFIED (unsupported registry schema; inspect locally)' >&2
  exit 1
fi

if [[ -n "${output}" ]]; then
  # Only a new file, mode 0600. Never overwrite another inventory or follow
  # an existing symlink. The caller chooses a private directory on HAOS.
  if [[ "${output}" != *.json || -e "${output}" || -L "${output}" ]]; then
    echo 'ERROR output must be a new .json file' >&2
    exit 2
  fi
  umask 077
  if ! (
    set -o noclobber
    printf '%s\n' "${manifest}" >"${output}"
  ) 2>/dev/null; then
    echo 'ERROR private inventory could not be written' >&2
    exit 1
  fi
  echo 'inventory=PRIVATE_EXPORT_CREATED'
else
  echo 'inventory=CHECK_ONLY'
fi
# Only counts are safe to share. Registration is never automatic.
jq -r '"candidate_devices=\(.devices | length)",
  (.devices | group_by(.protocol_hint)[] | "protocol_hint=\(.[0].protocol_hint) candidates=\(length)"),
  "registration=REVIEW_REQUIRED"' <<<"${manifest}"
