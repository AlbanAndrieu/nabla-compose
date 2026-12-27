#!/usr/bin/env bash
# Build-time only: install pinned extension and fixture packages without upgrading the base.
set -euo pipefail
export LC_ALL=C DEBIAN_FRONTEND=noninteractive
stage="${1:?server or qualification required}"
expected="${2:-}"
case "${stage}" in
  server)
    packages=(postgresql-18-pg-gvm=22.6.18-1.pgdg13+2)
    inventory=/usr/local/share/pg-gvm/packages.tsv
    ;;
  qualification)
    packages=(postgresql-18-pgtap=1.3.4-2.pgdg13+1 libtap-parser-sourcehandler-pgtap-perl=3.37-1)
    inventory=/qualification/packages.tsv
    ;;
  *) exit 2 ;;
esac
[[ -z "${expected}" || "${expected}" =~ ^[0-9a-f]{64}$ ]] || exit 2
[[ "$(dpkg --print-architecture)" == amd64 ]]
[[ "$(dpkg-query -W -f="\${Version}" postgresql-18)" == 18.7-1.pgdg13+5 ]]
[[ "$(/usr/lib/postgresql/18/bin/pg_config --pkglibdir)" == /usr/lib/postgresql/18/lib ]]
[[ "$(/usr/lib/postgresql/18/bin/pg_config --sharedir)" == /usr/share/postgresql/18 ]]
work="$(mktemp -d)"
trap 'rm -rf -- "${work}"' EXIT
inventory_now() {
  dpkg-query -W -f="\${binary:Package}\t\${Version}\n" | sort
}
inventory_now > "${work}/before.tsv"
# --no-upgrade only protects explicit package arguments; APT can still upgrade
# dependencies. Hold all preinstalled packages not already held, then restore
# their original selections. A conflict fails instead of changing PostgreSQL.
dpkg --get-selections | awk '$2 == "install" {print $1}' > "${work}/new-holds"
xargs -r apt-mark hold < "${work}/new-holds" >/dev/null
apt-get update
apt-get install -y --no-install-recommends --no-upgrade --no-remove "${packages[@]}"
xargs -r apt-mark unhold < "${work}/new-holds" >/dev/null
install -d "$(dirname -- "${inventory}")"
inventory_now > "${inventory}"
comm -23 "${work}/before.tsv" "${inventory}" > "${work}/changed.tsv"
if [[ -s "${work}/changed.tsv" ]]; then
  echo "PG_GVM_BUILD_REFUSED: preinstalled package versions changed" >&2
  cat "${work}/changed.tsv" >&2
  exit 1
fi
[[ "$(dpkg-query -W -f="\${Version}" postgresql-18)" == 18.7-1.pgdg13+5 ]]
[[ -f /usr/share/postgresql/18/extension/pg-gvm.control ]]
ldd /usr/lib/postgresql/18/lib/libpg-gvm.so > "${work}/ldd"
if grep -F 'not found' "${work}/ldd"; then exit 1; fi
if [[ "${stage}" == qualification ]]; then
  [[ -f /usr/share/postgresql/18/extension/pgtap.control ]]
fi
if [[ -n "${expected}" ]]; then
  printf '%s  %s\n' "${expected}" "${inventory}" | sha256sum --check --status
fi
rm -rf /var/lib/apt/lists/*
