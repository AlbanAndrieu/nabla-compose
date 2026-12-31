#!/usr/bin/env bash
# Installe sur TrueNAS l'extension CrowdSec de Traefik, lue ensuite sans Internet.
#
# Le 30/12/2026, Traefik a redémarré avant le réseau : l'extension n'a pas pu être téléchargée,
# toutes les extensions ont été désactivées et les routes qui en dépendent ont répondu 404.
#
# Usage, sur TrueNAS : sudo bash scripts/truenas/install-traefik-bouncer-plugin.sh check|apply
# À lancer avant de redéployer Traefik, et après chaque changement de VERSION.
set -euo pipefail

VERSION=1.8.1
SHA256=4d9a5cc702ef9aadeb00954ed2c8db7d09cadf26ddec9766ebb1238b47429757
MODULE=github.com/maxlerebourg/crowdsec-bouncer-traefik-plugin
ROOT="${TRAEFIK_PLUGINS_ROOT:-/mnt/cpool/traefik/plugins-local}"
URL="${TRAEFIK_PLUGIN_URL:-https://${MODULE}/archive/refs/tags/v${VERSION}.tar.gz}"
target="${ROOT}/src/${MODULE}"

installed() { [ "$(cat "${target}/.nabla-sha256" 2>/dev/null)" = "${SHA256}" ] && [ -s "${target}/.traefik.yml" ]; }

case "${1:-}" in
  check)
    installed || { echo "DRIFT: extension ${VERSION} absente de ${target}"; exit 1; }
    echo "OK: extension ${VERSION} installée"
    ;;
  apply)
    if installed; then echo "OK: extension ${VERSION} déjà installée"; exit 0; fi
    mkdir -p "$(dirname "${target}")"
    work="$(mktemp -d -p "${ROOT}")"
    trap 'rm -rf -- "${work}"' EXIT
    curl -fsSL --max-time 60 -o "${work}/plugin.tgz" "${URL}"
    echo "${SHA256}  ${work}/plugin.tgz" | sha256sum --check --quiet
    mkdir "${work}/new"
    tar -xzf "${work}/plugin.tgz" -C "${work}/new" --strip-components=1 --no-same-owner
    echo "${SHA256}" > "${work}/new/.nabla-sha256"
    chmod -R u=rwX,go=rX "${work}/new"
    # L'ancienne version part dans le dossier temporaire, supprimé à la sortie.
    if [ -e "${target}" ]; then mv "${target}" "${work}/old"; fi
    mv "${work}/new" "${target}"
    echo "APPLIED: extension ${VERSION}, à charger en redéployant Traefik"
    ;;
  *) echo "usage: $0 check|apply" >&2; exit 2 ;;
esac
