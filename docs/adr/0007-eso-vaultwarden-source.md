# ADR 0007 — External Secrets Operator sur Talos avec Vaultwarden comme source

- Date : 2026-12-18
- Statut : **accepté le 19/12/2026 : option B** (poussée opérateur, aucun coffre
  déverrouillé dans le cluster) ; **installée et recettée le 20/12/2026** sur
  le consommateur `eso-smoke` (voir [H16](../roadmap-portfolio.md)) ; aucun
  consommateur applicatif migré
- Portée : cluster Talos (H16), Vaultwarden, outillage `scripts/secrets/`

## Contexte

Décision propriétaire du 17/12 : les secrets applicatifs du cluster viennent de
**Vaultwarden**, consommés par External Secrets Operator (ESO). Keycloak reste
l'IdP, sans HashiCorp Vault ni OpenBao ([portefeuille H16](../roadmap-portfolio.md)).

Contraintes constatées :

- ESO n'a pas de fournisseur Vaultwarden : son fournisseur Bitwarden cible
  Bitwarden Secrets Manager, API que Vaultwarden n'implémente pas.
- `bw serve` expose l'API Vault Management d'un coffre **déverrouillé** : tout
  client qui l'atteint lit tous les éléments visibles du compte. La
  [roadmap](../roadmap.md) exclut un `bw serve` exposé.
- `external-secrets` est `disabled` dans `config/kubara/config.candidate.yaml`
  (« no unreviewed external secret provider »).
- La matérialisation actuelle passe par l'opérateur : `bw-session run` puis
  `scripts/secrets/materialize_runtime.py` (TrueNAS), coffre déverrouillé
  seulement sur la workstation et pour la durée de la commande.

## Options

1. **A — ESO `webhook` vers un `bw serve` dans le cluster.** Pod `bw serve`
   en ClusterIP seulement, NetworkPolicy limitée au contrôleur ESO, compte
   Vaultwarden de service dédié, organisation/collection réduite aux secrets du
   cluster. Synchronisation et rotation automatiques. Coût : un coffre
   déverrouillé en permanence dans le cluster, et le mot de passe (ou la clé de
   session) de ce compte stocké en Secret Kubernetes pour le déverrouillage au
   démarrage — c'est le secret d'amorçage qui ouvre toute la collection.
   Écart avec la roadmap (« pas de `bw serve` ») à lever explicitement.
2. **B — Poussée opérateur vers un namespace source, ESO fournisseur `kubernetes`.**
   L'opérateur pousse, via `bw-session run`, les éléments de la collection vers
   des Secrets d'un namespace `secrets-source` (RBAC : écriture par l'opérateur
   seul, lecture par le seul ServiceAccount d'ESO). Des `SecretStore` par
   namespace applicatif exposent ce qui est autorisé. Aucun coffre déverrouillé
   ni identifiant Vaultwarden dans le cluster ; rotation = nouvelle poussée
   (manuelle ou planifiée sur la workstation). Le contrat `ExternalSecret` des
   applications ne change pas si l'on passe plus tard à A.
3. **C — Bitwarden Secrets Manager (SaaS) pour le cluster.** Fournisseur ESO
   natif, mais nouveau coffre hors homelab : contraire à la décision du 17/12.
   Rejeté.

## Proposition

**B d'abord**, A seulement si la rotation manuelle devient un goulot : B garde
la frontière actuelle (coffre déverrouillé uniquement chez l'opérateur, sous
YubiKey) et n'ajoute aucun secret d'amorçage dans etcd au-delà des secrets
applicatifs eux-mêmes.

Recette commune (NOT_RUN) : chiffrement etcd des Secrets vérifié sur Talos,
RBAC négatif (un namespace applicatif ne lit pas un secret non déclaré), refus
d'un `ExternalSecret` hors liste, rotation d'un secret de test de bout en bout,
restauration après suppression du namespace source.

## Questions au propriétaire

1. B (poussée opérateur, pas de coffre déverrouillé dans le cluster) ou A
   (`bw serve` interne, rotation automatique, secret d'amorçage en cluster) ?
2. Pour A : accepter l'écart avec « pas de `bw serve` exposé » si le service
   reste en ClusterIP derrière NetworkPolicy ?
3. Collection Vaultwarden dédiée au cluster : nom et périmètre initial
   (Keycloak, applications Talos) ?
