# Tâches — Composants et observabilité du Deception Lab

## 1. Résidus à réceptionner

- [ ] 1.1 [HP-01] Revoir le threat model existant et l'allowlist de composants inertes ; écarter ArtexPot actif et tout hack-back du lot. Étude de licence/code ArtexPot suivie séparément si besoin.
- [ ] 1.2 [HP-03] Relier les canaris de FastAPI et les fixtures de la workstation à un récepteur synthétique local ; tester l'attribution et l'absence de signal sur témoin propre. OpenCanary seulement si lacune fonctionnelle.
- [ ] 1.3 [HP-06/HP-07] Définir contrat d'événements expurgés (run_id, entityRef, catalogRevision, SHA, timestamp, sensor, action, verdict) et importer par collecteur indépendant après arrêt/validation ; Gatus, métriques, Grafana/Alloy, Apprise et Catalogue V2 existants. Refuser données brutes/provenance manquante, limiter volume et tester déduplication.
- [ ] 1.4 [HP-10] Recevoir le rapport réseau et DLP indépendant issu de la workstation (aucun guest vers SI, aucun proxy production). Zeek/ntopng uniquement si preuve de lacune Suricata.
- [ ] 1.5 [HP-11] Recetter les signaux auditd/Suricata et tests agents synthétiques ; ModelScan/YARA uniquement pour artefacts autorisés dans environnement jetable, hors NAS de données. Réutiliser le SIEM de confiance pour agrégats.
- [ ] 1.6 [HP-11/AISEC] Confirmer capacité et disponibilité des dépendances LiteLLM, Langfuse/ClickHouse et GPU côté runner de confiance. Langfuse/ClickHouse documentés arrêtés dans H05 : état à vérifier, pas de réactivation implicite ; aucune copie de clé au guest.
- [ ] 1.7 [HP-04/05] Pour le pilote privé, confirmer indépendance des capteurs et état inchangé Traefik/CrowdSec publics ; simulation en lecture seule sans ban. Les recettes WAN H04 existantes restent dans le portefeuille et ne bloquent pas une simulation offline.
- [ ] 1.8 [HP-08/09/12] Consigner le report de CTI avancée/mesure passive 30 jours/CAPE-Pipelock-hôte dédié : options non nécessaires au runbook initial, à rouvrir uniquement sur décision et besoin mesuré. Aucun échantillon réel dans cette phase.

Les gates et reçus historiques restent dans la roadmap ; ne cocher qu'avec preuve au périmètre de la tâche. Aucune activation implicite.
