# Conception — Réconcilier l'architecture et la santé des services

## Contexte et décision

Décision propriétaire du 19/12/2026 : pfSense est définitivement retiré, la Freebox est le routeur principal, Keycloak reste l'IdP commun et Cloudflare Access le contrôle en bordure. Aucun service retiré n'est réactivé.

### (a) Compose — retrait de pfSense

- Mécanisme existant réutilisé : le label `albandrieu.com/operational-state: retired` du `catalog-info.yaml` (comme pfSense HAProxy, HAProxy Exporter, netbootxyz, open-speed-test, openarchiver). Les générateurs le projettent en `disabled` et les consommateurs (Gatus, AutoKuma) excluent toute entité non `active`. Les entités restent pour l'historique.
- Une App TrueNAS ne peut porter qu'un seul état déclaré (`plan-app-lifecycle-order.py` échoue en mélange) : pfSense Exporter, service de l'App Prometheus, sort donc de `apps/prometheus/compose.yml` (définition conservée dans Git) et perd son icône.
- La surveillance de pfSense Unbound (`tcp://172.17.0.1:53`) est retirée : cette adresse est désormais le relais DNS du R7000.
- Relations actives retirées : Alloy `dependsOn` pfSense (journaux), CrowdSec `providesApi` pfSense (bouncer). L'ingress public passe déjà par Cloudflare Tunnel puis Traefik ; aucune entité active n'est exposée par pfSense.
- Freebox : `active`, routeur principal ; profil BIA repris de pfSense puis revu le 20/12/2026 pour un routeur FAI grand public (MTPD PT4H, RTO PT1H, sans RPO, MBCO accès Internet et sortie du tunnel), `validated` par le propriétaire ; chaque valeur est justifiée dans `catalog/catalog-info.yaml`.
- R7000 : routeur LAN derrière la Freebox (DHCP, relais DNS vers Pi-hole puis la Freebox, passerelle 172.17.0.1), `active` avec `dependsOn` vers la Freebox sur décision propriétaire du 20/12/2026, qui lève la condition H18 pour ce seul lien ; le contrat d'inventaire physique reste négatif pour toute autre dépendance. BIA R7000 `provisional`.

### (b) FastAPI — raison des UNKNOWN

`/api/site/health/v2` ajoute un champ optionnel `reason` sur les seules entrées UNKNOWN, à valeurs fermées : `retired`, `planned`, `disabled`, `not_deployed`, `not_observed`, `stale_evidence`, `ambiguous`, `no_evidence`. L'état déclaré du catalogue (lifecycle) est prioritaire sur l'observation : une entité retirée/prévue/désactivée reçoit cette raison même si une observation existe. Une preuve de relais plus vieille que 900 s donne `stale_evidence`, pas `no_evidence`.

### (c) Site — présentation

Le Site affiche la raison, distingue DOWN (échec observé), UNKNOWN (pas de preuve exploitable) et STALE (preuve de relais périmée, affichée avec le dernier état connu et son âge, jamais comme ok). Les entités `retired`/`planned` sont masquées par défaut (filtre explicite pour les voir). Une synthèse compte les entrées par état.

### Causes mesurées

- Relais TrueNAS→Cloud limité aux créneaux `WAKE_HOURS` (budget FastAPI Cloud Hobby) : hors créneau, les preuves dépassent 900 s et sont jetées en UNKNOWN.
- 36 entités catalogue sans ligne board : UNKNOWN sans raison.

## Réception et retour arrière

Preuve au SHA exact pour chaque dépôt : tests de contrat Compose, tests API FastAPI, tests UI Site. Le retrait de pfSense Exporter ne prend effet qu'au prochain déploiement revu de l'App Prometheus ; retour arrière = revert Git puis redéploiement revu. Aucun reçu runtime n'est déduit d'une fusion : DEPLOYED/ACCEPTED restent NOT_RUN tant que non observés.
