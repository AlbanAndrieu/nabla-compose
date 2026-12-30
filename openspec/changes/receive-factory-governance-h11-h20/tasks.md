# Tâches — Software Factory et gouvernance GitHub

## 1. Résidus H11/H20/PT-01/SF-04/05

- [ ] 1.1 Recevoir santé etcd/SLOG avant charge, stockage PVC/RWO, PSA/CNI, réseau privé et séparation publication/worker ; no nouveau GPU avant W16.
- [ ] 1.2 Recetter H11/SF-04/05 avec OpenClaw : jobs, capacité, 13 scénarios, arrêt des anciens écrivains et rollback sans coexistence ; ne pas redéployer OpenHands legacy.
- [x] 1.3 [hors-ligne] PT-01 : adapter faits Compose au moteur canonique, parité sur fixtures H17 et gates natives au même SHA, conserver wrapper jusqu'à preuve. **24/12, CODED/TESTED :** extension `scripts/agent_plugins/compose_roadmap.py` (`pass-triage-plugin/v1`, source `docs/roadmap.md`, le portefeuille dépasse la limite d'entrée de 64 Kio) ; parité de l'ordre avec le triage natif et candidat H17 ancré testés, sorties acceptées par `plugin_response` du moteur. Enregistrement dans `PLUGINS` de nabla-openclaw (empreinte du fichier fusionné) et réception `NOT_RUN` ; `scripts/agent-pass-triage.py` reste actif (parcage, accès runtime, tâches hors ligne, maintenance).
- [ ] 1.4 H20 : App GitHub dédiée scopes minimaux, webhook HMAC, outbox, Slack sortie seule, refus dispatch privilégié ; parité Pre-commit Draft et contrôles exact HEAD avant retrait de doublons.

## PT-01/R2 — delta de conformité (25/12/2026)

- [ ] 1.5 [CODE] Qualifier les fixtures de refus de quota et de mismatch modèle avec le worker canonique et les preuves de scope, sans appel réel.
  - [x] 1.5.1 [CODE] Contrat statique des alias directs, fallbacks vides, scopes et budgets inchangés ; groupes manuels conservés, tests hermétiques (runtime NOT_RUN).
  - [x] 1.5.2 [CODE] Refus quota/modèle du contrat canonique épinglé dans `tests/fixtures/pass-routing/refusals.json`, propagation hermétique par le transport et cohérence avec le scope `openhands-pass`. Launcher attesté par empreinte Git et refus des liens symboliques ; deux tests négatifs rouges avant correctif, verts après.
  - **31/12 — CODED/TESTED partiel :** `uv run pytest -q tests/test_agent_pass_routing.py tests/test_litellm_use_case_groups.py` : 22 tests PASS. La tâche 1.5 reste ouverte : fixtures testées sur un double de transport, pas sur le worker canonique. Son exécution appartient au mainteneur nabla-openclaw (code externe non exécutable dans cette passe) ; aucun appel réel, clé, quota, profil ou déploiement modifié.
- [ ] 1.6 Réceptionner le worker explicite, l'inventaire et le check/dry-run des ressources ; aucun apply ni profil global.
  - [x] 1.6.1 [CODE] Raccorder le gate existant au moteur canonique v1 (transport épinglé, voies plan/dry-run/exécution), refuser le launcher Canvas legacy en v1 avant kubectl, tests hermétiques. Aucun routeur parallèle.
- [ ] 1.7 Après fusion du contrat commun PT-01/R2, vérifier extension Compose et wrappers contre fixtures/gates au même SHA. Réception H11/H20/PT-01 : trois passes réelles, un scheduler/écrivain, coût et alias attestés, arrêt/rollback sans coexistence ; NOT_RUN hors homelab. Complète 1.2/1.4.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.
