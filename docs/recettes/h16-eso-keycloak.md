# H16 — reliquats ESO et Keycloak

## Item

H16 rang 5, P1 ; OpenSpec `receive-secret-identity-h03-h09-h16` 1.3/1.4.
Les preuves ESO du 20/12 restent acquises selon la roadmap ; ne pas rejouer
l'installation ou la migration. Cette passe vérifie seulement les contrats.

## Préconditions

Workstation avec contexte Kubernetes explicitement vérifié et lecture autorisée.
Aucun secret en sortie ; pas de déploiement, rotation ou redémarrage implicite.
Les actions d'alimentation de ghcr-pull relèvent du propriétaire via les scripts
versionnés existants, après autorisation distincte.

## Commandes

```sh
git rev-parse HEAD
AGENT_EXECUTION_MODE=offline uv run pytest -q tests/test_eso_option_b_contract.py tests/test_keycloak_entra_h16.py tests/test_keycloak_realm_contract.py
# Workstation uniquement, métadonnées publiques du statut :
kubectl -n keycloak get externalsecret ghcr-pull -o 'jsonpath={.status.conditions[*].type}{" "}{.status.conditions[*].status}{"\n"}'
```

Ne jamais lire ou publier le contenu du Secret Kubernetes.

## Critères d'acceptation

Distinguer déclaration versionnée, admission dry-run historique et état Ready
réel. Réception du pull d'image et reprise du pod séparées, après autorisation.
Pour SSO : compte erroné, sélection du compte, GitHub, refus des comptes étrangers
et logout doivent être reçus sur versions réellement servies, sans élargir RBAC.

## Reçu

21/12 devbox : 30 tests PASS (ESO option B, Entra H16 et realm).
Statut réel ghcr-pull/pull d'image et parcours SSO NOT_RUN : pas d'accès cluster
ou navigateur privé depuis la devbox.

Mise à jour du 22/12 (reprise de la sauvegarde) : ghcr-pull a été reçu depuis
sur la Workstation (ExternalSecret Ready et pull de l'image le 21/12 au soir,
Keycloak redémarré sur la chaîne ESO le 22/12 ; voir H16 dans le portefeuille).
Seul le parcours SSO reste NOT_RUN. Responsable : propriétaire / Workstation ;
déclencheur : accès navigateur autorisé et SHA déployé. Pas de réactivation des
tâches reçues.
