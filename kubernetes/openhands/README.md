# OpenHands Community — pilote Talos privé (H11 / SF-05)

Décision du 05/12/2026 : une seule personne, une instance communautaire,
pas d'exposition publique ou de licence Enterprise. Voir [H11](../../docs/roadmap-portfolio.md)
et [SF-04/SF-05](https://github.com/AlbanAndrieu/nabla-openclaw/pull/58).
Ce dossier n'est raccordé à aucun flux de déploiement. **Activation NOT_RUN.**

## Sources et frontière de sécurité

Chart [Agent Canvas amont](https://github.com/OpenHands/OpenHands/tree/4788dd6fe6d58d6964a4f1c065f65113ef96f59b/helm/agent-canvas)
0.1.0, app 1.49.0, révision exacte dans `source-lock.json`. Le chart est
expérimental : UI, Agent Server et Automation Server dans un StatefulSet,
sans isolation par exécution. Le PVC conserve état SQLite, clés générées
et espace de travail. Aucun secret réel, dépôt de production ni exécution
autonome sur cette instance tant que la séparation des runners n'est pas
prouvée. Le tag n'est pas un digest ; l'empreinte doit être vérifiée et
enregistrée avant tout déploiement.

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

À exécuter sur un clone amont revu et épinglé, sans accès cluster.
```bash
git -C /chemin/OpenHands rev-parse HEAD
helm lint /chemin/OpenHands/helm/agent-canvas -f kubernetes/openhands/values.yaml
helm template openhands /chemin/OpenHands/helm/agent-canvas \
  --namespace openhands -f kubernetes/openhands/values.yaml > /tmp/openhands-rendered.yaml
```
Contrôler la révision, le StatefulSet mono-réplique, l'absence de RBAC,
de volumes hôte, de privilèges et d'exposition publique dans **le rendu**.
Vérifier la provenance du conteneur et épingler `image.tag` au format
`1.49.0@sha256:...` (et le digest dans le lock) avant installation.
Le rendu, le digest, l'admission PSA, la persistance et la recette réseau
sont des gates distinctes **NOT_RUN**. Un candidat statiquement valide
ne prouve pas le démarrage.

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
