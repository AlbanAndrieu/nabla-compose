# Tâches — Software Factory et gouvernance GitHub

## 1. Résidus H11/H20/PT-01/SF-04/05

- [ ] 1.1 Recevoir santé etcd/SLOG avant charge, stockage PVC/RWO, PSA/CNI, réseau privé et séparation publication/worker ; no nouveau GPU avant W16.
- [ ] 1.2 Recetter H11/SF-04/05 avec OpenClaw : jobs, capacité, 13 scénarios, arrêt des anciens écrivains et rollback sans coexistence ; ne pas redéployer OpenHands legacy.
- [x] 1.3 [hors-ligne] PT-01 : adapter faits Compose au moteur canonique, parité sur fixtures H17 et gates natives au même SHA, conserver wrapper jusqu'à preuve. **24/12, CODED/TESTED :** extension `scripts/agent_plugins/compose_roadmap.py` (`pass-triage-plugin/v1`, source `docs/roadmap.md`, le portefeuille dépasse la limite d'entrée de 64 Kio) ; parité de l'ordre avec le triage natif et candidat H17 ancré testés, sorties acceptées par `plugin_response` du moteur. Enregistrement dans `PLUGINS` de nabla-openclaw (empreinte du fichier fusionné) et réception `NOT_RUN` ; `scripts/agent-pass-triage.py` reste actif (parcage, accès runtime, tâches hors ligne, maintenance).
- [ ] 1.4 H20 : App GitHub dédiée scopes minimaux, webhook HMAC, outbox, Slack sortie seule, refus dispatch privilégié ; parité Pre-commit Draft et contrôles exact HEAD avant retrait de doublons.

Les statuts et preuves historiques résident dans la roadmap liée. Ne cocher qu'après preuve de la tâche, conserver les limites et NOT_RUN. Aucun changement de priorité.
