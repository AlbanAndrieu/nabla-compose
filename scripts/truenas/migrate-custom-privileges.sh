#!/usr/bin/env bash
# Remplace les privilèges TrueNAS personnalisés (dépréciés en 27, retirés en 28)
# par les privilèges intégrés, sur décision du propriétaire du 18/12/2026.
#
#   k8s_csi          : 'Kubernetes CSI NFS'       -> Sharing Administrator (gid 952)
#   fastapi_observer : 'FastAPI Homelab Observer' -> Read-Only Administrator (gid 951)
#
# Compromis accepté : SHARING_ADMIN n'inclut pas DATASET_DELETE, donc un PV CSI
# en reclaimPolicy Delete laisse son dataset orphelin (aucune perte de données) ;
# il élargit aussi les droits (tous les partages, lecture d'administration).
# apply ajoute d'abord l'utilisateur au groupe intégré, vérifie, puis seulement
# supprime le privilège personnalisé : aucun instant sans droit. Les groupes
# personnalisés et les clés API restent intacts (rollback : recréer le privilège).
#
# Usage (terminal propriétaire, ControlMaster TrueNAS ouvert) :
#   scripts/truenas/migrate-custom-privileges.sh check
#   scripts/truenas/migrate-custom-privileges.sh apply
set -euo pipefail

MODE="${1:-}"
SSH_HOST="${TRUENAS_SSH_HOST:-truenas}"
# utilisateur|gid du groupe intégré|nom du privilège personnalisé
MIGRATIONS=(
  "k8s_csi|952|Kubernetes CSI NFS"
  "fastapi_observer|951|FastAPI Homelab Observer"
)

case "${MODE}" in
  check | apply) ;;
  *)
    echo "usage: $0 check|apply" >&2
    exit 2
    ;;
esac

die() {
  echo "❌ $*" >&2
  exit 1
}

# Chaque argument est protégé pour le shell distant : le JSON arrive intact à midclt.
midclt() {
  ssh -o BatchMode=yes "${SSH_HOST}" "$(printf '%q ' midclt call "$@")" </dev/null
}

group_id() {
  midclt group.query "[[\"gid\",\"=\",$1]]" '{"get":true,"select":["id"]}' | jq -r .id
}

user_json() {
  midclt user.query "[[\"username\",\"=\",\"$1\"]]" '{"get":true,"select":["id","groups"]}'
}

privilege_id() {
  midclt privilege.query "[[\"name\",\"=\",\"$1\"],[\"builtin_name\",\"=\",null]]" '{"select":["id"]}' | jq -r '.[0].id // empty'
}

drift=0
for entry in "${MIGRATIONS[@]}"; do
  IFS='|' read -r user gid privilege <<<"${entry}"
  gid_id="$(group_id "${gid}")"
  [[ "${gid_id}" =~ ^[0-9]+$ ]] || die "groupe intégré gid ${gid} introuvable"
  json="$(user_json "${user}")" || die "utilisateur ${user} introuvable"
  member="$(jq -r --argjson g "${gid_id}" '(.groups // []) | index($g) != null' <<<"${json}")"
  priv="$(privilege_id "${privilege}")"
  state=OK
  [[ "${member}" == true && -z "${priv}" ]] || state=DRIFT
  echo "PRIVILEGE_MIGRATION user=${user} builtin_gid=${gid} member=${member} custom_privilege=${priv:-absent} status=${state}"
  [[ "${state}" == OK ]] && continue
  drift=1
  [[ "${MODE}" == apply ]] || continue
  if [[ "${member}" != true ]]; then
    uid="$(jq -r .id <<<"${json}")"
    midclt user.update "${uid}" "$(jq -c --argjson g "${gid_id}" '{groups: ((.groups // []) + [$g])}' <<<"${json}")" >/dev/null
    member="$(jq -r --argjson g "${gid_id}" '(.groups // []) | index($g) != null' <<<"$(user_json "${user}")")"
    [[ "${member}" == true ]] || die "${user} n'est pas devenu membre du gid ${gid} ; privilège ${privilege} conservé"
  fi
  if [[ -n "${priv}" ]]; then
    midclt privilege.delete "${priv}" >/dev/null
  fi
  echo "PRIVILEGE_MIGRATION user=${user} applied"
done

if [[ "${MODE}" == check ]]; then
  exit "${drift}"
fi
