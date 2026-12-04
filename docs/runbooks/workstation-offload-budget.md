# Déport de traitements TrueNAS → workstation (H10/H12)

**30/11/2026 — proposition, CODED / recette LAN NOT_RUN.**
Les PR [#459](https://github.com/AlbanAndrieu/nabla-compose/pull/459)
(plafonds mémoire et événements cgroup) et
[site #344](https://github.com/AlbanAndrieu/nabla-site-alban/pull/344)
(128 Go / miroir SSD) sont fusionnées, pas nécessairement appliquées.
Ce runbook n'autorise ni nouvelle exposition ni migration automatique.

## Architecture et preuves

Le [relevé workstation du 7 et 13/11](https://github.com/AlbanAndrieu/ansible-workstation/blob/master/docs/gpu-llm-workstation.md)
indiquait environ 62 Gio de RAM, i7-9700K 8 cœurs, RTX 2060 6 Go ; le bureau
occupait alors ~1 Go de VRAM. Bonsai-2:9b (32k) utilisait ~3,4 Go sur GPU.
Ce sont des mesures historiques, pas une mesure du poste aujourd'hui.

Les routes LiteLLM TrueNAS `qwen`, `qwen-think`, `rr-json` utilisent déjà
Ollama workstation ; `embedding` et `fastapi-qwen` passent par son LiteLLM.
Décision opérateur du 30/11 : Ollama exclusivement sur la workstation.
Retirer qwen-cpu et les replis NAS, conserver embedding-local sur le même
nomic-embed-text distant (digest et dimensions à vérifier). Aucun repli
implicite vers un modèle payant ou un autre modèle d'embedding.
L'App TrueNAS est déclarée stopped/disabled ; ses datasets sont conservés.
Le NAS doit rester arrêté lorsque le poste est indisponible : les clients
locaux échouent explicitement, sans démarrage automatique du NAS.
Les modèles et le contexte du GPU restent inchangés.

Sur la workstation, le défaut versionné était de 12h : cible CODED 15 min
en préservant le modèle, la réserve GPU et les réglages de concurrence.
Puissance/latence à froid à re-mesurer. Les requêtes actives ne sont pas
interrompues par le délai d'inactivité.

## Candidats et ordre validé

Pas de cumul de pics provenant de cgroups ou fenêtres différents ; ne pas
confondre les limites avec la RAM effectivement utilisée. Voir le
[relevé ressources](2026-10-26-homelab-service-resource-inventory.md).
Les caps ci-dessous sont des enveloppes initiales **proposées**, non un
dimensionnement certifié ni une nouvelle déclaration dans le catalogue.

| Service | Décision | Cap pilote poste | Dépendances / retour |
| --- | --- | ---: | --- |
| Ollama workstation | 1 — bascule prioritaire | existant ; mesurer la charge réelle | LiteLLM, mêmes modèles et clés ; voir recette ci-dessous |
| OpenClaw Devbox | 2 — déport validé, implémentation ultérieure | 3072 Mio, 2 CPU (proposition) | VM isolée, pas de socket Docker ni montage home, secrets et proxy dédiés ; garder Gateway TrueNAS |
| Docling Serve CPU | 3 — convertir les documents à la demande | 2048 Mio, 2 CPU | OpenRAG : `DOCLING_SERVE_URL` ; vérifier aussi les sondes et les flux Langflow qui référencent l'URL locale, mêmes versions, test PDF non sensible ; retour au service TrueNAS |
| Immich ML seul | 4 — CPU ou CUDA à créneau réservé, pas le serveur/DB | 4096 Mio, 2 CPU (pilote) | Ajouter l'URL distante avant l'URL ML interne ; conserver repli local ; versions identiques, test indexation et recherche ; tester arrêt workstation |
| LanguageTool | 5 — CPU, seulement si client tolère l'arrêt du poste | 1536 Mio, 1 CPU | Conserver heap 1 Gio et données n-grams ; ne pas modifier les clients sans vérifier disponibilité/rollback |
| LocalAI | Différé — runtime IA potentiellement redondant | Non attribué | Auditer consommateurs, modèles et endpoint ; pas de deuxième runtime GPU permanent ; désactiver seulement si inutilisé |
| Langflow | Conserver TrueNAS | — | SQLite, flux et chaîne OpenRAG ; déplacer les calculs, pas les workflows |
| Nexus / OpenSearch / Wazuh / PostgreSQL / Redis / ClickHouse / Kafka / Sentry / Home Assistant / Traefik / Gatus | Conserver TrueNAS | — | États, ingestion, sécurité, disponibilité et dépendances 24/7 ; la veille workstation ne doit pas casser les services de base |

Docling, Immich ML et LanguageTool ne nécessitent pas de migration des données maîtres. Les
modèles/cache de traitement peuvent résider sur le NVMe workstation ; pas
de duplication de base, ni de montage général du pool. Docling reçoit des
documents et Immich des aperçus : limiter réseau/firewall au seul appelant
TrueNAS, sans WAN/tunnel public ; isolation et confidentialité dès le pilote.
Pas de deuxième service permanent dans le catalogue : une instance
temporaire de test isolée, puis placement et sondes réconciliés si accepté.
Le ML distant Immich permet des URLs séquentielles avec repli local
([documentation](https://docs.immich.app/guides/remote-machine-learning/)).
Si le repli est gardé, l'économie réelle vient surtout des pics de calcul,
pas de la disparition du conteneur au repos.

## Préflight de capacité (sur le poste, sans privilège)

Plafond initial de **8 Gio cumulés** pour les *nouveaux* déports, pas pour
les workloads déjà présents. Garder au moins max(16 Gio, 25 % de MemTotal)
de MemAvailable après le pire cas de croissance. Commencer par un seul
service CPU, à la demande, avec cap mémoire dur, quota CPU et concurrence
1. Ce sont des seuils de prudence ajustables après une observation de
plusieurs jours, pas les limites matérielles.

```bash
AGENT_EXECUTION_MODE=workstation python3 scripts/workstation/check-offload-budget.py \
  --check --requested-mib 2048 --reserved-mib 0

nvidia-smi --query-gpu=memory.total,memory.used,memory.free,utilization.gpu \
  --format=csv
ollama ps
```

Exemple avec Docling 2048 Mio déjà admis, demander Immich 4096 Mio en
remplaçant `--reserved-mib 0` par `--reserved-mib 2048` et
`--requested-mib 2048` par `--requested-mib 4096`. Réserver les caps réels
de tous les nouveaux déports, y compris ceux au repos. La marge est
délibérément conservatrice : elle retranche de MemAvailable ces caps
entiers, même quand une partie est déjà consommée. Six mesures espacées de
3 s ; sortir `BLOCKED` si budget insuffisant, PSI mémoire some >= 1 %,
full >= 0,1 %, ou load1/core >= 0,75. Voir
[PSI Linux](https://docs.kernel.org/accounting/psi.html).
`CANDIDATE` (code 0) est un préflight, pas une autorisation ; `BLOCKED`
(code 1) et `UNVERIFIED` (code 2) ne lancent rien. GPU non évalué par
ce calcul : le vérifier séparément, jamais deux traitements GPU lourds
ensemble. Réserver au moins 1 Gio de VRAM au bureau sur la carte 6 Go,
puis mesurer le pic du workload et privilégier les créneaux sans LLM.
Une RAM libre élevée ne garantit pas la disponibilité GPU.

## Réception et rollback

1. Relever TrueNAS et poste (RAM/PSI/charge/VRAM) avant le changement pendant
   une session réelle de travail, puis une charge représentative du pilote.
   Sur TrueNAS utiliser `diagnose-performance.sh --memory-peaks` et
   `--memory-events` (même durée de vie des cgroups).
2. Après approbation d'un seul pilote, versionner sa définition sur
   workstation (cap, CPU, port privé, aucun socket Docker), conserver
   les données et config TrueNAS de retour. Ne pas exposer un port ML sans
   règle LAN restrictive vérifiée ni valider avec de vrais dossiers privés.
3. Tester les requêtes, readiness, latence, reprise après arrêt du poste,
   absence d'OOM et réactivité du bureau. Vérifier les consommateurs
   directs, le catalogue et les sondes avant toute bascule de production.
4. Comparer sur 24–72 h `MemAvailable`, PSI, événements cgroup, VRAM et
   santé des services ; suspendre le nouveau traitement si réserve/PSI
   franchis, CPU saturé, dégradation visible ou erreur. Le préflight
   est ponctuel et ne suspend rien automatiquement.
5. Revenir à l'URL et au service local, puis arrêter seulement le
   traitement distant. Pour Ollama, rollback manuel : restaurer le SHA antérieur,
   régénérer les projections, remettre l’App en running/active et rétablir les routes.
   Aucun changement runtime avant recette locale.

## Bascule Ollama — recette opérateur (NOT_RUN)

1. Vérifier depuis TrueNAS l'accès privé à la workstation et les tags :
   `curl --fail --max-time 10 http://172.17.0.57:11434/api/tags`.
   Vérifier bonsai-2:9b et nomic-embed-text ; comparer le digest du modèle
   d'embedding et la dimension avec le NAS, sans afficher de données privées.
2. Inventorier consommateurs directs (Open WebUI, OpenRAG, Langflow, Paperless,
   FastAPI, Reactive Resume, OpenClaw, clés LiteLLM et modèles persistés en DB).
   `store_model_in_db: true` : vérifier les anciennes routes qwen-cpu et
   embedding-local via l'administration authentifiée ; ne pas effacer de clé
   ou de modèle non concerné. Supprimer/réconcilier uniquement les routes obsolètes.
3. Régénérer les catalogues V2 et consommateurs avec les générateurs canoniques
   du dépôt ; vérifier l'entité Ollama TrueNAS disabled et la sonde GPU workstation
   active. Ne pas modifier les JSON générés à la main. Exécuter la quality gate.
4. Déployer uniquement la configuration LiteLLM, puis tester avec les clés
   existantes les routes qwen, qwen-think, rr-json, embedding, embedding-local,
   fastapi-qwen et workstation-qwen ; preuve de chat/outils et embeddings
   compatibles, cache froid, aucun appel vers :30068. Vérifier les URLs dans
   les paramètres applicatifs persistés et les sondes avant arrêt.
5. Après réussite de tous les contrôles, arrêter l'App TrueNAS via
   `sudo midclt call -j app.stop ollama` (pas de suppression de données).
   Vérifier `sudo midclt call app.query '[["id","=","ollama"]]' | jq -r '.[0].state'`
   et l'absence de redémarrage par le cron/réconciliateur après un cycle.
6. Si le poste est éteint, l'inférence locale est indisponible. Aucun fallback
   NAS ni paiement implicite. En cas de régression, rollback manuel de l'ensemble
   routes, état déclaré et artefacts générés avant de relancer l'App.

## Devbox — phase 2 (PLANNED)

Garder OpenClaw Gateway sur TrueNAS. Avant déplacement de Devbox, valider le
préflight de 3072 Mio/2 CPU dans la VM dédiée, le mode d'exécution distant
réellement supporté par OpenClaw, les clones Git et les modifications non
poussées, le proxy egress, l'accès minimal GitHub et la file de travaux.
Pas de double cron. Tester le refus d'accès au home, au socket Docker hôte et
aux secrets non autorisés, puis couper l'ancien worker après preuve de parité.
Mettre à jour le sous-module propriétaire et les entités V2 au moment de la
bascule ; aucun déploiement Devbox dans ce lot.

## GPU model switch — private pilot (04/12/2026)

Status: CODED / runtime NOT_RUN. Production aliases qwen, qwen-think and
rr-json remain on bonsai-2:9b at 32k. No TrueNAS Ollama restart or model fallback.
The opt-in alias `bonsai-uncensored` uses the workstation GPU at 8k and unloads
after use (keep_alive 0); verify this with the deployed LiteLLM/Ollama versions.
Do not run two GPU chat workloads concurrently; reserve 1 GiB for the desktop.
Do not add this alias to existing application keys, auto routing, public
support, agent defaults or MCP permissions.

- [ ] GPU-01: during an approved idle window, check GPU headroom and the local
  Ollama version; pull the reviewed model tags on the workstation:
  `docker exec ollama-gpu ollama pull eriktonon/bonsai-2-uncensored:9b`
  and `docker exec ollama-gpu ollama pull huihui_ai/qwen3.5-abliterated:4B`.
  Record digests, license, model provenance and template; tags can change.
- [ ] GPU-02: compare cold/warm latency, decode rate, VRAM and CPU offload at
  8k, 16k and 32k against the official Bonsai. Stop if desktop reserve is lost.
- [ ] GPU-03: evaluate French, Python, JSON and ordinary technical questions
  using synthetic fixtures, no customer or personal data.
- [ ] GPU-04: inspect Ollama /api/show capabilities and template. Test tools
  with a synthetic read-only status function, valid JSON arguments, tool
  result round-trip, streaming/non-streaming and no-tool cases. Never grant
  shell, filesystem writes, secret access or real MCP execution during tests.
  Bonsai uncensored does not advertise tool calling; Huihui Qwen3.5 4B
  advertises tools but real compatibility remains NOT_RUN.
- [ ] GPU-05: check existing Langfuse/Prometheus callbacks and ensure no
  sensitive content is included in pilot traces.
- [ ] GPU-06: after pull and local validation, deploy the config using the
  existing procedure. In the LAN-only LiteLLM admin UI create a separate
  short-lived virtual key restricted to `bonsai-uncensored` only; no MCP
  object permissions. Store in the approved secret store, not Git. Use a
  separate private client connection, not the shared Open WebUI service key.
  Select `bonsai-uncensored` explicitly in the client or OpenAI-compatible API.
  Verify the dedicated key cannot call qwen or paid aliases; verify existing
  restricted application keys cannot access the pilot alias. Audit unrestricted
  keys and DB-stored routes before deployment (store_model_in_db is enabled).
- [ ] GPU-07: verify original qwen at 32k resumes normally; verify no fallback
  on a missing pilot model. Rollback: revoke pilot key, remove alias from
  config and reconcile any DB-stored deployment; preserve production tags.

Candidate sources:
- https://ollama.com/eriktonon/bonsai-2-uncensored:9b (3.2 GB; chat pilot)
- https://ollama.com/huihui_ai/qwen3.5-abliterated:4B (3.3 GB; tool pilot)
- https://ollama.com/huihui_ai/granite4.1-abliterated (alternative)
- https://huggingface.co/2Beyes/Aurum-4B-Uncensored-GGUF (alternative,
  llama.cpp tool evaluation; Ollama integration unverified)

No model has been pulled or benchmarked by this change; no live deployment
or agent permission changes are authorized by the static pilot configuration.
