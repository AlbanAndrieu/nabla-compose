# Tâches — Alertes d'intrusion homelab et workstation

## 1. Étude (hors ligne, sans activation)

- [ ] 1.1 Inventorier les sources des deux périmètres (table de `design.md`), y compris TrueNAS, Docker, Vaultwarden et Cloudflare Access : événements utiles, chemin, rétention, propriétaire.
- [ ] 1.2 Publier la matrice ATT&CK de couverture et classer les écarts par exposition et impact ; aucun nouvel outil sans écart démontré.
- [ ] 1.3 Comparer les options A, B et C de la synthèse sur 24 h et retenir la plus simple qui conserve les alertes résolues.
- [ ] 1.4 Comparer Wazuh et auditd + Loki pour la workstation : couverture, mémoire, exploitation.
- [ ] 1.5 Sentinel : le propriétaire vérifie avant janvier 2027 que la fin d'essai n'entraîne aucune facturation (seule décision restante ; les quatre autres ont un défaut appliqué dans `design.md`).

## 2. Contrat et corrections prioritaires (nabla-compose)

- [x] 2.1 Définir les libellés obligatoires (état, actif, règle, fiche) et un contrôle hors ligne sur toutes les règles de sécurité. **23/12, CODED/TESTED** : [contrat](../../../docs/runbooks/intrusion-alerts.md) et `tests/test_security_alert_contract.py`, cas de refus compris. L'état et le lien vers la fiche sont dans le message.
- [x] 2.2 Corriger le message Alertmanager : transmettre gravité et actif, grouper par règle et actif, sans annotation libre. **23/12, CODED/TESTED** avec le binaire Alertmanager 0.35.0 et un faux Apprise : l'ancien corps `[firing] …` était relu comme du YAML et arrivait réduit à `["firing"]`. Déploiement et réception Slack `NOT_RUN`.
- [x] 2.3 Retirer ou remplacer l'acquisition CrowdSec visant pfSense, en cohérence avec le retrait déjà décidé. **23/12, CODED/TESTED** : flux Loki et collection pfSense retirés ; `deploy-crowdsec.sh` et son diagnostic exigeaient ce flux et échouaient donc depuis le retrait. Redéploiement `NOT_RUN`.
- [x] 2.4 Écrire les règles Keycloak : succès après rafale d'échecs et actions d'administration ; tests positifs et négatifs. **23/12, CODED/TESTED** avec Loki 3.7.11 : succès après rafale (adresse et compte) et actions d'administration. Keycloak n'écrivait pas ces événements (niveau `debug`) : `deployment.yaml` les passe à `info`. Déploiement `NOT_RUN`.
- [x] 2.5 Ajouter le signal de vie et son observateur hors TrueNAS. **23/12, CODED/TESTED** : `AlertChainHeartbeat` et `scripts/workstation/observe-alert-chain.py` sur la workstation, car le plan de contrôle Talos est une VM de TrueNAS. Installation et essai de panne `NOT_RUN` (5.3).
- [x] 2.6 Rédiger une fiche de réponse par alerte immédiate. **23/12** : une fiche par règle, y compris les pertes de visibilité ; relecture du propriétaire à faire.
- [x] 2.7 Écrire les règles sur les décisions CrowdSec et les événements Falco ; tests positifs et négatifs. **23/12, CODED/TESTED** avec Prometheus 3.17.0 et Loki 3.7.11 ; Falco passe en JSON avec un relevé toutes les 15 min comme signe de vie. Déploiement `NOT_RUN`.

## 3. Workstation (ansible-workstation)

- [ ] 3.1 Prouver l'arrivée des événements auditd dans Loki, sinon proposer leur expédition.
- [ ] 3.2 Couvrir connexion inhabituelle, sudo, clé SSH, unité systemd, `ld.so.preload` et arrêt d'un capteur, avec exclusion des maintenances déclarées.
- [ ] 3.3 Activer l'agent Wazuh seulement si 1.4 le retient.

## 4. Briefing et Slack (nabla-openclaw)

- [ ] 4.1 Ouvrir le changement OpenSpec lié dans nabla-openclaw, propriétaire du briefing.
- [ ] 4.2 Ajouter la section sécurité sur 24 h, calculée par le collecteur et recopiée sans reformulation ; tests d'injection et de source muette.
- [ ] 4.3 Livrer la même synthèse sur Slack par Apprise, avec une déclaration dans `config/monitoring/notification-senders.yml`.

## 5. Réception (autorisation du propriétaire requise)

- [ ] 5.1 Observer 14 jours sans notification immédiate et mesurer faux positifs, mémoire et volume. Les règles nouvelles portent `notify: observation` (muettes sur Slack) ; retirer ce libellé règle par règle après la mesure.
- [ ] 5.2 Exécuter les scénarios bénins autorisés sur le homelab et la workstation ; relever les heures d'arrivée sur Slack et Telegram.
- [ ] 5.3 Tester l'arrêt d'un capteur, l'échec d'un canal, l'indisponibilité de la chaîne et le retour arrière.

État runtime : `NOT_RUN`. Ne cocher qu'après la preuve propre à la tâche. Aucun changement de priorité ni activation implicite.
