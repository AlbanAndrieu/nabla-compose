#!/usr/bin/env bash
# Read-only probe of an Overkiz-based io-homecontrol gateway: Somfy TaHoma or
# Connexoon, or an operator-branded box such as the Flexom (Ubiant, Bouygues
# Immobilier) gateway in the electrical panel. It answers one question: is
# there evidence of an Overkiz local API, or should we test the official cloud
# integration first? No result alone authorizes re-pairing or replacement.
#
#   bash scripts/truenas/diagnose-homeassistant-overkiz.sh --host <private-ipv4>
#   bash scripts/truenas/diagnose-homeassistant-overkiz.sh --discover
#
# Without credentials: mDNS discovery (same network segment only), TCP
# reachability, TLS certificate issuer hint and the HTTP status of the local API
# version endpoint. HTTP 200/401/403 is a candidate, not proof of a usable
# local API or of Flexom compatibility. Without the Overkiz root CA, that single
# unauthenticated status probe skips certificate verification: nothing secret
# is sent and only the status code is read.
#
# Optional explicit --inventory: root:root 600 env file ${NABLA_OVERKIZ_SECRETS_FILE}
# (default /mnt/cpool/secrets/runtime/homeassistant/overkiz.env) holding
# OVERKIZ_TOKEN, plus NABLA_OVERKIZ_CA_FILE (Overkiz root CA whose fingerprint
# the operator checked) and NABLA_OVERKIZ_TLS_NAME (certificate name, e.g.
# gateway-XXXX-XXXX-XXXX.local). The token is only sent over verified TLS.
# The inventory prints counts by known protocol only, never labels or
# device URLs. GET requests only: nothing changes on the gateway.
set +x # never trace token material
set -euo pipefail

usage() {
  echo 'Usage: bash scripts/truenas/diagnose-homeassistant-overkiz.sh [--check] [--discover] [--host <private-ipv4> [--inventory]]'
}

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../lib/diagnostic-ui.sh
source "${SCRIPT_DIR}/../lib/diagnostic-ui.sh"
# shellcheck source=../lib/probe.sh
source "${SCRIPT_DIR}/../lib/probe.sh"
# shellcheck source=../lib/secrets.sh
source "${SCRIPT_DIR}/../lib/secrets.sh"

HOST=""
DISCOVER=0
INVENTORY=0
while (($# > 0)); do
  case "$1" in
  --check) shift ;;
  --discover)
    DISCOVER=1
    shift
    ;;
  --inventory)
    INVENTORY=1
    shift
    ;;
  --host)
    [[ $# -ge 2 ]] || {
      usage >&2
      exit 2
    }
    HOST="$2"
    shift 2
    ;;
  -h | --help)
    usage
    exit 0
    ;;
  *)
    usage >&2
    exit 2
    ;;
  esac
done
[[ -n "${HOST}" || "${DISCOVER}" == 1 ]] || {
  usage >&2
  exit 2
}
# Restrict the probe to a single operator-confirmed RFC1918 IPv4 address.
# Discovery only lists candidates, never selects a gateway automatically.
private_ipv4() {
  local a b c d
  [[ "$1" =~ ^(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})$ ]] || return 1
  IFS=. read -r a b c d <<<"$1"
  ((a <= 255 && b <= 255 && c <= 255 && d <= 255)) || return 1
  ((a == 10 || (a == 172 && b >= 16 && b <= 31) || (a == 192 && b == 168)))
}
if [[ -n "${HOST}" ]] && ! private_ipv4 "${HOST}"; then
  echo 'ERROR --host must be a private IPv4 address confirmed by the operator' >&2
  exit 2
fi
if ((INVENTORY)) && [[ -z "${HOST}" ]]; then
  echo 'ERROR --inventory requires an explicit --host' >&2
  exit 2
fi
for cmd in curl openssl jq timeout; do
  command -v "${cmd}" >/dev/null 2>&1 || {
    printf 'ERROR missing=%s\n' "${cmd}" >&2
    exit 2
  }
done
diag_ui_init "${DIAG_COLOR:-auto}" "${DIAG_ICONS:-auto}" || exit 2

SECRETS_FILE="${NABLA_OVERKIZ_SECRETS_FILE:-/mnt/cpool/secrets/runtime/homeassistant/overkiz.env}"
CA_FILE="${NABLA_OVERKIZ_CA_FILE:-}"
TLS_NAME="${NABLA_OVERKIZ_TLS_NAME:-}"
API_PATH=/enduser-mobile-web/1/enduserAPI
declare -A OPEN=()
OVERKIZ_HW=0
LOCAL_API=0
AUTHENTICATED=0

diag_section '1/4' 'Discovery (mDNS, same network segment only)'
if ((DISCOVER == 0)) && [[ -n "${HOST}" ]]; then
  diag_info 'Discovery skipped: --host given (add --discover to browse mDNS too)'
elif command -v avahi-browse >/dev/null 2>&1; then
  found=0
  for service in _kizboxdev._tcp _kizbox._tcp; do
    results="$(timeout 12 avahi-browse --resolve --parsable --terminate "${service}" 2>/dev/null | grep '^=' || true)"
    while IFS=';' read -r _ _ _ _ _ _ _ address port _; do
      private_ipv4 "${address}" || continue
      [[ "${port}" =~ ^[0-9]{1,5}$ ]] || continue
      found=1
      # No mDNS host/TXT data or gateway PIN in shareable output.
      printf 'mdns service=%s address=%s port=%s\n' "${service}" "${address}" "${port}"
    done <<<"${results}"
  done
  ((found)) || diag_info 'No Overkiz announcement here: mDNS is segment-local; check current router DHCP leases'
else
  diag_info 'avahi-browse not installed: discovery skipped (use --host with the DHCP lease address)'
fi
if [[ -z "${HOST}" ]]; then
  diag_info 'Discovery only: confirm gateway identity in current router DHCP leases, then pass --host <private-ipv4>'
  printf 'verdict=DISCOVERY_ONLY\n'
  diag_summary
  exit 0
fi
printf 'target=%s\n' "${HOST}"

diag_section '2/4' 'TCP reachability'
for port in 80 443 8443; do
  if probe_tcp_success "${HOST}" "${port}" 3; then
    OPEN[${port}]=1
    printf 'tcp=%s open\n' "${port}"
  else
    printf 'tcp=%s closed-or-filtered\n' "${port}"
  fi
done
if ((${#OPEN[@]} == 0)); then
  diag_fail 'No TCP reachability observed on 80/443/8443 from this vantage (not proof of DOWN)'
fi

diag_section '3/4' 'TLS certificate hint (no subject, PIN or serial output)'
for port in 8443 443; do
  [[ "${OPEN[${port}]:-0}" == 1 ]] || continue
  sni=()
  [[ "${TLS_NAME}" =~ ^[A-Za-z0-9.-]+$ ]] && sni=(-servername "${TLS_NAME}")
  cert="$(timeout 8 openssl s_client -connect "${HOST}:${port}" "${sni[@]}" </dev/null 2>/dev/null |
    openssl x509 2>/dev/null || true)"
  if [[ -z "${cert}" ]]; then
    diag_warn "Port ${port}: no TLS certificate presented"
    continue
  fi
  # Certificate presentation alone is not trust validation. Never print raw
  # subject/issuer, which may contain a serial number or account identifier.
  if openssl x509 -noout -issuer <<<"${cert}" 2>/dev/null | grep -qi overkiz; then
    OVERKIZ_HW=1
    printf 'tls_port=%s issuer_overkiz_hint=yes\n' "${port}"
  else
    printf 'tls_port=%s issuer_overkiz_hint=no\n' "${port}"
  fi
done

diag_section '4/4' 'Overkiz local API (developer mode)'
token=''
if ((INVENTORY)); then
  if secrets_assert_file "${SECRETS_FILE}" OVERKIZ_TOKEN; then
    token="$(secrets_get_value "${SECRETS_FILE}" OVERKIZ_TOKEN || true)"
    if [[ -z "${token}" || "${token}" == *[$'\r\n']* ]]; then
      diag_fail 'Inventory token missing or malformed'
      token=''
    fi
  else
    diag_fail "${SECRETS_FILE} is unsafe or malformed (expected root:root 600 with OVERKIZ_TOKEN=)"
  fi
fi
verified=0
if ((INVENTORY)) || [[ -n "${CA_FILE}${TLS_NAME}" ]]; then
  if [[ -r "${CA_FILE}" && "${TLS_NAME}" =~ ^[A-Za-z0-9.-]+$ ]]; then
    verified=1
  else
    diag_fail 'Verified TLS needs both a readable NABLA_OVERKIZ_CA_FILE and a valid NABLA_OVERKIZ_TLS_NAME'
  fi
fi
if [[ "${OPEN[8443]:-0}" == 1 ]]; then
  if ((verified)); then
    tls=(--cacert "${CA_FILE}" --resolve "${TLS_NAME}:8443:${HOST}")
    base="https://${TLS_NAME}:8443${API_PATH}"
  else
    tls=(--insecure)
    base="https://${HOST}:8443${API_PATH}"
  fi
  if ! code="$(curl --disable --noproxy '*' --silent --output /dev/null --write-out '%{http_code}' --connect-timeout 3 --max-time 8 \
    "${tls[@]}" "${base}/apiVersion" 2>/dev/null)"; then
    code=000
  fi
  tls_verified=no
  if ((verified)) && [[ "${code}" =~ ^[1-5][0-9]{2}$ ]]; then tls_verified=yes; fi
  printf 'local_api_probe http=%s tls_verified=%s\n' "${code:-000}" "${tls_verified}"
  case "${code}" in
  200 | 401 | 403)
    LOCAL_API=1
    diag_info 'Candidate local API response: authentication and gateway compatibility not proven'
    ;;
  404) diag_warn 'HTTPS on 8443 without the local API path' ;;
  *) diag_warn "Local API probe returned HTTP ${code:-000}" ;;
  esac
  if ((LOCAL_API)) && [[ -n "${token}" ]]; then
    if ((verified)); then
      if response="$(curl --disable --noproxy '*' --fail --silent --connect-timeout 3 --max-time 15 --max-filesize 2097152 --write-out '\n%{http_code}' "${tls[@]}" \
        --header @<(secrets_curl_headers Authorization "Bearer ${token}") "${base}/setup/devices")" && [[ "${response##*$'\n'}" == 200 ]]; then
        devices="${response%$'\n'*}"
        # Accept only the expected JSON array; print neither device URLs nor
        # arbitrary strings from the remote response.
        if jq -se 'length == 1 and (.[0] | type == "array" and all(.[]; type == "object" and (.deviceURL | type == "string")))' >/dev/null 2>&1 <<<"${devices}"; then
          jq -r '
            def protocol: (.deviceURL | split(":")[0] | ascii_downcase) as $p |
              if (["enocean","io","rts","zigbee","zwave","modbus","internal"] | index($p)) != null then $p else "other" end;
            "device_count=\(length)", (map(protocol) | group_by(.)[] | "protocol=\(.[0]) devices=\(length)")
          ' <<<"${devices}"
          AUTHENTICATED=1
          diag_ok 'Token accepted: device inventory read locally over verified TLS'
        else
          diag_fail 'Unexpected inventory schema; local API not verified'
        fi
      else
        diag_fail 'Token rejected or inventory unreadable'
      fi
    else
      diag_warn 'Token not sent: set NABLA_OVERKIZ_CA_FILE and NABLA_OVERKIZ_TLS_NAME for verified TLS first'
    fi
  fi
elif ((${#OPEN[@]} > 0)); then
  diag_info 'Port 8443 not reachable: no evidence for a local API from this vantage'
else
  diag_unknown 'Local API not checked: gateway unreachable'
fi

diag_section '' 'Verdict'
if ((AUTHENTICATED)); then
  printf 'verdict=AUTHENTICATED_INVENTORY\n'
  diag_info 'Local inventory confirmed; HA integration/model support and entity readback still need testing'
elif ((LOCAL_API)); then
  printf 'verdict=LOCAL_API_CANDIDATE\n'
  diag_info 'Test official Flexom cloud integration first; local API requires documented support and verified authentication'
elif ((OVERKIZ_HW)); then
  printf 'verdict=OVERKIZ_CERT_HINT_ONLY\n'
  diag_warn 'Certificate issuer suggests Overkiz; no usable local API proven. Test official cloud integration without re-pairing'
else
  printf 'verdict=UNVERIFIED\n'
  diag_unknown 'Not identified as an Overkiz gateway at this address'
fi
if ((INVENTORY && ! AUTHENTICATED)); then
  diag_fail 'Requested local inventory not verified'
fi

diag_summary
((DIAG_FAILURES == 0))
