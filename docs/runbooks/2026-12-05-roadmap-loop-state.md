# Boucle roadmap du 05/12/2026 : état

Mode sprint ([skill](../../.agents/skills/nabla-roadmap-loop/SKILL.md)). Branche
dédiée `chore/roadmap-20261205`, créée depuis `origin/master` (`5772fd62`) après
que les correctifs de la session précédente (litellm → GPU workstation,
`smart-home-security` sans l'App HA) ont déjà atterri dans `master` via #501.
Passe de réception runtime (workstation/LAN/TrueNAS réellement accessibles,
`AGENT_EXECUTION_MODE=workstation`) : avancer les items qu'un agent hors-ligne
ne peut pas prouver.

## Compteur

| Passe | Début | Fin | Réconciliation |
|---|---|---|---|
| 1 | 05/12 | en cours | après la passe 3 |

## Journal

| Item | Statut | Preuve |
|---|---|---|
| H10 / arrêt réel Ollama NAS + GPU workstation | TESTED (observation 05/12) | TrueNAS `app.query` : App `ollama` **STOPPED** (confirmé via MCP read-only truenas, 05/12). Workstation `172.17.0.57:11434` sert 12 modèles dont `huihui_ai/qwen3.5-abliterated:4b`, `bonsai-2:9b`, `llama3.2:3b`, `nomic-embed-text` ; `nvidia-smi` : RTX 2060 6144 Mio, 4916 Mio utilisés (un modèle chargé). Le routage Ollama est donc bien déporté sur la workstation et l'App NAS reste arrêtée. Rollback inchangé : `midclt call -j app.start ollama`. Reste propriétaire : plafonds mémoire/démarrages nocturnes #492 à mesurer, worker Talos libvirt #489 `disabled` |
| H19 / App Compose HA legacy | DEPLOYED (cohérent) | App `home-assistant` **STOPPED** (05/12), données conservées ; la VM HAOS (H19) est un objet séparé hors App planner. Cohérent avec le `status: disabled` du compose |
| Dérive Sentry volontaire | cohérent | `sentry` et `sentry-clickhouse` **STOPPED** (05/12), attendu (mémoire `sentry-stopped-intentional-drift`). `clickhouse` partagé reste RUNNING |
| H21 / fenêtre de nuit FreshRSS | clarifié (pas une panne) | `freshrss` **STOPPED** en journée est **attendu** : `reconcile-cron-jobs.py` documente que FreshRSS ne tourne que dans la fenêtre de nuit (`nabla-night-window-start` 01:00 Lun-Sam, stop 07:00) et que le cron `fastapi-rss-publish` (`17 1-6 * * 1-6`) publie *dans* cette fenêtre, décalé du sync `:00`, pour qu'un exit non nul n'alerte que sur un vrai échec, pas sur FreshRSS planifié off. Le publish s'exécute via `docker exec … fastapi-sample … rss_relevance_live --publish` : sa sortie va au cron, pas aux logs du conteneur `sample`. **Preuve « nuit complète » (published, flux renouvelé, pas d'alerte parasite) NON FAITE** : le module `rss_relevance_live` vit dans fastapi-sample ; sa trace est côté Langfuse `nabla-homelab-rss-relevance` ou log cron/conteneur de la nuit 05/12 01:17–06:17, non lus cette passe |
| H16 / H04 Keycloak IAM (session IAM, passe 1) | DEPLOYED + ACCEPTED (GitHub) | Talos `keycloak` 1/1, image `26.8.2-optimized@sha256:69033bda…` ; Job `keycloak-config-cli-c2ab6201cf` réussi ; connexion GitHub du propriétaire acceptée (05/12). WAN via Cloudflare : `/realms/nabla` 200, `/realms/master`, `/admin/`, `/` 403. Entra : CODED, apply YubiKey NOT_RUN (parqué) |

## Questions parquées

- **H16 / IdP Entra (propriétaire)** : lancer `entra.yml` (plan puis apply YubiKey), puis `scripts/entra/mint-keycloak-broker-secret.py --apply`, `materialize-keycloak-idp-secret.py --apply` et `apply-keycloak-config.sh --apply` ; prévoir le lien fédéré explicite comme pour GitHub.

- **H21 / preuve de la nuit complète** : lire les traces Langfuse
  `nabla-homelab-rss-relevance` datées du 05/12 (fenêtre 01:17–06:17) ou le log
  cron TrueNAS du job `fastapi-rss-publish`, pour attester `published`, flux
  renouvelé et absence d'alerte parasite. Demande un accès côté fastapi-sample
  (Langfuse ou log conteneur) ; reliquats connus : lacune du dimanche après
  expiration 24 h, démarrage à froid GPU, rotation propriétaire de la clé
  LiteLLM exposée indirectement le 30/11.
- **Coordination multi-sessions** : trois sessions travaillent la roadmap sur ce
  checkout partagé unique ; PR ouverte #503 (`security/deception-profile-readiness`)
  pilotée par une autre session. Cette passe reste sur une branche distincte et
  ne touche pas `docs/roadmap-portfolio.md` pour éviter une divergence d'édition ;
  le bump de statut H10 (TESTED 05/12) sera plié au portfolio en réconciliation
  ou par le propriétaire.

## Laissé aux autres sessions

- Profils opérationnels TrueNAS / DECEPTION (TP-06/TP-07) : PR #503.
- GPU pilot / correction clé Prometheus : branches dédiées.
