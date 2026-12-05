# Arbitrage des priorités Homelab — 5 décembre 2026

> **PROPOSITION — ordre inchangé tant que le propriétaire n'a pas arbitré.**
> Le backlog H01–H21, ses priorités et ses états restent exclusivement dans [le portefeuille](roadmap-portfolio.md). Cette note ne crée ni second backlog ni ordre validé.
> Snapshot Git de référence : `nabla-compose/master@9d1f97e0dab475ea29f3b4bcda499aa5d7cb7137` ; données de production datées issues des runbooks, aucune nouvelle sonde LAN exécutée lors de cette revue.

## Acquis et vrais blocages

- **H01/H02** : CSI/NFS RWX et restaurations PostgreSQL reçus sur leurs gates du 21/11. Ne pas rejouer ces migrations sans régression.
- **H17 (P0)** : les producteurs Compose/FastAPI et le lecteur Site Alban sont codés, mais la parité des quatre reçus privés sur SHAs *déployés* et les refus anonyme/SERVICE/OWNER restent `NOT_RUN` ici. Aucun retrait V1 avant recette et rollback.
- **H13 (P0)** : Dependency-Track déployé ; le pipeline SBOM → traitement → Findings DefectDojo → réimport dédupliqué n'est pas reçu de bout en bout. Les audits crypto/PQC réels restent `NOT_RUN`.
- **H05 (P0)** : Gatus via Pi-hole observé au 04/12, pas de réconciliation complète Gatus/Prometheus/TrueNAS/FastAPI ni de refus WAN ; [FastAPI #500](https://github.com/AlbanAndrieu/fastapi-sample/pull/500) reste Draft, sans réception runtime. Les services intentionnellement arrêtés et les données STALE/DENIED ne sont pas DOWN.
- **H19 → H18 (P1)** : VM HAOS effectivement déployée et endpoint de découverte observé le 04/12 ; l'App HA historique est arrêtée au 05/12. Onboarding, sauvegarde, reboot et intégrations radio restent non reçus. Réutiliser Flexom/Overkiz avant tout achat EnOcean.
- **H10/H11 (P1)** : Ollama NAS STOPPED et GPU workstation observés le 05/12 ; test post-reboot, plafonds et isolation Devbox manquent. Le triage agent [Compose #516](https://github.com/AlbanAndrieu/nabla-compose/pull/516) est fusionné, pas encore comparé sur les trois modèles en runtime. Profil DECEPTION toujours bloqué : une App arrêtée n'est pas une barrière d'isolation.
- **H21 (P1)** : publication historique constatée, mais pas de preuve d'une nuit complète ni du dimanche. **Contradiction à lever** : `reconcile-cron-jobs.py` et le catalogue déclarent FreshRSS 24/7, tandis que le journal du 05/12 dit que son arrêt en journée est attendu. Vérifier la révision du checkout déployé et l'état réel avant toute mutation.
- **H12 / Sites** : chatbot site et routage LiteLLM ont des livraisons Git ; budgets réels, citations navigateur, filtrage de périmètre et tests négatifs ne sont pas tous reçus. Site Bababou garde son ordre BB-02 → BB-03 → BB-04 → BB-05 → BB-08 → BB-09 ; WAF bloqué par `payment_required` et FinOps non mesuré.

## Choix proposés (aucun n'est appliqué par cette note)

| Option | Première séquence à décider | Gain principal | Dépendances / limite |
| --- | --- | --- | --- |
| **A · Conserver l'ordre validé (recommandé)** | **H17 → H13 → H05**, H18 en parallèle | Clôturer les preuves des composants déjà livrés ; faible changement de runtime | Captures privées Compose/Sample/Site/OWNER ; API DefectDojo et scans explicitement autorisés ; relève opérateur |
| **B · Fiabilité d'abord** | **H05 → H17 → H13**, H18 en parallèle | Réduire les faux statuts et fiabiliser les reçus consommateurs | Ne pas confondre une correction de sonde avec un passage de la sécurité CTEM ; change l'ordre actuellement validé |
| **C · Domotique et exploitation** | **H19 → H18 → H10**, puis H17/H13/H05 | Terminer HAOS, inventorier le LAN/IoT, fiabiliser les ressources physiques | Onboarding/sauvegarde/reboot, modèle Flexom/EnOcean, garde-fous NAS ; reporte les gates P0 |
| **D · Isolation / Deception Lab** | **H04 + H10 (TP-06/TP-07) → H13 → H17** | Réduire le risque de réactivation de services sensibles pendant un lab | Inventaire complet, flux refusés vérifiés, séparation données/secrets/datasets ; **aucune activation DECEPTION** avant recette |

**Recommandation motivée : A**, avec une vérification H05 très courte en lecture seule *en prérequis technique* à la capture H17, sans modifier le rang de H05. Les options B–D nécessitent un arbitrage exprès avant toute modification des rangs dans le portefeuille et le validateur `ACTIVE_ORDER`.

## Premier lot de réception si A est retenue

1. **H17** : capturer `compose.json`, `sample.json`, `site.json`, `status.json` en privé sur les SHAs déployés ; lancer `python3 scripts/quality/check-h17-runtime-receipts.py --compose … --fastapi … --site … --status …` ; vérifier refus anonyme, SERVICE/OWNER, `on_demand`, `sentry-edge`, inventaire des lecteurs V1 et rollback. `CONTRACT_PASS` n'est pas `ACCEPTED`.
2. **H13** : projet SBOM CycloneDX de test limité, attendre l'import asynchrone, lire Tests/Findings DefectDojo et réimporter pour contrôler la déduplication ; ensuite seulement un pilote SSH/TLS/PQC autorisé.
3. **H05** : confronter `app.query`, Gatus, Prometheus et `/api/ui/services` sur horodatages et révision V2 ; reproduire `DENIED`, `STALE`, `scheduled` et arrêter les faux `DOWN` ; recetter FastAPI #500 sur le SHA déployé.
4. **Quick wins sans reclassification** : finaliser le contrôle post-reboot HAOS/Ollama (H19/H10) et lever l'écart FreshRSS 24/7 vs journal (H21) en lecture seule. Pas de déploiement automatique.

## Réception Workstation et décision propriétaire

Depuis le checkout local **réel** du dépôt (ne pas supposer le répertoire courant), contrôle documentaire hors réseau :

```bash
cd /chemin/absolu/nabla-compose
python3 scripts/quality/check-roadmap-portfolio.py --check
python3 scripts/quality/check-roadmap-portfolio.py --worklist
python3 -m pytest -q tests/test_roadmap_portfolio_contract.py
python3 scripts/truenas/reconcile-night-window-cron.py --check
python3 scripts/truenas/reconcile-cron-jobs.py --check
```

Ces commandes sont des contrôles **de configuration**, pas des preuves d'état des Apps. Sur TrueNAS avec un accès autorisé : consulter en lecture seule `app.query` et `cronjob.query` pour FreshRSS et sauvegarder une preuve datée ; suivre les runbooks H17/H13 pour les sondes authentifiées. Aucune valeur de secret ni capture OWNER dans Git.

**À arbitrer** : choisir **A, B, C ou D** ; préciser si H19/H10/H21 peuvent être reçus dans la même passe sans retard sur les P0. Sans décision, garder l'ordre H17 → H13 → H05 et reporter les tests runtime `NOT_RUN`.
