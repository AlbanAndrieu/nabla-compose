#!/usr/bin/env bash
# Enrol YubiKeys for the homelab kill switch (HMAC-SHA1 challenge-response).
#
# Model-1: the verifier (kill-switch.py disarm) stores each key's HMAC secret and
# recomputes the expected response, like pam_yubico. So this programs the slot with
# a known 20-byte secret and appends that secret, one line per key, to the
# workstation-local unlock file taken from config/truenas/kill-switch.yml.
# The secret is never printed; the round trip is verified before it is stored.
#
# Runs on the operator workstation (needs ykman, ykchalresp, python3), where the
# YubiKey, ykchalresp and the disarm process all live.
#
# Usage:
#   scripts/truenas/enroll-killswitch-yubikey.sh            # dry run (plan only)
#   scripts/truenas/enroll-killswitch-yubikey.sh --program  # actually enrol
#   scripts/truenas/enroll-killswitch-yubikey.sh --program --keys 2
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CONFIG="${REPO_ROOT}/config/truenas/kill-switch.yml"

keys=2
program=0
while [ $# -gt 0 ]; do
  case "$1" in
    --program) program=1 ;;
    --keys) shift; keys="${1:?--keys needs a number}" ;;
    -h | --help) sed -n '2,15p' "$0" | sed 's/^# \?//'; exit 0 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
  shift
done

# shortcut: line-parse two scalar fields from the fixed config block; switch to a
# YAML reader if that block ever nests or repeats the keys.
read_field() { grep -E "^[[:space:]]*${1}:" "${CONFIG}" | head -1 | sed "s/.*${1}:[[:space:]]*//;s/[[:space:]]*#.*//"; }
slot="$(read_field slot)"; slot="${slot:-2}"
expected_file="$(read_field expected_file)"
expected_file="${expected_file/#\~/${HOME}}"
[ -n "${expected_file}" ] || { echo "could not read unlock.expected_file from ${CONFIG}" >&2; exit 1; }

echo "Kill-switch YubiKey enrolment"
echo "  slot:          ${slot} (HMAC-SHA1 challenge-response, touch required)"
echo "  secret store:  ${expected_file} (chmod 600, never committed)"
echo "  keys to enrol: ${keys}"
if [ "${program}" -eq 0 ]; then
  echo
  echo "Dry run. Re-run with --program to generate secrets and write to the keys."
  exit 0
fi

need() { command -v "$1" >/dev/null 2>&1 || { echo "missing required tool: $1" >&2; exit 1; }; }
need ykman
need ykchalresp
need python3

umask 077
mkdir -p "$(dirname "${expected_file}")"
[ -s "${expected_file}" ] && echo "Note: $(grep -c . "${expected_file}") secret(s) already present; new keys are appended."

for n in $(seq 1 "${keys}"); do
  echo
  read -r -p "Insert YubiKey ${n} of ${keys} and press Enter (Ctrl-C to stop)... " _
  secret="$(python3 -c 'import secrets; print(secrets.token_hex(20))')"
  echo "Programming slot ${slot} (touch the key when it blinks)..."
  # shortcut: the secret is in argv here, so briefly visible in `ps` on this host
  # only; ykman has no stdin path for the key. Acceptable on the operator's own box.
  ykman otp chalresp --touch --force "${slot}" "${secret}" >/dev/null
  # Verify the round trip before trusting the key: the stored secret must
  # reproduce the key's response (same -x hex bytes the disarm hashes).
  challenge="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  echo "Verifying (touch the key again)..."
  resp="$(ykchalresp -"${slot}" -x "${challenge}" | tr -d '[:space:]')"
  expected="$(SECRET="${secret}" CHAL="${challenge}" python3 -c \
    'import os, hmac, hashlib; print(hmac.new(bytes.fromhex(os.environ["SECRET"]), bytes.fromhex(os.environ["CHAL"]), hashlib.sha1).hexdigest())')"
  if [ "${resp}" != "${expected}" ]; then
    echo "FAILED: key ${n} response did not match; nothing stored for it." >&2
    exit 1
  fi
  printf '%s\n' "${secret}" >> "${expected_file}"
  echo "Key ${n} enrolled and verified."
done

chmod 600 "${expected_file}"
echo
echo "Done. $(grep -c . "${expected_file}") key(s) enrolled in ${expected_file}."
echo "The kill switch now accepts any of these keys at disarm time."
