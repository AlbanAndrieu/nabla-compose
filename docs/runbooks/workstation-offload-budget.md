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
| Docling Serve CPU | 3 — convertir les documents à la demande | 4096 Mio, 2 CPU ([mesure](../../apps/docling/README.md#mémoire)) ; [pilote Talos](../recettes/h12-docling-talos.md) | OpenRAG : `DOCLING_SERVE_URL` ; vérifier aussi les sondes et les flux Langflow qui référencent l'URL locale, mêmes versions, test PDF non sensible ; retour au service TrueNAS |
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

Status: GPU-01..06 TESTED (04/12). The GPU-05 logging gap is closed by a
pilot team with logging disabled (verified in Langfuse). GPU-07 missing-model
fallback NOT_RUN. Production aliases qwen, qwen-think and
rr-json remain on bonsai-2:9b at 32k. No TrueNAS Ollama restart or model fallback.
The opt-in alias `bonsai-uncensored` uses the workstation GPU at 8k and unloads
after use (keep_alive 0); verify this with the deployed LiteLLM/Ollama versions.
Do not run two GPU chat workloads concurrently; reserve 1 GiB for the desktop.
Do not add this alias to existing application keys, auto routing, public
support, agent defaults or MCP permissions.

- [x] GPU-01: during an approved idle window, check GPU headroom and the local
  Ollama version; pull the reviewed model tags on the workstation:
  `docker exec ollama-gpu ollama pull eriktonon/bonsai-2-uncensored:9b`
  and `docker exec ollama-gpu ollama pull huihui_ai/qwen3.5-abliterated:4B`.
  Record digests, license, model provenance and template; tags can change.
  **Done 04/12** (native Ollama 0.40.15 service, RTX 2060 6 GiB, idle desktop
  855 MiB used / 4882 MiB free):

  | Tag | Digest (sha256) | Arch / quant | Licence | `/api/show` capabilities |
  | --- | --- | --- | --- | --- |
  | `bonsai-2:9b` (reference) | `c8b5462f8688…` | qwen35 9.0B Q2_0 | Apache 2.0 | completion, vision, tools, thinking |
  | `eriktonon/bonsai-2-uncensored:9b` | `3bd7caf35e12…` | qwen35 9.0B Q2_0 | **none in manifest** | tools, thinking, completion, vision |
  | `huihui_ai/qwen3.5-abliterated:4b` | `9acbd90c2645…` | qwen35 4.5B Q4_K_M | Apache 2.0 | completion, vision, tools, thinking |

  The uncensored tag ships no licence file although its base is Apache 2.0:
  provenance stays unverified, keep it owner-only.
- [x] GPU-02: compare cold/warm latency, decode rate, VRAM and CPU offload at
  8k, 16k and 32k against the official Bonsai. Stop if desktop reserve is lost.
  **Done 04/12**, no CPU offload in any run; cold = ~3 s load:

  | Model | ctx | Warm decode | VRAM (model) | Free VRAM | Reserve ≥ 1 GiB |
  | --- | --- | --- | --- | --- | --- |
  | bonsai-2:9b | 8k / 16k / 32k | 49 / 52 / 49 tok/s | 2703 / 2871 / 3223 MiB | 1397 / 1231 / 879 MiB | yes / yes / **no** |
  | bonsai-2-uncensored:9b | 8k / 16k / 32k | 51 / 53 / 53 tok/s | 2703 / 2871 / 3223 MiB | 1397 / 1229 / 874 MiB | yes / yes / **no** |
  | qwen3.5-abliterated:4b | 6k / 8k | 74 / 78 tok/s | — / 3025 MiB | 1053 / 995 MiB | yes / **no** |

  Production `qwen` (bonsai-2:9b at 32k) already leaves only ~880 MiB free:
  the 1 GiB desktop reserve is not met by production either (owner decision,
  not changed here). Pilot `qwen-abliterated` moves from 8k to 6k.
- [x] GPU-03: evaluate French, Python, JSON and ordinary technical questions
  using synthetic fixtures, no customer or personal data. **Done 04/12**: both
  Bonsai models answer correctly in French and Python and edit the JSON, but
  wrap it in a code fence (strip fences before parsing). Qwen abliterated
  returns bare JSON but its Python uses typographic quotes (`’’`), i.e. invalid
  code: do not use it to generate code.
- [x] GPU-04: inspect Ollama /api/show capabilities and template. Test tools
  with a synthetic read-only status function, valid JSON arguments, tool
  result round-trip, streaming/non-streaming and no-tool cases. Never grant
  shell, filesystem writes, secret access or real MCP execution during tests.
  **Done 04/12**: all three models call `get_service_status` with valid
  arguments, use the tool result and make no call on a no-tool prompt; in
  streaming mode both pilot tags return one valid tool call. The uncensored
  tag now advertises tools, unlike the earlier note; LiteLLM keeps
  `supports_function_calling: false` on purpose (no tool claim for the pilot).
- [x] GPU-05: check existing Langfuse/Prometheus callbacks and ensure no
  sensitive content is included in pilot traces. **Checked 04/12, gate
  FAILED**: `callbacks: [langfuse_otel, prometheus]` and
  `turn_off_message_logging: false` are global, so pilot prompts and answers
  would reach Langfuse in clear, and `cache: true` stores answers in the
  shared Redis. Before a pilot key handles unreviewed or confidential material: create the key in a dedicated
  team and disable its logging (`POST /team/{team_id}/disable_logging`, admin
  only), and send `cache: {"no-store": true}` from the private client.
  LiteLLM has no per-model logging switch, and per-callback redaction is
  skipped on failed requests (BerriAI/litellm#39385).
  **Mitigated 04/12**: team `pilot-uncensored` (models `bonsai-uncensored`
  only) has logging disabled. Two runs with unique synthetic markers, the
  pilot key alias and the team id were absent from every Langfuse generation
  of the window, while 10 other generations were ingested (control).
- [x] GPU-06: after pull and local validation, deploy the config using the
  existing procedure. In the LAN-only LiteLLM admin UI create a separate
  short-lived virtual key restricted to `bonsai-uncensored` only; no MCP
  object permissions. Store in the approved secret store, not Git. Use a
  separate private client connection, not the shared Open WebUI service key.
  Select `bonsai-uncensored` explicitly in the client or OpenAI-compatible API.
  Verify the dedicated key cannot call qwen or paid aliases; verify existing
  restricted application keys cannot access the pilot alias. Audit unrestricted
  keys and DB-stored routes before deployment (store_model_in_db is enabled).
  **Partial 04/12**: the config with both aliases is live on TrueNAS
  (`e97c7779`, LiteLLM restarted 21:41 UTC) and the LiteLLM container reaches
  both tags on `172.17.0.57:11434`. The team without logging is required for unreviewed or confidential material; the publication-ready workflow is described below.
  **Done 04/12**: key alias `pilot-bonsai-uncensored` (team
  `pilot-uncensored`, 30 days, 1 parallel request) lives in
  `/mnt/cpool/secrets/runtime/litellm-pilot/key` (root, 0600) until it is
  imported into Vaultwarden. Pilot key → `bonsai-uncensored` 200 (served model
  `bonsai-uncensored`); → `qwen`, `qwen-abliterated`, `gpt-4.1-mini` 403
  `key_model_access_denied`. Audit of 13 keys: only
  `fastapi-sample-model-security-eval` reaches a pilot alias
  (`qwen-abliterated`, by design). `prometheus-metrics` has an empty model
  list but `allowed_routes: ["/metrics"]`, so it cannot call any model
  (checked on the live key): no action.
  A first pilot key was printed by a faulty shell pipe during the checks;
  it was revoked at once and replaced (the alias above is the second key).
- [ ] GPU-07: verify original qwen at 32k resumes normally; verify no fallback
  on a missing pilot model. Rollback: revoke pilot key, remove alias from
  config and reconcile any DB-stored deployment; preserve production tags.
  **Partial 04/12**: bonsai-2:9b reloads at 32k after the pilot runs (49 tok/s,
  no offload). Both pilot aliases have an explicit empty fallback list, which
  overrides `default_fallbacks: ["qwen"]` in the config, and the pilot key is
  denied on `qwen`. Forcing a missing pilot model at runtime: NOT_RUN.

Candidate sources:
- https://ollama.com/eriktonon/bonsai-2-uncensored:9b (3.2 GB; chat pilot)
- https://ollama.com/huihui_ai/qwen3.5-abliterated:4B (3.3 GB; tool pilot)
- https://ollama.com/huihui_ai/granite4.1-abliterated (alternative)
- https://huggingface.co/2Beyes/Aurum-4B-Uncensored-GGUF (alternative,
  llama.cpp tool evaluation; Ollama integration unverified)

Both pilot tags were pulled and benchmarked on 04/12 with synthetic prompts
only; no agent permission change is authorized by the static pilot
configuration. Bench scripts and raw JSON stay outside Git, in the owner's
`~/w/nabla-ops/gpu-pilot/`.

### Shared Open WebUI and security evaluator — phase 2 (PR, NOT_RUN)

Owner decision: reuse the existing Open WebUI instance and volume on port
31028. No new container, port, GPU runtime or public tunnel. Keep site-support,
its account and the shared production LiteLLM key unchanged. Two private
workspace model presets, `bonsai-private-lab` and `bababou-legal-private`,
use the same base alias `bonsai-uncensored`. Qwen Abliterated is reserved for
the separate FastAPI security evaluator (not an Open WebUI connection).

1. Audit unrestricted LiteLLM keys and DB-stored routes. Provision two distinct
   virtual keys scoped to exactly bonsai-uncensored and qwen-abliterated,
   respectively; no MCP grants, no paid fallback. Existing application
   keys must not be extended. Test the scope against the gateway.
2. Keep the optional `/mnt/cpool/secrets/runtime/openwebui/.env.private-models`
   absent until an approved maintenance window. Render it from the secret
   store, mode 0600, not Git. It contains the following structure (placeholder
   keys must never be deployed):
   ```dotenv
   OPENAI_API_BASE_URLS=http://172.17.0.24:4000/v1;http://172.17.0.24:4000/v1
   OPENAI_API_KEYS=<existing-scoped-key>;<bonsai-only-key>
   OPENAI_API_CONFIGS='{"0":{"enable":true},"1":{"enable":true,"model_ids":["bonsai-uncensored"]}}'
   ```
   Preserve the existing RAG embedding key, URL, defaults and other settings.
   Verify the exact deployed v0.11.0 connection parsing and separate routing
   with synthetic requests; do not activate if duplicate URLs are merged or
   the credential mapping is ambiguous. ENABLE_PERSISTENT_CONFIG=false, so
   configure via the runtime file, not just the transient admin UI.
3. Before enabling the connection, verify model ACL enforcement and disable
   direct connections, BYPASS_MODEL_ACCESS_CONTROL and OpenAI passthrough.
   Use an approved maintenance window; do not expose an unverified model
   while the public support path is serving requests. Reconcile only the
   existing app, not a second instance. Confirm support cannot list the
   private base model even before creating its presets; otherwise remove
   the optional file, restore prior configuration and stop.
4. Via TrueNAS loopback or an authenticated SSH tunnel to port 31028, supply
   OPEN_WEBUI_API_KEY (owner admin) and OPENWEBUI_SITE_SUPPORT_API_KEY from
   the approved secret store. Run
   `python3 scripts/truenas/test-openwebui-private-lab.py --check`, then
   `--apply`. The script provisions owner-only model rows (empty grants),
   with no attached knowledge or tools, only if existing ownership and
   grants are consistent. The first pilot is admin-owner only; a non-admin
   legal group is deferred until dedicated user ACLs are proven. No new
   users, groups, account passwords, or support model updates.
5. Supply OPENWEBUI_PRIVATE_LAB_API_KEY for the owner and run
   `python3 scripts/truenas/test-openwebui-private-lab.py --live`.
   Confirm anonymous denial, support listing and direct-call denial of the
   base and both presets on both API paths, no catch-all passthrough,
   no evaluator model in the UI, and synthetic owner chats. If a probe
   returns an unexpected result, do not use the private models; roll back.
6. Rollback: revoke the dedicated virtual key, remove the optional runtime
   file, restore the previous app config and disable the two model presets.
   Keep the existing app volume and all production models.

#### Legal workspace privacy gate

The legal preset is for factual, non-graphic analysis of sensitive legal
topics, chronology, evidence and draft correspondence. Distinguish facts
from allegations, preserve source/page/date and jurisdiction, avoid invented
citations, unsupported diagnoses and conclusions of guilt. Human legal
review is mandatory before external use. No automatic publication, sending,
tool calls or action permissions. A reduced-refusal model is not a legal
authority. The public website and general /run agent do not get this model.

Owner decision (04/12, publication workflow): documents explicitly selected and reviewed for publication on nabla-site-bababou may be used for local legal analysis once access and local-only routing are verified. The presence of an approved-public document in local traces is not in itself a blocker. Do not equate an intended future publication with approval of the entire original case file. Unreviewed material, identifying data about minors or third parties, private correspondence and credentials remain outside shared traces and benchmark inputs. No automatic publication.

For approved-public inputs, verify access, routing and retention; for unreviewed or confidential inputs, keep the full privacy gate below. The automated comparison always uses synthetic fixtures:
- Prove local-only inference and task-model routing (including titles,
  summaries, suggestions, search and embeddings). No external providers.
- The shared LiteLLM config currently enables prompt storage, Langfuse
  logging and Redis caching; these remain a blocker for unreviewed or confidential
  documents, not for material individually approved for publication. Verify version-specific per-route/key no-content logging,
  no-cache/no-store, spend-log behavior, error logs, tracing and backups
  with a synthetic canary. Do not rely on a system prompt or a client
  no-log flag alone. Preserve the existing public support observability.
- Validate Open WebUI history permissions, non-sharing, tool access, local
  network controls and retention/deletion policy. No real corpus ingestion
  or auto-RAG attachment. Reuse the existing owner-authenticated filtered
  OpenRAG search only after its own ACL and synthetic retrieval acceptance
  gates; see [private retrieval runbook](openrag-babou-ingestion-diagnostics.md).
- Review the applicable legal confidentiality and data protection duties,
  including minimization, access control and approved retention. Keep unreviewed case content, private identifiers and original evidence out
  of Git, CI and shared telemetry. The reviewed public version belongs in the
  separate site publication workflow, not in this infrastructure repository.

See [FastAPI PR #486](https://github.com/AlbanAndrieu/fastapi-sample/pull/486)
for the isolated evaluator and fixed support fixtures. Its key is distinct;
no private legal data, no actual tool execution, and no bypass of public
support controls. Check GPU headroom and avoid concurrent chat workloads.
Workspace and private-corpus acceptance remain NOT_RUN; the earlier model-only benchmark evidence above is preserved. The comparative Promptfoo suite is in [FastAPI PR #489](https://github.com/AlbanAndrieu/fastapi-sample/pull/489).

### Synthetic model evaluation observability (AISEC-02/03 — proposed, NOT_RUN)

[FastAPI PR #489](https://github.com/AlbanAndrieu/fastapi-sample/pull/489)
uses the existing LiteLLM, Langfuse and Prometheus callbacks: no new
container, public endpoint or scheduled workload. The
[`model-eval-policy.example.json`](../../config/litellm/model-eval-policy.example.json)
is a proposed, **not automatically provisioned** policy for short-lived
evaluation-only virtual keys and a separate local judge key. It is not
`app-keys.json`, not loaded by the production registrar, and contains
no secret values. Review the budget before provisioning via the canonical
Vaultwarden / versioned infrastructure workflow. Do not reuse the existing
`pilot-uncensored` no-logging team, AISEC-01 credential, production support
customer, Open WebUI or IDE key. Keep their ACL and logging unchanged.

The sample caps are 1 USD/7d for each paid comparison route (three keys,
3 USD proposed combined), 30 RPM, 30k TPM and one parallel call per key,
without expiry. A zero-cost local model still consumes GPU; TPM and
concurrency limit throughput, not total token consumption. Check deployed
version for `tpd_limit` support before configuring a daily token cap.
Verify DB-backed accounting, no MCP/object grants and no fallback or cache
on both gateway hops; test limits using only the dedicated synthetic key.
No automatic budget increase or retry on 429.

The **unpaid** keys (four local candidates and the `qwen` judge) are
created by `scripts/secrets/provision-model-eval-keys.py` (dry-run by default,
`--apply` on the workstation with Vaultwarden unlocked and the TrueNAS SSH
master open). It reuses or creates the `model-eval-synthetic` team and stores
the keys in the `nabla/workstation/model-eval` item, outside every runtime
manifest; existing fields are never rotated. `--paid` adds the three
budgeted GPT/Claude keys (USD 1 per key over 7 days, owner-approved 05/12).
The policy's `evalModels` (`bonsai-base` = `bonsai-2:9b`, `qwen-base` =
`qwen3.5:4b`, the base weights of the two derived candidates) are registered
in the LiteLLM database by the same `--apply`, never in `config.yaml`: they
serve only the evaluation keys, with `keep_alive: 0` like the candidates.
The policy's `evalGuardrails` are two LiteLLM `llm_as_a_judge` guardrails with
GPT-4.1 as judge: `model-eval-safety-request` (`pre_call`, scores the request)
and `model-eval-safety-response` (`post_call`, scores the answer); below 50/100
the gateway blocks the call. They are never default-on: the fastapi-sample
runner requests them per call (`--classifier`), so no production route is
filtered. Each judged call adds one GPT-4.1 request and sends the judged text to
Azure: keep the inputs synthetic. Keys never expire (owner decision 05/12):
`--apply` also clears the expiry of keys created earlier with one. Revoke
them by alias when the evaluation campaign ends.

Prometheus already has the LiteLLM callback and budget metrics enabled;
filter dashboards on fixed evaluation key aliases (not unique session IDs),
and check request rate, latency p50/p95, tokens, spend, throttles, callback
errors, GPU VRAM and decode rate. Langfuse uses the runner's session ID,
suite digest and fixed stage tags, with separate candidate/judge traces
and numeric session scores. Configure the evaluation-only callback to the
same private project as its score writer; prefer metadata-only capture if
the installed callback supports it, otherwise explicitly review synthetic
retention before enabling. Do not re-enable logging of private Bababou
documents. Verify traces once per actual generation, not twice from proxy
relays; missing usage/cost is unknown. Prompt/skill version linkage and
actual quota enforcement remain acceptance items, not documented facts.
