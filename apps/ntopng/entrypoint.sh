#!/bin/sh
set -eu

secret_file="/run/secrets/ntopng_runtime_env"
password="$(sed -n 's/^NTOPNG_ADMIN_PASSWORD=//p' "${secret_file}" 2>/dev/null | tail -n 1)"
# The Vaultwarden renderer quotes dotenv values: strip one pair of outer quotes, never evaluate.
case "${password}" in
  \'*\') password=${password#\'} password=${password%\'} ;;
  \"*\") password=${password#\"} password=${password%\"} ;;
esac
if [ "${#password}" -lt 16 ]; then
  printf '%s\n' "NTOPNG_ADMIN_PASSWORD missing or shorter than 16 characters: refusing admin/admin" >&2
  exit 1
fi

# Redis keeps ntopng users and preferences: the bind-mounted host directory
# must belong to the image's redis user or every write fails after a BGSAVE error.
chown -R redis:redis /var/lib/redis
# The RRD tmpfs mounts start empty and root-owned; ntopng drops to ntopng:ntop.
chown ntopng:ntop /var/lib/ntopng/0 /var/lib/ntopng/-1
/etc/init.d/redis-server start >/dev/null
tries=0
until redis-cli ping >/dev/null 2>&1; do
  tries=$((tries + 1))
  [ "${tries}" -lt 30 ] || { printf '%s\n' "local Redis did not start" >&2; exit 1; }
  sleep 1
done

# ntopng writes admin/admin only when this key is absent (Redis::setDefaults):
# set the Vaultwarden password first, so the UI is never reachable with the default.
hash="$(printf '%s' "${password}" | md5sum | cut -d ' ' -f 1)"
unset password
redis-cli SET ntopng.user.admin.password "${hash}" >/dev/null
redis-cli SET ntopng.prefs.admin_password_changed 1 >/dev/null
unset hash
# setDefaults also skips the rest of the admin user, so write it here: without
# group, admin logs in but is not an administrator (REST writes refused, 28/11).
redis-cli SET ntopng.user.admin.group administrator >/dev/null
redis-cli SETNX ntopng.user.admin.full_name "ntopng Administrator" >/dev/null
redis-cli SETNX ntopng.user.admin.allowed_nets "0.0.0.0/0,::/0" >/dev/null
# Flow alerts (unidirectional traffic, TCP no data, probing on br0) reached ~700/s and filled
# the /var/lib/ntopng/0 tmpfs in 13 minutes (27/11): the SQLite store is only pruned hourly.
# Flow scores are still computed and host alerts stay on.
redis-cli SET ntopng.prefs.emit_flow_alerts 0 >/dev/null

# The R7000 leases the whole LAN (.1 is itself): DHCP clients are then identified by MAC
# (Local Broadcast Domain Hosts Identifier preference). ifid 0 is br0, the only interface.
redis-cli SET ntopng.prefs.ifid_0.dhcp_ranges "172.17.0.2-172.17.0.254" >/dev/null

# Time series: InfluxDB (TrueNAS App influxdb, bucket "ntopng", 30 days) once
# NTOPNG_INFLUXDB_PASSWORD is in the secret (scripts/ntopng/control.sh apply, then
# scripts/truenas/bootstrap-ntopng-influxdb.sh); RRD in the tmpfs otherwise.
influx_password="$(sed -n 's/^NTOPNG_INFLUXDB_PASSWORD=//p' "${secret_file}" 2>/dev/null | tail -n 1)"
case "${influx_password}" in
  \'*\') influx_password=${influx_password#\'} influx_password=${influx_password%\'} ;;
  \"*\") influx_password=${influx_password#\"} influx_password=${influx_password%\"} ;;
esac
if [ -n "${influx_password}" ]; then
  # InfluxDB publishes 127.0.0.1:31055 only; ntopng shares the host network.
  redis-cli SET ntopng.prefs.ts_post_data_url "http://127.0.0.1:31055" >/dev/null
  redis-cli SET ntopng.prefs.influx_dbname ntopng >/dev/null
  redis-cli SET ntopng.prefs.influx_auth_enabled 1 >/dev/null
  redis-cli SET ntopng.prefs.influx_username ntopng >/dev/null
  # -x reads the value from stdin: the password never reaches a command line.
  printf '%s' "${influx_password}" | redis-cli -x SET ntopng.prefs.influx_password >/dev/null
  redis-cli SET ntopng.prefs.timeseries_driver influxdb >/dev/null
else
  redis-cli SET ntopng.prefs.timeseries_driver rrd >/dev/null
fi
unset influx_password

# abuse.ch serves URLhaus and ThreatFox exports only with an Auth-Key in the URL path since
# 21/10/2026: the legacy hostfile URLs answer 410. The keyed URLs (from the logged-in API pages
# of urlhaus.abuse.ch and threatfox.abuse.ch) are secrets; a custom list with the builtin name
# replaces the builtin one, and disables it while the URL is absent.
abuse_list() { # NAME FILE SECRET_FIELD
  url="$(sed -n "s/^$3=//p" "${secret_file}" 2>/dev/null | tail -n 1)"
  case "${url}" in
    \'*\') url=${url#\'} url=${url%\'} ;;
    \"*\") url=${url#\"} url=${url%\"} ;;
  esac
  enabled=true
  # Only a plain https URL goes into the JSON: anything else would need escaping.
  if ! printf '%s' "${url}" | grep -Eq '^https://[A-Za-z0-9.-]+\.abuse\.ch/[A-Za-z0-9._/-]+$'; then
    url="https://$2.abuse.ch/" enabled=false
  fi
  list="/usr/share/ntopng/httpdocs/misc/lists/custom/$2.list"
  ( umask 027
    printf '{"name":"%s","format":"hosts","enabled":%s,"update_interval":86400,"url":"%s","category":"malware"}\n' \
      "$1" "${enabled}" "${url}" >"${list}" )
  chown root:ntop "${list}"
  unset url
}
abuse_list "Abuse.ch URLhaus" urlhaus NTOPNG_URLHAUS_HOSTFILE_URL
abuse_list "ThreatFox" threatfox NTOPNG_THREATFOX_HOSTFILE_URL
exec ntopng /etc/ntopng/nabla.conf
