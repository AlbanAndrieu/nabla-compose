#!/bin/sh
set -eu

RULE_FILE="${SURICATA_RULE_FILE:-/var/lib/suricata/rules/suricata.rules}"
RULE_DIR="${RULE_FILE%/*}"
UPDATE_TIMEOUT_SECONDS="${SURICATA_UPDATE_TIMEOUT_SECONDS:-120}"

case "${UPDATE_TIMEOUT_SECONDS}" in
  ''|*[!0-9]*)
    printf 'ERROR: SURICATA_UPDATE_TIMEOUT_SECONDS must be a positive integer\n' >&2
    exit 1
    ;;
esac

if [ "${UPDATE_TIMEOUT_SECONDS}" -lt 1 ]; then
  printf 'ERROR: SURICATA_UPDATE_TIMEOUT_SECONDS must be greater than zero\n' >&2
  exit 1
fi

mkdir -p "${RULE_DIR}"
if [ ! -w "${RULE_DIR}" ]; then
  printf 'ERROR: Suricata rule directory is not writable: %s\n' "${RULE_DIR}" >&2
  exit 1
fi

if [ ! -s "${RULE_FILE}" ]; then
  printf 'Suricata rules are missing; bootstrapping with suricata-update (timeout=%ss)...\n' \
    "${UPDATE_TIMEOUT_SECONDS}"

  python3 - "${UPDATE_TIMEOUT_SECONDS}" <<'PY'
import subprocess
import sys

timeout = int(sys.argv[1])
try:
    result = subprocess.run(
        ["suricata-update", "--no-test", "--no-reload"],
        check=False,
        timeout=timeout,
    )
except subprocess.TimeoutExpired:
    print(
        f"ERROR: suricata-update exceeded the {timeout}s bootstrap timeout",
        file=sys.stderr,
    )
    raise SystemExit(124)
except OSError as exc:
    print(f"ERROR: failed to execute suricata-update: {exc}", file=sys.stderr)
    raise SystemExit(1)
raise SystemExit(result.returncode)
PY
fi

if [ ! -s "${RULE_FILE}" ]; then
  printf 'ERROR: Suricata rule bootstrap did not produce %s\n' "${RULE_FILE}" >&2
  exit 1
fi

printf 'Suricata rules ready: %s\n' "${RULE_FILE}"

# The image ships /etc/logrotate.d/suricata but nothing runs it (/etc/cron.daily is empty):
# eve.json reached 75 GB and stats.log 7 GB (29/11/2026). Check hourly, rotate daily or past
# 1 GB, keep 7. No compression: /mnt/cpool is ZFS lz4. Rotated names (eve.json.1) no longer
# match Alloy's /var/log/suricata/*.json glob, so nothing is ingested twice into Loki.
cat >/etc/logrotate.d/suricata <<'EOF'
/var/log/suricata/*.log /var/log/suricata/*.json {
    su suricata suricata
    daily
    maxsize 1G
    rotate 7
    missingok
    notifempty
    nocompress
    sharedscripts
    postrotate
        suricatasc -c reopen-log-files >/dev/null
    endscript
}
EOF
printf '%s\n' '17 * * * * root /usr/sbin/logrotate /etc/logrotate.d/suricata' >/etc/cron.d/nabla-logrotate
chmod 0644 /etc/logrotate.d/suricata /etc/cron.d/nabla-logrotate

exec /docker-entrypoint.sh "$@"
