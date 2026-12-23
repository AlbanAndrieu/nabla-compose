# Proposition — Alertes d'intrusion homelab et workstation

## Why

Demande du propriétaire du 23/12/2026 : savoir si une intrusion, ou une tentative, a lieu sur le homelab ou la workstation, dans le briefing quotidien d'OpenClaw sur Telegram et aussi sur Slack.

Les briques existent, mais la lecture du code (aucune mesure runtime) montre que la chaîne ne répond pas à cette question :

1. **Le briefing ne voit pas les alertes d'intrusion.** Le collecteur OpenClaw (`scripts/heartbeat/homelab-health.mjs`, contrôle `alerts`) lit `/api/v1/alerts` de Prometheus. Les règles Suricata, workstation, Keycloak et ntopng sont évaluées par Loki, qui les envoie directement à Alertmanager : elles n'apparaissent pas dans cette API.
2. **Le briefing est un instantané.** Il liste les alertes actives à 8 h ; une attaque terminée à 3 h n'y figure pas.
3. **Le message immédiat est peu exploitable.** `alertmanager.yml` n'envoie que `alertname`, le nombre et `instance`. Les règles Loki de sécurité ne portent pas `instance` : ni l'hôte, ni la gravité ne sont transmis, et tout est regroupé par nom d'alerte.
4. **CrowdSec, Wazuh et Falco n'alertent pas.** Les règles CrowdSec ne couvrent que la perte de sa télémétrie ; l'agent Wazuh de la workstation est désactivé par défaut ; `falcosidekick` est désactivé.
5. **Un silence n'est pas une preuve.** Aucun signal périodique ne vérifie la chaîne de bout en bout, qui dépend presque entièrement de TrueNAS.

## What Changes

Étudier d'abord, puis ne définir que les alertes qui comblent un écart prouvé :

- inventaire daté des sources et matrice de couverture ATT&CK, pour le homelab et la workstation ;
- contrat d'alerte commun : tentative, intrusion probable, intrusion confirmée, perte de visibilité ;
- alerte immédiate sur Slack, synthèse des dernières 24 h dans le briefing Telegram **et** sur Slack ;
- signal de vie de la chaîne et repli hors TrueNAS ;
- tests bénins, budget de faux positifs et fiche de réponse par alerte ;
- arbitrage documenté du rôle de Loki, Prometheus, Suricata, CrowdSec, Wazuh, Falco et Microsoft Sentinel.

Ce changement est une étude et un contrat. Il n'active, ne déploie et n'installe rien, et ne prévoit aucune réponse automatique (blocage, isolement, révocation).

## Capabilities

### New Capabilities

- `intrusion-alerting` : détecter, qualifier et notifier une tentative ou une intrusion, sans confondre silence et absence d'incident.

### Modified Capabilities

Aucune spec acceptée modifiée.

## Impact

Rattachement : H13 (détection) et H05/H14 (transport et fraîcheur). Ordre global inchangé : H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18. L'étude hors ligne peut avancer ; toute activation attend la gate concernée.

| Dépôt | Responsabilité |
| --- | --- |
| nabla-compose | Règles Loki/Prometheus, Alertmanager, Apprise, Wazuh, CrowdSec, Suricata, Falco, Sentinel |
| ansible-workstation | auditd, agent Wazuh, expédition du journal |
| nabla-openclaw | Collecte et rendu de la section sécurité du briefing |
| fastapi-sample | Aucun travail prévu ; projection OWNER seulement si l'étude la justifie |

Déjà suivi ailleurs, à ne pas dupliquer : convergence Alertmanager → Apprise et ntopng ([H05/H14, tâche 1.3](../receive-observability-h05-h14/tasks.md)), Wazuh et son forwarding ([H13, tâche 1.4](../receive-ctem-crypto-h13/tasks.md)), leurres et DECEPTION ([H04](../complete-deception-components/tasks.md)).
