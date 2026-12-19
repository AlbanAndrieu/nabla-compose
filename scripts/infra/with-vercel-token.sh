#!/usr/bin/env bash
# Exécute une commande avec VERCEL_API_TOKEN lu dans Vaultwarden (élément
# `nabla/prod/vercel`, champ `VERCEL_TOKEN`), sans jamais l'écrire ni l'afficher.
# Usage : bw-session run scripts/infra/with-vercel-token.sh <commande> [args...]
# Ex.   : bw-session run scripts/infra/with-vercel-token.sh \
#           scripts/infra/terragrunt-safe.sh infrastructure/vercel-waf plan
set -euo pipefail

if (($# < 1)); then
  echo "usage: bw-session run $0 <commande> [args...]" >&2
  exit 2
fi

token="$(bw get item "nabla/prod/vercel" --raw 2>/dev/null |
  jq -r '[.fields[]? | select(.name == "VERCEL_TOKEN") | .value][0] // empty')"
if [[ -z "${token}" ]]; then
  echo "VERCEL_TOKEN introuvable dans nabla/prod/vercel (session Vaultwarden déverrouillée ?)" >&2
  exit 1
fi

export VERCEL_API_TOKEN="${token}"
unset token
exec "$@"
