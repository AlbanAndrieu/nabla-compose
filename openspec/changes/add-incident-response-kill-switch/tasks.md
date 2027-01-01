# Tâches — Réponse à compromission et kill switch

- [x] 1.1 [hors-ligne] Skill et runbook : quatre phases, limites IAM,
  conservation des preuves, exception d'isolement immédiat et reprise.
- [x] 1.2 [hors-ligne] Corriger journal, sélection des charges, reprise
  partielle filtrage host et script de snapshots ciblés ; vérifier les contrats sans appel réseau.
- [ ] 2.1 [OWNER] Recetter les révocations Keycloak/Entra/Access et les
  sessions applicatives avec une identité de test, jamais le compte secours.
- [ ] 2.2 [OWNER] Recetter snapshots ciblés VM/Docker/ZFS et restauration
  isolée ; capture de preuves privée, quotas et rétention.
- [ ] 2.3 [OWNER] Exercice de confinement dans une fenêtre dédiée :
  préflight SSH/console, deux YubiKeys, arrêt et reprise, erreurs
  intermédiaires, flux host et forward Docker/VM, reconnexion WAN négative.
- [ ] 2.4 [OWNER] Qualifier persistance après reboot, acteurs de
  redémarrage Doco-CD/cron, isolement workstation et Talos, puis revoir le
  déclencheur Home Assistant. Pas de bouton automatique avant réception.
