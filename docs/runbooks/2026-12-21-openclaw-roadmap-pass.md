# Passe H05 du 21 décembre 2026

## Pourquoi et résultat

H05 P0, rang 2 : le collecteur confondait board périmé et observation fraîche,
Gatus sans date et santé actuelle, liste vide et succès. Régression reproduite :
17 échecs / 10 succès avant correction ; après correction, 61 tests ciblés
réussissent (collecteur, contrat Gatus, diagnostic et rapprochement).
Réutilisation du contrat Gatus existant, sans nouvelle dépendance ni sonde.
Les compteurs déterminent le verdict indépendamment de l'expurgation des IDs.
Aucun statut DEPLOYED/ACCEPTED déduit des tests.

## Consolidation

1. Statuts/preuves : préparation H05 CODED/TESTED hors ligne ; tâche OpenSpec
   1.1 non cochée car relais et réception réelle restent ouverts.
2. Doublons/obsolètes : réutilisation du TTL Gatus de 180 s, aucune seconde
   implémentation de classification ; faits historiques conservés, pas rejoués.
3. Priorité : recevoir ce collecteur au SHA déployé avant de conclure sur la
   santé. Pas d'optimisation de performance : défaut de justesse, pas de mesure
   de lenteur ; prochaine passe seulement si un profilage établit un besoin.

## Dépendances restantes

| item | classe | blocage | fiche de recette ou question |
| --- | --- | --- | --- |
| 2 | RUNTIME | Réception TrueNAS NOT_RUN : devbox hors ligne, aucun déploiement autorisé | docs/recettes/h05-audit-freshness.md |
| H05 / ClickHouseDown | RUNTIME | Signal historique reçu du référent : alerte firing au 20/12, état actuel non revérifié ; règle `up{job="clickhouse"} == 0` présente, arrêt volontaire documenté. Vérifier profil/scrape réellement servis avant modification de règle, sans relancer ClickHouse | docs/recettes/h05-audit-freshness.md ; propriétaire / Workstation, vérifier les alertes fraîches et le catalogue déployé |

Le diagnostic OpenSearch déjà documenté le 21/12 (exporteurs non installés)
n'est pas une panne reproduite ici. Compte de monitoring et installation :
actions privées du propriétaire, sans compte admin ni accès implicite.

## Item suivant : H13

CLI commune déjà livrée : 25 tests / 147 sous-tests PASS avec schéma OASIS
au digest épinglé (les 3 skips initiaux sont levés). Aucun défaut reproduit
sur ce corpus ; ne pas réimplémenter les acquis. Adoption consommateurs,
RBAC, scans/imports privés et réception restent hors capacité de la devbox.

| item | classe | blocage | fiche de recette ou question |
| --- | --- | --- | --- |
| 3 | RUNTIME | Adoption consommateurs et provenance réelle NOT_RUN : accès privé non autorisé depuis la devbox | docs/recettes/h13-scan-contract.md |

## Item suivant : H10

Contrats existants : 56 tests / 58 sous-tests PASS, aucun défaut reproduit.
Les mesures et previews réelles ne peuvent être déduites des fixtures.

| item | classe | blocage | fiche de recette ou question |
| --- | --- | --- | --- |
| 4 | RUNTIME | Budgets et capture privée des Apps NOT_RUN : accès Workstation absent | docs/recettes/h10-profile-preview.md |

## Item suivant : H16

30 tests de contrats existants PASS ; acquis du 20/12 conservés.
Aucun défaut reproduit ni nouvelle rotation/activation.

| item | classe | blocage | fiche de recette ou question |
| --- | --- | --- | --- |
| 5 | RUNTIME | ghcr-pull et parcours SSO NOT_RUN : accès privé cluster/navigateur absent | docs/recettes/h16-eso-keycloak.md |

## Item suivant : H04

Garde DECEPTION, audits autostart et cron : 23 tests / 45 sous-tests PASS,
5 tests NOT_RUN car fixture root requise (aucune élévation tentée) ; aucune
activation, aucun marqueur de profil et aucune nouvelle exposition.

| item | classe | blocage | fiche de recette ou question |
| --- | --- | --- | --- |
| 6 | RUNTIME | Inventaire exhaustif et isolation réelle NOT_RUN : captures privées absentes ; DECEPTION reste BLOCKED | docs/recettes/h04-deception-inventory.md |

## Publication — blocage vérifié

`AGENT_EXECUTION_MODE=offline mise run agent-pre-push` échoue avant le lancement
de la porte : téléchargements de la chaîne outillage refusés par le proxy
(AWS CLI, Helm, kubectl, 1Password ; dépendances Go de BetterLeaks via
storage.googleapis.com : `Forbidden`). L3 reste NOT_RUN, pas un échec de test.
Aucun contournement réseau, désactivation de scanner ou push manuel autorisé.
La tentative de lint ciblé via `mise x ruff@0.16.9 -- ruff check ...` ne lance
pas Ruff (`couldn't exec process: No such file or directory`) : lint NOT_RUN.

Responsable : mainteneur de la devbox pour fournir les outils épinglés par
une voie autorisée, ou propriétaire/Workstation pour exécuter la porte complète
sur le SHA conservé ; coder reprend ensuite le contrôle puis la publication
Draft. Les commandes et fiches ci-dessus sont la trace durable du lot.
