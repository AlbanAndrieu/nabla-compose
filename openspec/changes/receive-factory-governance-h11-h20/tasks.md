# Tâches — Software Factory et gouvernance GitHub

## 1. Résidus H11/H20/PT-01/SF-04/05

- [ ] 1.1 Recevoir santé etcd/SLOG avant charge, stockage PVC/RWO, PSA/CNI, réseau privé et séparation publication/worker ; no nouveau GPU avant W16.
- [ ] 1.2 Recetter H11/SF-04/05 avec OpenClaw : jobs, capacité, 13 scénarios, arrêt des anciens écrivains et rollback sans coexistence ; ne pas redéployer OpenHands legacy.
- [x] 1.3 [hors-ligne] PT-01 : adapter faits Compose au moteur canonique, parité sur fixtures H17 et gates natives au même SHA, conserver wrapper jusqu'à preuve. **24/12, CODED/TESTED :** extension `scripts/agent_plugins/compose_roadmap.py` (`pass-triage-plugin/v1`, source `docs/roadmap.md`, le portefeuille dépasse la limite d'entrée de 64 Kio) ; parité de l'ordre avec le triage natif et candidat H17 ancré testés, sorties acceptées par `plugin_response` du moteur. Enregistrement dans `PLUGINS` de nabla-openclaw (empreinte du fichier fusionné) et réception `NOT_RUN` ; `scripts/agent-pass-triage.py` reste actif (parcage, accès runtime, tâches hors ligne, maintenance).
- [ ] 1.4 H20 : App GitHub dédiée scopes minimaux, webhook HMAC, outbox, Slack sortie seule, refus dispatch privilégié ; parité Pre-commit Draft et contrôles exact HEAD avant retrait de doublons.

## PT-01/R2 — delta de conformité (25/12/2026)

- [ ] 1.5 [CODE] Qualifier les fixtures de refus de quota et de mismatch modèle avec le worker canonique et les preuves de scope, sans appel réel.
  - [x] 1.5.2 [CODE] Fixtures synthétiques quota/modèle/scope transmises sans altération par le transport épinglé et la porte v1, en exécution et dry-run ; code retour, sortie, SHA source et absence de reprise legacy vérifiés (`tests/test_agent_pass_routing.py::CanonicalTransport::test_worker_refusals_preserve_evidence_without_legacy_fallback`). Qualification du worker canonique lui-même NOT_RUN : source OpenClaw hors des clones autorisés ; ne pas assimiler ces fixtures à ses reçus réels.
  - [x] 1.5.1 [CODE] Contrat statique des alias directs, fallbacks vides, scopes et budgets inchangés ; groupes manuels conservés, tests hermétiques (runtime NOT_RUN).
- [ ] 1.6 Réceptionner le worker explicite, l'inventaire et le check/dry-run des ressources ; aucun apply ni profil global.
  - [x] 1.6.1 [CODE] Raccorder le gate existant au moteur canonique v1 (transport épinglé, voies plan/dry-run/exécution), refuser le launcher Canvas legacy en v1 avant kubectl, tests hermétiques. Aucun routeur parallèle.
- [ ] 1.7 Après fusion du contrat commun PT-01/R2, vérifier extension Compose et wrappers contre fixtures/gates au même SHA. Réception H11/H20/PT-01 : trois passes réelles, un scheduler/écrivain, coût et alias attestés, arrêt/rollback sans coexistence ; NOT_RUN hors homelab. Complète 1.2/1.4.

- [x] 1.8 [hors-ligne] H20 : rendre le contrat de préflight hôte indépendant du réseau et des variables opérateur ; simuler les sondes DNS/TCP et vérifier le refus sur une cible en échec sans masquer les autres diagnostics. **31/12 — CODED/TESTED** sur les fixtures ; script de production et seuils inchangés. Recette réelle NOT_RUN.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.
