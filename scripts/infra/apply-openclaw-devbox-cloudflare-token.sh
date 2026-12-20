#!/usr/bin/env bash
# Jeton Cloudflare en lecture seule de la devbox OpenClaw, géré par OpenTofu
# (terraform/cloudflaretokens, ressource cloudflare_account_token.openclaw_devbox_readonly).
#   bw-session run bash scripts/infra/apply-openclaw-devbox-cloudflare-token.sh plan
#   bw-session run bash scripts/infra/apply-openclaw-devbox-cloudflare-token.sh apply   # code fusionné seulement
#   bw-session run bash scripts/infra/apply-openclaw-devbox-cloudflare-token.sh store   # range un jeton déjà créé
# `apply` crée le seul jeton ciblé, puis range sa valeur dans Vaultwarden et dans le
# secret Compose de la devbox sur TrueNAS (1001:1001 0400), sans jamais l'afficher.
# Amorçage : clé globale Cloudflare (droit de gérer les jetons de compte), le temps de
# la commande ; elle ne va ni dans un fichier, ni dans l'état.
set -euo pipefail
mode=${1:?usage: $0 plan|apply|store}
case "${mode}" in plan | apply | store) ;; *) echo "usage: $0 plan|apply|store" >&2; exit 2 ;; esac
: "${BW_SESSION:?lancer via bw-session run}"
cd "$(git rev-parse --show-toplevel)"

target=cloudflare_account_token.openclaw_devbox_readonly
unit=infrastructure/cloudflaretokens
item=nabla/prod/openclaw-devbox-cloudflare-readonly
remote=/mnt/cpool/secrets/runtime/openclaw-devbox/cloudflare_readonly_token
plan_file=devbox-readonly.tfplan

if [ "${mode}" = apply ] && [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/master)" ]; then
  echo "apply refusé : HEAD n'est pas origin/master (code non fusionné)" >&2
  exit 2
fi

bw sync >/dev/null
# Nom exact : `bw get item nabla/prod/cloudflare` trouve aussi nabla/prod/cloudflaretokens.
itemof() { bw list items --search "$1" | jq -e --arg n "$1" '[.[] | select(.name == $n)] | if length == 1 then .[0] else error("entrée ambiguë ou absente : " + $n) end'; }
fieldof() { itemof "$1" | jq -er --arg f "$2" '.fields[] | select(.name == $f).value'; }
# La clé globale s'accompagne de l'e-mail du compte : celui de l'identifiant du tableau de bord.
CLOUDFLARE_EMAIL=$(itemof dash.cloudflare.com | jq -er '.login.username')
CLOUDFLARE_API_KEY=$(fieldof nabla/prod/cloudflare CLOUDFLARE_GLOBAL_API_KEY_NABLA)
TF_VAR_state_passphrase=$(fieldof nabla/prod/cloudflaretokens TF_VAR_state_passphrase)
GARAGE_OPENTOFU_AWS_ACCESS_KEY_ID=$(fieldof nabla/prod/infrastructure-bootstrap AWS_ACCESS_KEY_ID)
GARAGE_OPENTOFU_AWS_SECRET_ACCESS_KEY=$(fieldof nabla/prod/infrastructure-bootstrap AWS_SECRET_ACCESS_KEY)
export CLOUDFLARE_EMAIL CLOUDFLARE_API_KEY TF_VAR_state_passphrase GARAGE_OPENTOFU_AWS_ACCESS_KEY_ID GARAGE_OPENTOFU_AWS_SECRET_ACCESS_KEY
unset CLOUDFLARE_API_TOKEN

# Adresse WAN de sortie (Freebox), partagée par l'opérateur, TrueNAS et la devbox.
wan=$(curl -fsS https://1.1.1.1/cdn-cgi/trace | sed -n 's/^ip=//p')
[[ ${wan} =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || { echo "adresse WAN illisible" >&2; exit 2; }
export TF_VAR_opentofu_token_client_ips="[\"${wan}/32\"]"

scripts/infra/terragrunt-safe.sh "${unit}" init -input=false >/dev/null
if [ "${mode}" != store ]; then
  scripts/infra/terragrunt-safe.sh "${unit}" plan -input=false -target="${target}" -out="${plan_file}" -no-color
  [ "${mode}" = plan ] && exit 0
  scripts/infra/terragrunt-safe.sh "${unit}" apply -input=false "${plan_file}" -no-color
fi
# Sans --tf-forward-stdout, Terragrunt préfixe la valeur par ses lignes de journal ;
# terragrunt-safe.sh écrit aussi trois lignes de verrou sur stdout : garder la dernière (20/12/2026).
token=$(TG_TF_FORWARD_STDOUT=true scripts/infra/terragrunt-safe.sh "${unit}" output -raw openclaw_devbox_readonly_token | tail -n 1)
[[ ${token} =~ ^[A-Za-z0-9_-]{20,}$ ]] || { echo "valeur de jeton illisible (sortie Terragrunt) : ${#token} caractères, $(printf "%s" "${token}" | wc -l) saut(s) de ligne, préfixe ${token:0:3}…" >&2; exit 2; }
# Jeton jamais dans argv (ps) : en-tête via descripteur, valeur jq via l'environnement.
status=$(curl -fsS --header @<(printf 'Authorization: Bearer %s\n' "${token}") \
  "https://api.cloudflare.com/client/v4/accounts/$(sed -n 's/.*default *= *"\([0-9a-f]\{32\}\)".*/\1/p' terraform/cloudflaretokens/variables.tofu | head -1)/tokens/verify" \
  | jq -r .result.status)
echo "verification=${status}"
[ "${status}" = active ] || exit 2

if bw list items --search "${item}" | jq -e --arg n "${item}" 'any(.[]; .name == $n)' >/dev/null; then
  echo "vaultwarden=existant (mise à jour à faire par le propriétaire si la valeur a changé)"
else
  NABLA_TOKEN_VALUE="${token}" jq -n --arg n "${item}" \
    '{type: 2, secureNote: {type: 0}, name: $n,
      notes: "Jeton Cloudflare nabla-openclaw-devbox-readonly (OpenTofu terraform/cloudflaretokens), Read uniquement.",
      fields: [{name: "CLOUDFLARE_READONLY_TOKEN", value: $ENV.NABLA_TOKEN_VALUE, type: 1}]}' | bw encode | bw create item >/dev/null
  echo "vaultwarden=cree"
fi
printf '%s' "${token}" | ssh -o BatchMode=yes truenas \
  "sudo -n install -o 1001 -g 1001 -m 0400 /dev/stdin ${remote}.new && sudo -n mv -f ${remote}.new ${remote} && sudo -n stat -c 'truenas=%u:%g %a' ${remote}"
