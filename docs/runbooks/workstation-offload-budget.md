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
Conserver les replis CPU `qwen-cpu` et `embedding-local` sur TrueNAS et les
restrictions existantes sur les clés ; aucun fallback implicite d'embeddings
entre modèles (index incompatibles). OpenRAG/Langflow utilisent déjà le proxy
workstation par configuration. Ne pas déplacer les gateways/états pour
déporter seulement le calcul.

Le fallback Ollama TrueNAS conserve 6 Gio, 1 requête parallèle, 2 modèles et
8k de contexte ; le maintien inactif passe de 30 à 5 minutes (CODED).
Cela réduit la résidence, pas le pic instantané ni nécessairement tout le
cache. Un `keep_alive` explicite côté client peut supplanter ce défaut
([Ollama FAQ](https://docs.ollama.com/faq)).
Sur la workstation, le défaut versionné était de 12h : cible CODED 15 min
en préservant le modèle, la réserve GPU et les réglages de concurrence.
Puissance/latence à froid à re-mesurer. Les requêtes actives ne sont pas
interrompues par le délai d'inactivité.

## Candidats et ordre proposé

Pas de cumul de pics provenant de cgroups ou fenêtres différents ; ne pas
confondre les limites avec la RAM effectivement utilisée. Voir le
[relevé ressources](2026-10-26-homelab-service-resource-inventory.md).
Les caps ci-dessous sont des enveloppes initiales **proposées**, non un
dimensionnement certifié ni une nouvelle déclaration dans le catalogue.

| Service | Décision | Cap pilote poste | Dépendances / retour |
| --- | --- | ---: | --- |
| Docling Serve CPU | 1 — convertir les documents à la demande | 2048 Mio, 2 CPU | OpenRAG : `DOCLING_SERVE_URL` ; vérifier aussi les sondes et les flux Langflow qui référencent l'URL locale, mêmes versions, test PDF non sensible ; retour au service TrueNAS |
| Immich ML seul | 2 — CPU ou CUDA à créneau réservé, pas le serveur/DB | 4096 Mio, 2 CPU (pilote) | Ajouter l'URL distante avant l'URL ML interne ; conserver repli local ; versions identiques, test indexation et recherche ; tester arrêt workstation |
| LanguageTool | 3 — CPU, seulement si client tolère l'arrêt du poste | 1536 Mio, 1 CPU | Conserver heap 1 Gio et données n-grams ; ne pas modifier les clients sans vérifier disponibilité/rollback |
| LocalAI | Différé — runtime IA potentiellement redondant | Non attribué | Auditer consommateurs, modèles et endpoint ; pas de deuxième runtime GPU permanent ; désactiver seulement si inutilisé |
| OpenClaw Devbox | Différé — exécution de code non fiable | Non attribué | Isolation forte (VM ou sandbox), pas de socket Docker/montage home du poste, secrets/proxy dédiés, persistance et retour TrueNAS à vérifier ; garder Gateway |
| Langflow | Conserver TrueNAS | — | SQLite, flux et chaîne OpenRAG ; déplacer les calculs, pas les workflows |
| Nexus / OpenSearch / Wazuh / PostgreSQL / Redis / ClickHouse / Kafka / Sentry / Home Assistant / Traefik / Gatus | Conserver TrueNAS | — | États, ingestion, sécurité, disponibilité et dépendances 24/7 ; la veille workstation ne doit pas casser les services de base |

Les trois premiers ne nécessitent pas de migration des données maîtres. Les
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
   traitement distant. Pour le changement de keep-alive TrueNAS,
   restaurer 30m si la latence répétée du repli devient gênante.
   Aucun changement runtime avant recette locale.
