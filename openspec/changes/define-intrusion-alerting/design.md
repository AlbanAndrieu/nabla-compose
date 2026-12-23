# Conception — Alertes d'intrusion homelab et workstation

## Context

État lu dans les sources le 23/12/2026. « Codé » ne signifie pas déployé ; tout le runtime est `NOT_RUN`.

| Source | Ce qui est codé | Écart |
| --- | --- | --- |
| Suricata | Gravité 1 partout, gravité 2 pour la workstation, absence d'événements | Trafic chiffré opaque ; pas de corrélation avec l'hôte |
| Journal workstation → Loki | Rafale d'`authentication failure`, absence du journal | Pas de règle sur une connexion réussie inhabituelle, sudo ou un nouveau service |
| auditd, AIDE, rkhunter (workstation) | Règles et rapports locaux | Arrivée des événements auditd dans Loki à prouver ; aucune règle d'alerte |
| Keycloak | Rafales `LOGIN_ERROR` par IP et par compte, absence de logs | Pas de règle sur un succès après rafale ni sur les actions d'administration |
| CrowdSec | Acquisition Suricata, Traefik et AppSec ; perte de télémétrie | Décisions non notifiées ; une acquisition vise encore pfSense, retiré |
| Wazuh | Manager, indexeur, tableau de bord ; rôle Ansible de l'agent | Agent désactivé par défaut ; alertes non reliées à Alertmanager |
| Falco (Talos) | DaemonSet eBPF | `falcosidekick` désactivé ; aucune règle d'alerte trouvée |
| ntopng | Alertes syslog → Loki → Alertmanager | Parité suivie en H05/H14, tâche 1.3 |
| Microsoft Sentinel | Pilote OpenTofu, règles `kc01` à `kc06` sur Entra ID | Ne voit ni le LAN, ni la workstation, ni Keycloak ; pilote lié à un crédit d'essai |
| TrueNAS, Docker, Vaultwarden, Cloudflare Access | Journaux locaux, non centralisés | Inventoriés et classés dans l'[étude](../../../docs/security/intrusion-coverage.md) |

## Goals / Non-Goals

**Objectifs.** Répondre chaque matin à « y a-t-il eu une tentative ou une intrusion ? », avec la preuve que les capteurs fonctionnaient. Être prévenu sans attendre le matin quand c'est grave. Réutiliser l'existant.

**Hors périmètre.** Réponse automatique, nouveau SIEM, nouvelle exposition WAN, activation de DECEPTION, collecte du contenu des échanges, envoi de journaux personnels vers un tenant professionnel.

## Decisions

### 1. Quatre états, jamais mélangés

| État | Critère | Notification |
| --- | --- | --- |
| `TENTATIVE` | Action hostile sans effet observé | Synthèse ; immédiate seulement au-delà d'un seuil |
| `INTRUSION_PROBABLE` | Un effet ou deux sources indépendantes concordantes | Slack immédiat et synthèse |
| `INTRUSION_CONFIRMEE` | Qualification humaine | Slack immédiat et synthèse |
| `VISIBILITE_PERDUE` | Capteur muet, périmé ou refusé | Slack au-delà du délai et synthèse |

Une règle automatique ne produit jamais `INTRUSION_CONFIRMEE`. Exemples d'effets : connexion réussie après une rafale d'échecs, nouvelle clé SSH ou unité systemd hors maintenance, shell inattendu dans un conteneur, usage d'un jeton leurre.

### 2. Un seul chemin d'alerte

Toutes les sources rejoignent Alertmanager, qui déduplique, puis Apprise, seul transport (contrat `config/monitoring/notification-senders.yml`). Pas de webhook Slack ou Telegram par outil. Slack reçoit l'immédiat ; un envoi immédiat sur Telegram reste une option du propriétaire.

### 3. Une synthèse sur 24 heures, deux destinations

La synthèse est calculée une fois par un collecteur déterministe, puis livrée dans le briefing Telegram et sur Slack. Elle porte sur une fenêtre de 24 h, pas sur l'état à 8 h. Option A retenue le 23/12 après [essai](../../../docs/security/intrusion-coverage.md#3-synthèse-sur-24-h--option-a-retenue) ; options comparées :

- **A, à étudier en premier** : historiser l'état des alertes de Loki dans Prometheus/Mimir par `remote_write` du ruler, puis une seule requête ; faisabilité à vérifier sur la version déployée ;
- **B** : rejouer sur 24 h les requêtes LogQL des règles ; plus coûteux, risque de divergence ;
- **C** : lire l'API d'Alertmanager ; simple, mais limitée aux alertes encore connues.

### 4. Texte hostile

Signatures, noms de compte, agents HTTP et noms de domaine peuvent être écrits par l'attaquant, et le briefing est rédigé par un modèle. Le collecteur n'émet donc que des champs fermés (état, règle, hôte du catalogue, nombre, première et dernière heure, lien interne). Le modèle recopie ces lignes sans les reformuler. Aucun journal brut, compte, secret ou contenu de requête ne part sur Slack ou Telegram.

### 5. Rôle des outils

| Outil | Rôle proposé |
| --- | --- |
| Loki | Règles sur journaux, par défaut |
| Prometheus | Santé des capteurs, compteurs CrowdSec et Falco |
| Suricata | Signal réseau, corroborant plutôt que probant |
| Wazuh | Non retenu pour la workstation le 23/12 : auditd + Loki suffit aux besoins de 3.2 |
| Falco | Comportement des conteneurs Talos |
| Sentinel | Identité Entra seulement ; pas d'export des journaux du homelab par défaut |

Sentinel appelle une décision datée : selon son [README](../../../terraform/sentinel/README.md), le pilote dépend d'un crédit Azure et d'un essai Entra ID P2 ouverts les 5 et 6/12/2026, le crédit expirant 30 jours après l'inscription, donc vers début janvier 2027. La date exacte est à lire dans le portail. Sans décision, une perte de ces règles doit apparaître comme `VISIBILITE_PERDUE`.

### 6. La chaîne prouve qu'elle vit

Une alerte de test permanente traverse la chaîne. Son absence est constatée par un observateur hors TrueNAS, car Loki, Alertmanager, Apprise et OpenClaw y résident. L'observateur ne reçoit qu'un battement, sans donnée d'alerte.

## Risks / Trade-offs

- **Fatigue d'alerte** : observation silencieuse avant notification, budget de faux positifs, exceptions datées et motivées.
- **Mémoire de TrueNAS** : déjà sous tension ; mesurer avant d'activer un capteur.
- **Journaux falsifiables** : la réception Loki/OTLP non authentifiée est un risque déjà ouvert dans la roadmap ; tant qu'il l'est, une source seule ne suffit pas à conclure. Le 23/12, les routes d'arrêt et de suppression de Loki et Mimir sont fermées au LAN (`observability-gateway`, `CODED/TESTED`, déploiement `NOT_RUN`) ; l'envoi de faux journaux reste possible.
- **Capteur effacé par l'intrus** : une interruption de journal est un signal, pas un simple incident technique.
- **Vie privée** : rétention Loki de 30 jours ; minimiser les champs et ne pas étendre la durée sans décision.

## Réception et retour arrière

Chaque alerte est reçue par un scénario bénin autorisé et daté, avec l'heure d'arrivée sur les deux canaux. Retour arrière : revert Git puis redéploiement revu de l'App concernée ; conserver l'ancien chemin jusqu'à preuve de parité.

## Open Questions

Une seule question attend le propriétaire. Les quatre autres sont réversibles et gratuites : un défaut s'applique jusqu'à avis contraire (23/12).

1. **Sentinel, propriétaire requis** : selon le type d'abonnement Azure, la fin de l'essai arrête le service ou commence à facturer. Seul le portail le dit. Défaut recommandé : aucune dépense, donc arrêt avant l'échéance.
2. Alerte immédiate : Slack seul. Telegram reste dans la synthèse.
3. Heures calmes : Slack sans réveil, puis réévaluation après les 14 jours d'observation.
4. Observateur hors TrueNAS : la workstation, sans service externe. Talos est écarté (2.5) : `taloscp01` est une VM de TrueNAS. Contrepartie : rien n'observe quand la workstation est éteinte.
5. Seuils de la spec retenus au départ : 5 minutes, 30 minutes et 2 fausses alertes par semaine, à ajuster sur mesure.
