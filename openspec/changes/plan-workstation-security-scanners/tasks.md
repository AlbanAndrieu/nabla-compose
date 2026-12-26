# Tâches — Placement des scanners de sécurité

## 1. Étude et décision

- [x] 1.1 Comparer les 20 outils Clutch et les dépendances existantes, Amass/OASM distincts, Greenbone/PGDG et Wazuh. Voir [conception](design.md). Étude documentaire 26/12 ; aucune preuve live.
- [ ] 1.2 [OWNER] Arbitrer la proposition, la capacité workstation/TrueNAS, les plages autorisées et le maintien de la priorité H13/H10. Ne pas activer sans preuve ni décision.
- [ ] 1.3 Après 1.2, définir placement obligatoire, quota global pour tâches lourdes, PVC/cache et contrats d'état V2 ; valider statiquement et mesurer charge. Les gates CSI H01 déjà reçues ne sont pas rejouées.
- [ ] 1.4 Après 1.3, piloter la migration du calcul Amass sans modifier le schéma ni lancer un second producteur ; prouver reprise, TLS, réimport H13 et rollback.
- [ ] 1.5 Après 1.3, piloter Wapiti sur staging de test autorisé ; évaluer gain face à ZAP/Nuclei, coût, XML et réimport. Décision de maintien selon preuves, pas de nouveau cron permanent implicite.
- [ ] 1.6 Compléter l'étude HP-10 existante : Zeek offline et osquery/Wazuh, tests expurgés synthétiques, charge mesurée et lacune documentée. Recette réseau/guest et import restent exclusivement dans HP-10/HP-03/HP-06/HP-07 ; pas de doublon.
- [ ] 1.7 Après 1.2 et 1.3, tester dans une instance jetable le major PostgreSQL réel, pg-gvm, dépendances, pgTAP, migration gvmd et non-superuser runtime ; preuve de sauvegarde/restauration, refus d'accès autres DB et budget NAS. Choisir cluster partagé seulement si PASS ; sinon proposition instance isolée sur TrueNAS.
- [ ] 1.8 Après 1.7, préparer le pilote GVM K8s sur workstation (feeds, sockets locaux, Redis éphémère, TLS, egress, readiness, import natif) et recette ; activation manuelle après revue. Aucun scan connecté en CI.
- [ ] 1.9 Après H10 et 1.2, arbitrer le POC OASM selon contrat H13 1.4 : exécution VM isolée, aucun socket hôte, DB/S3/Redis compatibles, valeur marginale et budget. L'option reste différée si preuve absente.

Toutes les étapes non réalisées : NOT_RUN. Aucun item d'activation n'est routé vers une passe automatique. Les tâches existantes H13/H10/HP-10 et preuves historiques ne sont ni cochées ni dupliquées.
