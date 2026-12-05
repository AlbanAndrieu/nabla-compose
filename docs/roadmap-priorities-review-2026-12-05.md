# Priorités Homelab — décision du 5 décembre 2026

> **DÉCISION PROPRIÉTAIRE VALIDÉE, ordre définitif pour le prochain sprint : H17 → H05 → H13 → H10 → H04 → H19 → H18.**
> L'option A proposée (H17 → H13 → H05 avec H18 en parallèle) a été **précisée puis remplacée** par la consigne explicite suivante : fermer les grandes recettes, fiabiliser les observations, terminer CTEM, sécuriser l'isolation/Deception Lab, et placer Home Assistant en dernier.
> Source canonique : [portefeuille H01–H21](roadmap-portfolio.md), section « Ordre opérateur — 5 décembre 2026 ». Aucun statut runtime n'a été élevé sans preuve. Référence initiale Git `master@9d1f97e0`, sans accès LAN vérifié pendant cette revue.

## Acquis et vrais blocages

- **H01/H02** : CSI/NFS RWX et restaurations PostgreSQL reçus sur leurs gates du 21/11. Ne pas rejouer ces migrations sans régression.
- **H17 (P0)** : les producteurs Compose/FastAPI et le lecteur Site Alban sont codés, mais la parité des quatre reçus privés sur SHAs *déployés* et les refus anonyme/SERVICE/OWNER restent `NOT_RUN` ici. Aucun retrait V1 avant recette et rollback.
- **H13 (P0)** : Dependency-Track déployé ; le pipeline SBOM → traitement → Findings DefectDojo → réimport dédupliqué n'est pas reçu de bout en bout. Les audits crypto/PQC réels restent `NOT_RUN`.
- **H05 (P0)** : Gatus via Pi-hole observé au 04/12, pas de réconciliation complète Gatus/Prometheus/TrueNAS/FastAPI ni de refus WAN ; [FastAPI #500](https://github.com/AlbanAndrieu/fastapi-sample/pull/500) reste Draft, sans réception runtime. Les services intentionnellement arrêtés et les données STALE/DENIED ne sont pas DOWN.
- **H19 → H18 (dernier lot actif)** : VM HAOS effectivement déployée et endpoint de découverte observé le 04/12 ; l'App HA historique est arrêtée au 05/12. Onboarding, sauvegarde, reboot et intégrations radio restent non reçus. Réutiliser Flexom/Overkiz avant tout achat EnOcean.
- **H10/H11 (P1)** : Ollama NAS STOPPED et GPU workstation observés le 05/12 ; test post-reboot, plafonds et isolation Devbox manquent. Le triage agent [Compose #516](https://github.com/AlbanAndrieu/nabla-compose/pull/516) est fusionné, pas encore comparé sur les trois modèles en runtime. Profil DECEPTION toujours bloqué : une App arrêtée n'est pas une barrière d'isolation.
- **H21 (P1)** : publication historique constatée, mais pas de preuve d'une nuit complète ni du dimanche. **Contradiction à lever** : `reconcile-cron-jobs.py` et le catalogue déclarent FreshRSS 24/7, tandis que le journal du 05/12 dit que son arrêt en journée est attendu. Vérifier la révision du checkout déployé et l'état réel avant toute mutation.
- **H12 / Sites** : chatbot site et routage LiteLLM ont des livraisons Git ; budgets réels, citations navigateur, filtrage de périmètre et tests négatifs ne sont pas tous reçus. Site Bababou garde son ordre BB-02 → BB-03 → BB-04 → BB-05 → BB-08 → BB-09 ; WAF bloqué par `payment_required` et FinOps non mesuré.

## Graphe des dépendances décisionnelles

```mermaid
flowchart TD
    H17["1. H17 · Réception catalogue V2"] --> H05["2. H05 · Observations fiables"]
    H05 --> H13["3. H13 · CTEM terminé"]
    H13 --> H10["4. H10 · Isolation/profils TrueNAS"]
    H10 --> H04["5. H04 · Deception Lab (BLOCKED)"]
    H04 --> H19["6. H19 · Réception HAOS"]
    H19 --> H18["7. H18 · IoT/EnOcean/Somfy"]
    P["H03/H09/H16 · Secrets/TLS/identité, si nécessaires"] -.-> H10
    P -.-> H04
    O["H21 · FreshRSS/provenance, si bloque H05"] -.-> H05
```

Le graphe représente un ordre de réception, pas une autorisation de mutation : aucune activation de DECEPTION, changement de WAN/ACL, redémarrage NAS, déplacement de données ou commande d'alarme n'est inclus.

## Premier lot préparé : H17 — grandes recettes

**Réception hors réseau** : sur le clone exact exécutant les tests, lancer `python3 scripts/generate-catalog-v2-artifacts.py --check` puis `python3 scripts/quality/check-roadmap-portfolio.py --check`. Conserver le SHA commité et les codes de sortie ; si le checkout local n'est pas disponible, `NOT_RUN`.

**Réception en environnement autorisé** : captures indépendantes de la même fenêtre/déploiement, privées en mode `0600` : `compose.json` (artefact de la révision Compose *déployée*), `sample.json` (GET authentifié `/api/site/catalog/v2`), `site.json` (route `/api/homelab-catalog-v2` autorisée), `status.json` (OWNER `/api/homelab/status`). Exécuter le validateur existant avec les quatre chemins exacts, puis attester séparément SHA/digest d'image, tests anonymes de refus, Sentry unique, `on_demand` et rollback. Un `CONTRACT_PASS` ne prouve ni le déploiement ni `ACCEPTED` ; ne jamais publier les reçus.

**Sortie de H17** : seulement si toutes les cases de la [feuille de réception](runbooks/h17-catalog-runtime-acceptance.md) sont indépendamment étayées et qu'aucun consommateur V1 non migré ne subsiste. Les exports legacy sont **conservés** jusqu'au test explicite de rollback. Toute absence de vantage/droits = `NOT_VERIFIED`.

## Lots suivants, sans démarrage anticipé

1. **H05** : confirmer la fraîcheur Gatus/Prometheus, jointure `app.query` / FastAPI et Cloud / TrueNAS sur `entityRef` ; états `DENIED`, `STALE`, `scheduled`, `profile_inactive` distincts de `DOWN`. Vérifier en lecture seule la divergence déclarative FreshRSS 24/7 vs journal 05/12 avant tout changement du cron.
2. **H13** : projet laboratoire SBOM CycloneDX, traitement asynchrone Dependency-Track, import/réimport et déduplication DefectDojo, findings qualifiés ; piloter crypto/PQC uniquement sur une cible autorisée.
3. **H10 → H04** : recevoir TP-06/TP-07, fermeture des chemins de réveil/crons, absence de secrets/datasets exposés, politiques fail-closed et tests de refus ; Deception Lab **BLOCKED** tant que HP-01–HP-12 ne sont pas prouvés.
4. **H19 → H18 en dernier** : vérifier HAOS VM (onboarding, backup restaurable, reboot), puis seulement inventaire et pilote EnOcean/Flexom/Overkiz, appareils du foyer et jointure NetBox/V2. Ne pas réappairer automatiquement ni intervenir sur l'alarme.

Les corrections de sécurité urgentes ou les sauvegardes indispensables restent hors séquence d'arbitrage : elles n'élèvent pas le statut de la gate courante.

## Vérification Workstation du lot préparatoire

Sur la **racine réelle du clone** `nabla-compose` :

```bash
cd /chemin/absolu/nabla-compose
python3 scripts/quality/check-roadmap-portfolio.py --check
python3 scripts/quality/check-roadmap-portfolio.py --worklist
python3 -m pytest -q tests/test_roadmap_portfolio_contract.py tests/test_h17_runtime_receipts.py
mise run agent-pre-push
```

En environnement autorisé, suivre les commandes de [réception H17](runbooks/h17-catalog-runtime-acceptance.md). Le préflight documentaire est `CODED` ; L2/L3 Workstation et preuves runtime sont `NOT_RUN` dans cette session distante.
