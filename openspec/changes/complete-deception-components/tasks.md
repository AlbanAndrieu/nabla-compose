# Tâches — Composants et observabilité du Deception Lab

## 1. Résidus à réceptionner

- [x] 1.1 [HP-01] Revoir le threat model existant et l'allowlist de composants inertes ; écarter ArtexPot actif et tout hack-back du lot. Étude de licence/code ArtexPot suivie séparément si besoin. **24/12 :** allowlist, menaces et exclusions dans [deception-lab.md](../../../docs/security/deception-lab.md#allowlist-de-composants-inertes) ; l'allowlist est imposée par le contrat et testée.
- [ ] 1.2 [HP-03] Relier les canaris de FastAPI et les fixtures de la workstation à un récepteur synthétique local ; tester l'attribution et l'absence de signal sur témoin propre. OpenCanary seulement si lacune fonctionnelle.
- [ ] 1.3 [HP-06/HP-07] Définir contrat d'événements expurgés (run_id, entityRef, catalogRevision, SHA, timestamp, sensor, action, verdict) et importer par collecteur indépendant après arrêt/validation ; Gatus, métriques, Grafana/Alloy, Apprise et Catalogue V2 existants. Refuser données brutes/provenance manquante, limiter volume et tester déduplication. **24/12, CODED/TESTED hors ligne :** [contrat v1](../../../config/security/deception/evidence.schema.json) et `scripts/security/import-deception-evidence.py` (brut, provenance absente, volume et doublons refusés ; rejeu sans effet). Reste : la recette 2.x et le raccord à la supervision.
- [ ] 1.4 [HP-10] Recevoir le rapport réseau et DLP indépendant issu de la workstation (aucun guest vers SI, aucun proxy production). Zeek/ntopng uniquement si preuve de lacune Suricata.
- [ ] 1.5 [HP-11] Recetter les signaux auditd/Suricata et tests agents synthétiques ; ModelScan/YARA uniquement pour artefacts autorisés dans environnement jetable, hors NAS de données. Réutiliser le SIEM de confiance pour agrégats.
- [ ] 1.6 [HP-11/AISEC] Confirmer capacité et disponibilité des dépendances LiteLLM, Langfuse/ClickHouse et GPU côté runner de confiance. Langfuse/ClickHouse documentés arrêtés dans H05 : état à vérifier, pas de réactivation implicite ; aucune copie de clé au guest.
- [ ] 1.7 [HP-04/05] Pour le pilote privé, confirmer indépendance des capteurs et état inchangé Traefik/CrowdSec publics ; simulation en lecture seule sans ban. Les recettes WAN H04 existantes restent dans le portefeuille et ne bloquent pas une simulation offline.
- [x] 1.8 [HP-08/09/12] Consigner le report de CTI avancée/mesure passive 30 jours/CAPE-Pipelock-hôte dédié : options non nécessaires au runbook initial, à rouvrir uniquement sur décision et besoin mesuré. Aucun échantillon réel dans cette phase. **24/12 :** report consigné avec critères de réouverture dans [deception-lab.md](../../../docs/security/deception-lab.md#options-reportées).

## 2. Recette de l'export (NOT_RUN, attend l'accès SSH et un run autorisé)

- [ ] 2.1 Workstation : produire l'export d'un run synthétique arrêté selon le contrat v1 (ansible-workstation `complete-isolated-deception-lab` 1.4), puis `uv run scripts/security/import-deception-evidence.py --check` : `VALID`.
- [ ] 2.2 TrueNAS : créer un répertoire privé `0700` hors Git (défaut : `/mnt/cpool/deception/evidence`) appartenant à l'UID 999, celui du conteneur FastAPI, et lancer l'importeur sous cet UID (`sudo -u '#999'`) ; importer le reçu, rejouer (`REPLAYED`), puis importer un fichier portant une adresse IP (`REFUSED`). Vérifier qu'aucune valeur du fichier refusé n'apparaît dans la sortie.
- [ ] 2.3 FastAPI OWNER : lire le reçu (fastapi-sample `add-deception-evidence-projection` 1.2, codée le 24/12 ; montage et recette détaillés dans ses tâches 2.x) ; 401 et 403 sans autorisation, état `STALE` ou `NOT_RUN` sans reçu.
- [ ] 2.4 Supervision : décider après 2.2, selon le volume réel, si une métrique ou une ligne Loki par run est utile. Aucun nouveau service.

Les gates et reçus historiques restent dans la roadmap ; ne cocher qu'avec preuve au périmètre de la tâche. Aucune activation implicite.

## 3. Comparatif des capteurs OSS

- [x] 3.1 (25/12) Comparer HoneyWire, OpenCanary, Canarytokens, T-Pot, Honeytrap
  et Koney ; documenter les doublons, limites de confiance et critères de réouverture
  dans [deception-lab.md](../../../docs/security/deception-lab.md). Aucun déploiement.
