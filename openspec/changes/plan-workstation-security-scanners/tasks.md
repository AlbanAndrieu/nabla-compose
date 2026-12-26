# Tâches — Placement des scanners de sécurité

## 1. Étude et décision

- [x] 1.1 Comparer les 20 outils Clutch et les dépendances existantes, Amass/OASM distincts, Greenbone/PGDG et Wazuh. Voir [conception](design.md). Étude documentaire 26/12 ; aucune preuve live.
- [x] 1.2 Accord opérateur sur la proposition et le maintien des priorités H13/H10 (26/12). Autorisation de préparer le code hors ligne, pas d'activation ; capacité et plages réelles restent en 2.1.
- [ ] 1.3 Après 1.2, définir placement obligatoire, quota global pour tâches lourdes, PVC/cache et contrats d'état V2 ; valider statiquement et mesurer charge. Les gates CSI H01 déjà reçues ne sont pas rejouées. **CODED/TESTED :** [socle](../../../kubernetes/ctem-scanners/base.json) (namespace Restricted, quota un Job/pod, zéro GPU, deny-all) et sélecteur workstation dans le générateur. Quota local au namespace seulement ; réservation globale, PVC Retain, mesure live et publication V2 restent NOT_RUN.
- [ ] 1.4 Après 1.3, piloter la migration du calcul Amass sans modifier le schéma ni lancer un second producteur ; prouver reprise, TLS, réimport H13 et rollback.
- [ ] 1.5 Après 1.3, piloter Wapiti sur staging de test autorisé ; évaluer gain face à ZAP/Nuclei, coût, XML et réimport. Décision de maintien selon preuves, pas de nouveau cron permanent implicite. **CODED/TESTED :** [candidat Wapiti suspendu](../../../scripts/security/render-ctem-wapiti-job.py), une URL HTTPS privée, egress /32, deux modules légers, XML privé ; image réelle, réception réseau/TLS/stockage/import restent NOT_RUN.
- [ ] 1.6 Compléter l'étude HP-10 existante : Zeek offline et osquery/Wazuh, tests expurgés synthétiques, charge mesurée et lacune documentée. Recette réseau/guest et import restent exclusivement dans HP-10/HP-03/HP-06/HP-07 ; pas de doublon. **CODED/TESTED :** [projection Zeek](../../../scripts/security/summarize-zeek-lab.py) UNQUALIFIED sans données brutes et [pack osquery Ubuntu](../../../config/security/ctem/osquery-ubuntu-counts.pack.json) de comptages ; comparaison Suricata, Wazuh et preuve HP-10 NOT_RUN.
- [ ] 1.7 Après 1.2 et 1.3, tester dans une instance jetable le major PostgreSQL réel, pg-gvm, dépendances, pgTAP, migration gvmd et non-superuser runtime ; preuve de sauvegarde/restauration, refus d'accès autres DB et budget NAS. Choisir cluster partagé seulement si PASS ; sinon proposition instance isolée sur TrueNAS. **CODED :** [préflight SQL en lecture seule](../../../config/security/ctem/pg-gvm-preflight.sql) vérifie extension/major et rôles privilégiés accessibles via SET ROLE ; testé structurellement uniquement, jamais exécuté sur PostgreSQL. Recette réelle inchangée NOT_RUN.
- [ ] 1.8 Après 1.7, préparer le pilote GVM K8s sur workstation (feeds, sockets locaux, Redis éphémère, TLS, egress, readiness, import natif) et recette ; activation manuelle après revue. Aucun scan connecté en CI.
- [ ] 1.9 Après H10 et 1.2, arbitrer le POC OASM selon contrat H13 1.4 : exécution VM isolée, aucun socket hôte, DB/S3/Redis compatibles, valeur marginale et budget. L'option reste différée si preuve absente.

Toutes les étapes non réalisées : NOT_RUN. Aucun item d'activation n'est routé vers une passe automatique. Les tâches existantes H13/H10/HP-10 et preuves historiques ne sont ni cochées ni dupliquées.

## 2. Gates de réception connectées

- [ ] 2.1 [OWNER] Mesurer réserves workstation/TrueNAS, capacité ZFS/CSI Retain, périmètres et cibles autorisées, approbation par canari ; aucune activation tant que ces preuves et la réservation globale de scan ne sont pas reçues.

Voir [recette hors ligne et retour arrière](../../../kubernetes/ctem-scanners/README.md). Tests statiques câblés dans le workflow CTEM existant, aucun scan lancé en CI.
