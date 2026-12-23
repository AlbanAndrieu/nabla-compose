# Tâches — Alertes d'intrusion homelab et workstation

## 1. Étude (hors ligne, sans activation)

- [ ] 1.1 Inventorier les sources des deux périmètres (table de `design.md`), y compris TrueNAS, Docker, Vaultwarden et Cloudflare Access : événements utiles, chemin, rétention, propriétaire.
- [ ] 1.2 Publier la matrice ATT&CK de couverture et classer les écarts par exposition et impact ; aucun nouvel outil sans écart démontré.
- [ ] 1.3 Comparer les options A, B et C de la synthèse sur 24 h et retenir la plus simple qui conserve les alertes résolues.
- [ ] 1.4 Comparer Wazuh et auditd + Loki pour la workstation : couverture, mémoire, exploitation.
- [ ] 1.5 Obtenir les cinq décisions du propriétaire listées dans `design.md`, Sentinel en premier (échéance d'essai vers début janvier 2027, date à vérifier).

## 2. Contrat et corrections prioritaires (nabla-compose)

- [ ] 2.1 Définir les libellés obligatoires (état, actif, règle, fiche) et un contrôle hors ligne sur toutes les règles de sécurité.
- [ ] 2.2 Corriger le message Alertmanager : transmettre gravité et actif, grouper par règle et actif, sans annotation libre.
- [ ] 2.3 Retirer ou remplacer l'acquisition CrowdSec visant pfSense, en cohérence avec le retrait déjà décidé.
- [ ] 2.4 Écrire les règles retenues, en commençant par le succès après rafale et les actions d'administration Keycloak, puis les décisions CrowdSec et Falco ; tests positifs et négatifs.
- [ ] 2.5 Ajouter le signal de vie et son observateur hors TrueNAS.
- [ ] 2.6 Rédiger une fiche de réponse par alerte immédiate.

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
