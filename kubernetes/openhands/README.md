# OpenHands Community — pilote Talos privé (H11 / SF-05)

Décision du 05/12/2026 : une seule personne, une instance communautaire,
pas d'exposition publique ou de licence Enterprise. Voir [H11](../../docs/roadmap-portfolio.md)
et [SF-04/SF-05](https://github.com/AlbanAndrieu/nabla-openclaw/pull/58).
Pas de GitOps : installation par `scripts/talos/install-openhands.sh`.
**DEPLOYED le 07/12/2026** (pilote privé, sans LLM ni GitHub) ; ACCEPTED NOT_RUN.

## Pilote installé (06-07/12/2026)

| Élément | État observé |
| --- | --- |
| Nœuds | `taloswk01` et `taloswk02` démarrés et Ready (Talos 1.13.9, k8s 1.36.3) ; autostart des 3 VMs réactivé par `resume-stopped-talos-vms.py` |
| Plan de contrôle | `openhands-0` sur `taloswk01` (label `node-role.nabla/factory-control`, 4 Gio fixes) |
| Stockage | zvol dédié 20 Gio → volume Talos `openhands` (xfs, `/var/mnt/openhands`) → PV local `Retain` + PVC `openhands-state` Bound |
| Clés | `openhands-keys` (OH_SECRET_KEY, clé de session) et `openhands-agent-servers` générées sans affichage, jamais régénérées |
| Workers | `agent-server-taloswk02` et `agent-server-taloswkws` (VM Workstation, tolérance du taint `node-role.nabla/test` seule ; 07/12) (agent-server 1.66.0 déployé ; 1.67.0 verrouillé avec le canvas 1.51.0, upgrade NOT_RUN ; digest épinglé), rootfs en lecture seule, sans jeton ni état durable ; clé de session en fichier de config (401 sans clé, 200 avec) |
| Réseau | deny-all effectif sur Cilium (07/12), puis `lan-access.yaml` : entrée du canvas depuis le seul Traefik TrueNAS (172.17.0.24 → NodePort 30800, `externalTrafficPolicy: Local`), sortie vers le seul LiteLLM `172.17.0.24:4000` ; internet et DNS restent bloqués |
| LiteLLM | canvas : clé `openhands` (`OPENHANDS_LITELLM_API_KEY`) ; passes sur worker : clé `openhands-pass` (`OPENHANDS_PASS_LITELLM_API_KEY`, 23/12), Vaultwarden `nabla/prod/openhands`, plafonds 10 et 20 USD / 7 jours sur le groupe `coder` et ses relais |
| Analyse | Checkov (config du dépôt) sur `agent-servers.yaml` + `namespace-policy.yaml` : 90 PASS, 0 FAIL, sans exclusion |
| Santé | `/alive` et `/ready` 200 par port-forward, canvas et worker |
| Télémétrie | opt-out complet (navigateur, agent-server, LiteLLM) en plus du deny-all |

Accès opérateur : `https://openhands.int.albandrieu.com` (LAN seul, basic auth
du tableau de bord Traefik, route `apps/traefik`), puis la clé de session.
DEPLOYED et ACCEPTED le 07/12 à 21:50 (Traefik redéployé) : Pi-hole résout vers
`172.17.0.24`, certificat valide, 401 sans identifiants, `/canvas/` en 200 avec le
login Vaultwarden `nabla/prod/traefik` (utilisateur corrigé le 07/12) :

```bash
kubectl -n openhands get secret openhands-keys -o jsonpath='{.data.sessionApiKey}' | base64 -d | wl-copy
```

Réglages LLM dans l'interface (chiffrés par `OH_SECRET_KEY`) : modèle
`litellm_proxy/coder`, URL de base `http://172.17.0.24:4000`, clé API copiée
depuis Vaultwarden `nabla/prod/openhands`. Secours sans Traefik :
`kubectl -n openhands port-forward --address 127.0.0.1 svc/openhands 8000:8000`. Pour un worker :
`kubectl -n openhands port-forward --address 127.0.0.1 svc/agent-server-taloswk02 8101:8000`,
puis « Manage backends → Add a backend » avec `http://127.0.0.1:8101` et la clé :
`kubectl -n openhands get secret openhands-agent-servers -o jsonpath='{.data.taloswk02\.json}' | base64 -d | jq -r '.session_api_keys[0]' | wl-copy`. Le navigateur parle directement au worker ;
l'automation planifiée reste sur l'agent-server du canvas (limite amont).

**LLM et GitHub (18/12/2026, décision du propriétaire du 17/12 : créer des PR comme la
devbox OpenClaw).** `github-egress.yaml` (Cilium) ouvre la résolution DNS et le 443
vers les seuls noms GitHub, pour le canvas et les workers.
`scripts/talos/configure-openhands-llm-github.sh check|apply` (via `bw-session run`)
pose le profil `coder` sur `litellm_proxy/coder` (ni Claude ni modèle local) avec la clé `openhands`, et les
secrets `GITHUB_TOKEN`/`GH_TOKEN` = jeton fine-grained de la devbox (Vaultwarden
`nabla/prod/github`, champ `GITHUB_ACCESS_TOKEN_OPENCLAW_DEVBOX` : 5 dépôts,
Contents et Pull requests, ni Workflows ni Administration). Le jeton est le même
que celui de la devbox : sa révocation coupe les deux. La séparation
worker/publication de SF-04 n'est pas encore en place : le worker peut pousser
une branche et ouvrir une PR, jamais fusionner (protection de `master`).
Rollback : `kubectl delete -f kubernetes/openhands/github-egress.yaml`, `apply`
avec `OPENHANDS_MODEL=litellm_proxy/gpt-4.1`, puis suppression des deux secrets
(`DELETE /api/settings/secrets/<nom>`).

**Lancer une tâche par l'API (recette SF-05 du 20/12, nabla-site-alban#415).**
Une conversation créée par `POST /api/conversations` ne reçoit pas les secrets
enregistrés : l'agent voit `GITHUB_TOKEN` vide. `scripts/talos/start-openhands-task.sh
<consigne.txt> [max_iterations]` les référence par `LookupSecret` vers
`/api/settings/secrets/<nom>` du canvas, lance la conversation avec le profil
d'agent actif, attend au plus 30 min et affiche la réponse finale, sans afficher
la clé de session.

**Passes roadmap par OpenHands (23/12/2026).** `scripts/agent-pass-gate.sh <clone>`
confie la passe au canvas ; `start-openhands-task.sh` refuse un profil Claude et journalise modèle et coût. Le pod n'a de sortie que vers GitHub : les tests
tournent dans un venv hors ligne posé sur le volume persistant par
`scripts/talos/seed-openhands-test-venv.sh check|apply` (wheels du groupe `test` de `uv.lock`,
téléchargées depuis la workstation). Un `pip install` dans le canvas (2 CPU, 4 Gio) a rendu
l'agent-server muet et relancé le pod.

Lancer et suivre une passe depuis la workstation (modèle, coût et PR livrée dans le journal) :

```bash
bw-session run scripts/talos/configure-openhands-llm-github.sh apply   # une fois : profil coder
bash scripts/agent-pass-gate.sh ~/w/nabla-ops/clones/cf/nabla-compose
grep -hE '^OPENHANDS_|LIVRAISON' "$(ls -t ~/w/nabla-ops/logs/agent-pass-nabla-compose-*.log | head -1)"
```

Budget de la clé `openhands` épuisé (10 USD / 7 jours), sur TrueNAS, plafond inchangé :
`sudo python3 scripts/truenas/register-litellm-app-keys.py --alias openhands --reset-spend`.

Suite, avec sa recette : sauvegarde du PV vers TrueNAS.
Rollback : `kubectl delete -f <plan>/lan-access.yaml -f <plan>/agent-servers.yaml -f <plan>/rendered.yaml`
(namespace, PV/PVC, données et clés conservés), puis
`resume-stopped-talos-vms.py --stop` pour reparquer Talos.

## Sources et frontière de sécurité

Chart [Agent Canvas amont](https://github.com/OpenHands/OpenHands/tree/2c5f235a021bfcbe5c30bcc5e72cd082c87f9fb8/helm/agent-canvas)
0.1.0, app 1.51.0, révision exacte dans `source-lock.json`. Le chart est
expérimental : UI, Agent Server et Automation Server dans un StatefulSet,
sans isolation par exécution. Le PVC conserve état SQLite, clés générées
et espace de travail. Aucun secret réel, dépôt de production ni exécution
autonome sur cette instance tant que la séparation des runners n'est pas
prouvée. Le registre GHCR est interrogé le 09/12 : le commit verrouillé est
celui du tag git `v1.51.0`, et le tag de release `1.51.0` résout vers le même
index que le build `sha-2c5f235`. L'index OCI,
les deux manifestes et configurations Linux amd64/arm64 ont été vérifiés
par SHA-256 ; leurs labels OCI source/révision/version correspondent au
commit et à 1.51.0. Les workers suivent `versions.agentServer` de
`config/defaults.json` amont à ce commit (agent-server 1.67.0, digest d'index).
Montée de version : clone amont au commit du lock, puis
`OPENHANDS_CHART_ROOT=<clone> scripts/talos/install-openhands.sh check`, puis `apply`
(idempotent, clés et PVC conservés). Ce build exact est épinglé par digest dans les valeurs
et le lock ; ce n'est pas une release signée vérifiée ni une preuve de
démarrage. Vérifier la provenance/signature selon la politique du homelab
et accepter explicitement le build par commit avant installation. Aucun
fallback sur latest ou sur un ancien tag.

- Nœud CPU permanent Talos, label explicite `node-role.nabla/factory-control=true`
  seulement après mesure et validation opérateur. Pas de GPU requis.
- Namespace dédié (Pod Security Restricted), ServiceAccount sans jeton ni
  rôle, ClusterIP, pas d'Ingress, NodePort, LoadBalancer, tunnel ou route
  publique. Le deny-all réseau initial ne laisse volontairement passer
  aucun trafic entre workloads ; vérifier l'efficacité sur le CNI existant.
- Créer préalablement `openhands-state` en RWO, volume bloc/local non-NFS,
  capacité initiale proposée 20 Gio. Vérifier la classe disponible, les
  droits UID 10001, sauvegarde cohérente SQLite, restauration et panne du
  nœud. Ne pas utiliser implicitement la classe NFS ni changer le CSI.
- TrueNAS reste propriétaire du Gateway OpenClaw, de LiteLLM, Langfuse
  et des sauvegardes privées. Ajouter seulement les flux DNS et
  LiteLLM/broker strictement identifiés après recette ; aucun réseau admin.
- Consultation opérateur : port-forward local au travers de l'API
  Kubernetes authentifiée (après installation). Pas de kubeconfig dans
  OpenHands. Ne pas écouter sur toutes les interfaces.

## Vérification hors ligne avant recette

Le script refuse les fichiers amont modifiés (y compris les fichiers
additionnels dans le chart), une variante de révision, un rendu non
conforme ou une image sans digest. Il exécute uniquement `helm lint` et
`helm template` sur un clone local préalablement revu, sans appel au cluster.

```bash
python3 scripts/talos/prepare-openhands.py --chart-root /chemin/OpenHands
```

**05/12, vérifié hors ligne :** Helm 3.19.5, checksum de l'archive vérifié,
chart 0.1.0, les quatre objets rendus (ServiceAccount, deux Services,
StatefulSet), digest OCI et garde réseau statique PASS. Le rendu réellement
testé est conservé comme fixture dans `tests/fixtures/openhands/rendered.yaml`,
pas comme déploiement. L'admission PSA, la persistance, le CNI, les ressources
et les workers restent **NOT_RUN**. Un candidat statiquement valide ne
prouve pas le démarrage.

### Stockage : deux options, aucun nouveau pilote CSI implicite

Les classes du dépôt `nabla-truenas-nfs` et `nabla-truenas-nfs-retain`
utilisent toutes deux NFS. Leur présence ne prouve pas une classe bloc
connectée. Ne pas utiliser la classe par défaut, ne pas modifier NFS/Hermes.

- Si une classe bloc RWO avec système de fichiers et locking POSIX est
  effectivement disponible, faire vérifier le **provisioner**, les paramètres,
  le mode de binding, la rétention, la capacité et la restauration avant
  de générer un PVC avec cette classe.
- Sinon, option locale Talos : sur un nœud CPU permanent, réserver un
  volume dédié de 20 Gio minimum, monté en écriture sous
  `/var/mnt/openhands` et accessible au kubelet. Vérifier la capacité,
  le périphérique et le montage depuis la Workstation autorisée via
  `talosctl get volumestatus` et `talosctl get mountstatus`. Ne pas
  provisionner/formater un disque existant depuis cette procédure.
  Le plan génère une StorageClass non-default sans provisioner, un PV
  local enregistré en `Retain` avec affinité sur le nœud et le label
  factory-control, et le PVC dédié. Voir [volumes locaux Kubernetes](https://kubernetes.io/docs/concepts/storage/volumes/#local).
  Le volume local n'est **pas hautement disponible** : prévoir une
  sauvegarde cohérente hors nœud vers TrueNAS et un test de restauration.

Génération d'un lot **hors GitOps**, dans un nouveau dossier, avec une
seule stratégie. Ces exemples ne sont pas des commandes d'installation.

```bash
# Option A : classe bloc déjà vérifiée par l'opérateur.
python3 scripts/talos/prepare-openhands.py --chart-root /chemin/OpenHands \
  --storage-class NOM_CLASSE_BLOC --output-dir /tmp/openhands-plan

# Option B : volume dédié déjà monté sur le nœud CPU vérifié.
python3 scripts/talos/prepare-openhands.py --chart-root /chemin/OpenHands \
  --local-node NOM_NOEUD_CPU --output-dir /tmp/openhands-local-plan
```

Le reçu JSON contient le digest du rendu, des statuts séparés et
`runtime: NOT_RUN`. Le script n'atteste ni l'existence ni le type de
la classe réelle ; le refus du mot NFS seul ne remplace pas la vérification
du provisioner et de ses paramètres. L'option locale suppose un disque
déjà préparé et monté : aucun partitionnement, formatage ou apply Talos.
Confirmer que l'affinité correspond à un unique nœud Ready, CPU permanent,
sans taint non toléré, avec les ressources nécessaires.

### Recette Workstation avant installation (lecture seule)

- Depuis un clone à jour, mode workstation et contexte Kubernetes/Talos
  explicitement sélectionné : inventaire `kubectl get nodes` et
  `kubectl get storageclass` ; vérifier label, ressources libres, classe,
  rétention et accès kubelet au volume si local. Ne pas publier les secrets
  ni les paramètres privés dans la PR.
- Vérifier l'absence de namespace/release OpenHands inattendus, l'absence
  de route publique et l'effectivité de NetworkPolicy avec le
  [smoke réseau existant](../../scripts/talos/smoke-networkpolicy-enforcement.sh)
  selon son propre périmètre et autorisation. La policy initiale interdit
  tout flux de pod ; pas de LLM, GitHub ni automatisation en pilote.
- Après accord du propriétaire sur stockage, image et rollback : valider
  les manifests côté serveur, installer uniquement ce lot privé dans
  l'ordre Namespace/deny-all → stockage retenu et PVC → chart épinglé.
  Ne pas attendre Bound avant la création du pod si la classe est
  WaitForFirstConsumer. La suppression de la release ne doit ni supprimer
  le PVC ni le namespace. Interdire toute suppression de PV/PVC/données.
- Vérifier Pod Ready, accès port-forward localhost et /alive, refus des
  flux non approuvés, arrêt/redémarrage et restauration d'un état de
  fixture sans secret. Noter SHA, date et observateur. Ne pas déclarer
  ACCEPTED sur l'unique base du rendu.

Une fois le pilote installé et validé par l'opérateur, accès privé :
```bash
kubectl -n openhands port-forward --address 127.0.0.1 svc/openhands 8000:8000
```
Interface : `http://127.0.0.1:8000`. Aucun tunnel partagé.

## Extension Workstation et recette

1. Compose possède le nœud Talos VM, son réseau, la configuration Helm et
   le catalogue source H17 ; ansible-workstation possède Ubuntu/libvirt,
   le budget CPU/RAM/disque et l'isolation hôte (W16). Conserver le taint
   test du nœud existant et ne pas réutiliser le laboratoire H04.
2. Tester un Agent Server/runner éphémère CPU distant, filtré, sans
   HOME/Job, socket Docker hôte, GPU direct, sudo, secrets permanents ou
   droit GitHub d'écriture. La fédération avec **un seul** Automation
   Server natif reste à prouver ; pas de second scheduler sur Workstation.
   Si fédération non démontrée, rester en pilote local isolé, sans writer.
3. Vérifier IOMMU et exclusivité GPU, passthrough VM, extensions/pilotes
   Talos et device plugin. Épingler une configuration testée et vérifier
   allocation, mémoire, inference locale via LiteLLM, arrêt/réveil et
   rollback du service Ollama hôte. Aucun transfert GPU à chaud implicite.
   Si Workstation éteinte, attendre, sans repli cloud.
4. Recette sur fixtures : refus d'accès réseau/secret/matériel, crash,
   tâches idempotentes, restauration, isolation inter-runs, parité PT-01,
   gate au SHA exact, 13 scénarios SF-05, vérificateur indépendant et
   publication PR Draft séparée. Le seul scheduler natif organise les
   tâches ; le worker ne publie pas directement.
5. H17 : déclarer le service privé et planifié dans le catalogue
   Compose, H05 : ne publier que les observations autorisées et
   horodatées, sinon inconnu. Aucune URL privée côté public.
6. Big bang autorisé : sauvegarder état et preuves, arrêter les 8 jobs
   historiques et tous les écrivains Devbox, puis seulement activer
   le writer de la factory. Rollback : désactiver la factory avant de
   restaurer l'ancien chemin. Pas de fusion automatique.

La matrice de recette et les preuves restent dans les roadmaps propriétaires.
Fabro reste challenger de recherche, pas une seconde factory active.
