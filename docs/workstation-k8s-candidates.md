# Évaluation — services non critiques sur le worker Talos de la workstation

Date : 22/12/2026. Demande du propriétaire : évaluer la migration de Plumber et de
Reactive Resume vers Kubernetes, sur le worker `taloswkws`, et proposer d'autres
services non critiques. **Évaluation seulement** : aucun manifeste, aucun
déploiement. Sources lues sur `origin/master`, sans `kubectl` ; l'état réel du
cluster est `NOT_RUN`.

## Point de départ

- **Plumber** : instance principale en App TrueNAS (`apps/plumber/compose.yml`, web
  `:31070`, API `:31071`). Elle n'a pas de données locales : elle s'appuie sur la
  PostgreSQL partagée en `verify-full` et sur Redis. Un chart Helm existe dans le
  sous-module `plumber-platform/charts/plumber`. La copie workstation
  `plumber-albandrieu` (`:3001`) n'écoute plus depuis au moins le 16/11. Sa ligne
  de lancement est commentée dans `docker-compose-albandrieu.yml` à cause d'un
  conflit de port avec AnythingLLM.
- **Reactive Resume** : instance principale en App TrueNAS du catalogue
  (`reactive-resume`, `reactive.albandrieu.com`), avec une PostgreSQL embarquée et
  des données en hostPath `/mnt/cpool/reactive`. La copie workstation
  `reactive-albandrieu` est **retirée** le 22/12 (décision du propriétaire).
- **Worker `taloswkws`** (`docs/runbooks/talos-workstation-worker-node.md`) :
  - VM libvirt de 8 Gio et 4 vCPU, `autostart`, sans taint ;
  - y tournent déjà Loki, Alloy et les workers OpenHands ;
  - stockage : NFS TrueNAS seulement, avec les classes `nabla-truenas-nfs`
    (Delete) et `nabla-truenas-nfs-retain` ;
  - exposition par NodePort `externalTrafficPolicy: Local`, sans Ingress.

## Bloquants (à lever avant toute migration)

1. **Exposition** : la VM est en macvtap sur `eno1`. Un NodePort porté par
   `taloswkws` s'est révélé injoignable depuis le LAN (Keycloak, 16/12, désormais
   épinglé sur `taloscp01`). Il faut d'abord le pont `br0` (ansible-workstation),
   prouvé par un service pilote.
2. **Disponibilité** : le worker suit la workstation. `autostart` couvre un
   reboot, pas une mise en veille. Ne convient qu'à des services dont
   l'indisponibilité est acceptée (BIA low, MTPD de plusieurs jours).
3. **Données** : toute donnée persistante passe par la classe NFS Retain. Pour
   Reactive Resume, migrer d'abord sa PostgreSQL embarquée vers la PostgreSQL
   partagée (TLS `verify-full`, CA monté).
4. **Secrets** : un ExternalSecret par service (chaîne ESO de H16, aujourd'hui deux
   consommateurs), à partir des items Vaultwarden existants.
5. **Catalogue et monitoring** : changer `runtime.provider` et les cibles
   Gatus/autokuma (aujourd'hui `172.17.0.24:*`), sinon les contrats de dérive
   lèvent des alertes.
6. **Capacité** : 8 Gio déjà partagés. Mesurer avant d'ajouter des services
   gourmands (docling 2 Go, languagetool 1,5 Go).

## Candidats

| Service                       | Données                               | Avis                                                     | Ordre |
| ----------------------------- | ------------------------------------- | -------------------------------------------------------- | ----- |
| hello-nginx                   | page statique                         | **Pilote** : valide `br0`, le NodePort et la cible Gatus | 1     |
| ittools, searxng              | aucune ou configuration               | Bons : sans état                                         | 2     |
| drawio, stirling (désactivés) | aucune                                | Bons, à réactiver directement sur K8s si utiles          | 2     |
| Plumber                       | aucune (PostgreSQL et Redis partagés) | Bon : chart existant, criticité medium mais peu utilisé  | 3     |
| docling                       | aucune                                | Bon s'il reste de la RAM ; décharge TrueNAS              | 3     |
| mcp-grafana, mcp-gatus        | aucune                                | Moyens : doivent joindre Grafana et Gatus sur TrueNAS    | 4     |
| languagetool, dsomm, cyberbro | ngrams, état ou journaux              | Moyens : montages NFS à prévoir                          | 4     |
| reactive-resume               | CV (PostgreSQL embarquée)             | Moyen : migrer la base d'abord, classe Retain            | 5     |

**Exclus** : services critiques (Vaultwarden, Keycloak déjà sur K8s, Pi-hole,
Traefik, Prometheus, Gatus, sauvegardes, Home Assistant, FastAPI Sample),
`apprise` (transport des alertes), services de données personnelles (paperless,
obsidian, karakeep, bichon), sécurité réseau (crowdsec, suricata, wazuh, ntopng)
et inventaires (netbox, defectdojo).

## Proposition

Lever le bloquant 1 avec `hello-nginx` en pilote, puis migrer les services sans
état (ordre 2 et 3, dont Plumber), et seulement ensuite ceux qui ont des données.
Chaque migration est une PR propre, avec manifestes kustomize, ExternalSecret,
NetworkPolicy, cible Gatus et retour arrière vers l'App TrueNAS. La décision
d'héberger une URL publique sur ce nœud reste au propriétaire : le runbook du
worker exclut aujourd'hui tout ingress public.
