# Tâches — Alertes d'intrusion homelab et workstation

## 1. Étude (hors ligne, sans activation)

- [ ] 1.1 Inventorier les sources des deux périmètres (table de `design.md`), y compris TrueNAS, Docker, Vaultwarden et Cloudflare Access : événements utiles, chemin, rétention, propriétaire.
- [ ] 1.2 Publier la matrice ATT&CK de couverture et classer les écarts par exposition et impact ; aucun nouvel outil sans écart démontré.
- [ ] 1.3 Comparer les options A, B et C de la synthèse sur 24 h et retenir la plus simple qui conserve les alertes résolues.
- [ ] 1.4 Comparer Wazuh et auditd + Loki pour la workstation : couverture, mémoire, exploitation.
- [ ] 1.5 Sentinel : le propriétaire vérifie avant janvier 2027 que la fin d'essai n'entraîne aucune facturation (seule décision restante ; les quatre autres ont un défaut appliqué dans `design.md`).

## 2. Contrat et corrections prioritaires (nabla-compose)

- [x] 2.1 [hors-ligne] Définir les libellés obligatoires (état, actif, règle, fiche) et un contrôle hors ligne sur toutes les règles de sécurité. **23/12, CODED/TESTED** : `scripts/security/check-intrusion-alert-labels.py` lit les règles Prometheus, Loki TrueNAS et Loki Kubara ; toute règle `scope: security` porte `intrusion_state` (TENTATIVE, INTRUSION_PROBABLE ou VISIBILITE_PERDUE, jamais INTRUSION_CONFIRMEE) et `asset`, plus l'annotation `runbook_url` si INTRUSION_PROBABLE (règle = `alertname`). Les 5 règles existantes (Suricata ×2, PAM workstation, Keycloak ×2) passent en `TENTATIVE`. Tests positifs et négatifs : `tests/test_intrusion_alert_labels.py`. Rechargement des rulers `NOT_RUN`.
- [x] 2.2 Corriger le message Alertmanager : transmettre gravité et actif, grouper par règle et actif, sans annotation libre. **23/12, CODED/TESTED** avec le binaire Alertmanager 0.35.0 et un faux Apprise : l'ancien corps `[firing] …` était relu comme du YAML et arrivait réduit à `["firing"]`. Déploiement et réception Slack `NOT_RUN`.
- [ ] 2.3 [hors-ligne] Retirer ou remplacer l'acquisition CrowdSec visant pfSense, en cohérence avec le retrait déjà décidé.
- [ ] 2.4 [hors-ligne] Écrire les règles Keycloak : succès après rafale d'échecs et actions d'administration ; tests positifs et négatifs.
- [ ] 2.5 Ajouter le signal de vie et son observateur hors TrueNAS.
- [ ] 2.6 [hors-ligne] Rédiger une fiche de réponse par alerte immédiate.
- [ ] 2.7 [hors-ligne] Écrire les règles sur les décisions CrowdSec et les événements Falco ; tests positifs et négatifs.

## 3. Workstation (ansible-workstation)

- [ ] 3.1 Prouver l'arrivée des événements auditd dans Loki, sinon proposer leur expédition.
- [ ] 3.2 Couvrir connexion inhabituelle, sudo, clé SSH, unité systemd, `ld.so.preload` et arrêt d'un capteur, avec exclusion des maintenances déclarées.
- [ ] 3.3 Activer l'agent Wazuh seulement si 1.4 le retient.

## 4. Briefing et Slack (nabla-openclaw)

- [ ] 4.1 Ouvrir le changement OpenSpec lié dans nabla-openclaw, propriétaire du briefing.
- [ ] 4.2 Ajouter la section sécurité sur 24 h, calculée par le collecteur et recopiée sans reformulation ; tests d'injection et de source muette.
- [ ] 4.3 Livrer la même synthèse sur Slack par Apprise, avec une déclaration dans `config/monitoring/notification-senders.yml`.

## 5. Réception (autorisation du propriétaire requise)

- [ ] 5.1 Observer 14 jours sans notification immédiate et mesurer faux positifs, mémoire et volume.
- [ ] 5.2 Exécuter les scénarios bénins autorisés sur le homelab et la workstation ; relever les heures d'arrivée sur Slack et Telegram.
- [ ] 5.3 Tester l'arrêt d'un capteur, l'échec d'un canal, l'indisponibilité de la chaîne et le retour arrière.

État runtime : `NOT_RUN`. Ne cocher qu'après la preuve propre à la tâche. Aucun changement de priorité ni activation implicite.
