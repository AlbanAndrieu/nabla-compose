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

## Item suivant : H19 — 24 décembre

Contrôleur HAOS : quatre cas ambigus acceptés avant correction ; 17 tests
HAOS PASS après correction. Registres privés jamais copiés ni imprimés.
Statuts consolidés dans H19 ; aucune duplication du runbook d'installation
et aucun rejeu de l'onboarding/reboot reçus historiquement. Priorité :
sauvegarde restaurable avant H18. Pas d'optimisation : défaut de justesse,
sans lenteur mesurée ; profilage réservé à une prochaine passe si nécessaire.

| item | classe | blocage | fiche de recette ou question |
| --- | --- | --- | --- |
| 7 | RUNTIME | Sauvegarde/restauration et état post-reboot NOT_RUN : VM et preuves privées absentes en devbox | docs/recettes/h19-haos-final.md |

Signal infra reçu le 24/12 du référent : LiteLLMRouteBudgetExhausted firing
depuis le 21/12, estimation glissante distincte du compteur périodique ;
bascule non testée, aucune hausse de budget ni modification runtime.
Suivi par le référent infra et le propriétaire, hors correctif H19.

## Item suivant : H18 — 24 décembre

Quatre incohérences d'identité exportées avant correction, désormais refusées
avant écriture. Suite HAOS : 21 tests PASS. Réutilisation du contrat privé
existant sans second inventaire ni dépendance ; faits NetBox historiques
conservés et non rejoués. Recevoir H19 avant l'inventaire natif H18.

| item | classe | blocage | fiche de recette ou question |
| --- | --- | --- | --- |
| 8 | RUNTIME | Capture HAOS et rapprochement natif NOT_RUN : données privées absentes en devbox | docs/recettes/h18-haos-inventory.md |

## Prérequis conditionnels H03/H09 — 24 décembre

Préparation verify-full déjà présente dans la Draft reprise : ne pas la
réimplémenter ni attribuer ses essais connectés à la devbox. Contrats locaux :
18 PASS, 2 skips ; réception des DSN privés réservée au propriétaire.

| item | classe | blocage | fiche de recette ou question |
| --- | --- | --- | --- |
| Prérequis conditionnels | RUNTIME | Clients déployés/DSN privés NOT_RUN : pas d'accès Workstation ni rotation autorisée | docs/recettes/h03-h09-tls-clients.md |

## Maintenance sans repriorisation — 24 décembre

Contrats budgets/RSS : 17 tests et 6 sous-tests PASS, pas de défaut reproduit.
#756 MERGED selon lecture GitHub du jour ; le signal reçu du référent reste
sans preuve de résolution effective. Pas de hausse de plafond ni d'inférence.

| item | classe | blocage | fiche de recette ou question |
| --- | --- | --- | --- |
| Maintenance sans repriorisation | RUNTIME | Nuit RSS et compteur/repli LiteLLM NOT_RUN : accès privé absent | docs/recettes/h11-h21-maintenance.md |

## Suspendus/différés — 24 décembre

Aucun chantier IPv6/média/VPN repris : décision opérateur du 13/12 conservée.
Garde IPv6 existante : 2 tests statiques PASS, pas de recette réseau ni
d'autorisation WAN. Aucun changement de priorité ni activation.

| item | classe | blocage | fiche de recette ou question |
| --- | --- | --- | --- |
| Suspendus/différés | DÉCISION (WAN) | Nouvelle exposition IPv6/VPN réservée au propriétaire, différée selon docs/roadmap.md:25 | Question de reprise après recettes principales ; aucune exposition par défaut |
