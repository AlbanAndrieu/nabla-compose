# Proposition — Infrastructure CyberBench et sources SOC (CB-02/06/09)

## Why

Évaluer les modèles spécialisés sur les briques existantes du homelab, sans nouveau SIEM, second indexer ou cluster IA sur TrueNAS. La roadmap CyberBench est approuvée ; elle ne vaut pas autorisation de déploiement.

## What Changes

- P0 : profils LiteLLM de test locaux, identité et ressources bornées, modèles 8B prioritaires ; intégrer les reçus de capacité Workstation et les métriques Langfuse expurgées.
- P1/P2 : fournir à FastAPI des événements et métadonnées en lecture seule, sans doubler la collecte CTEM et le contrat d'alertes H13/H05.
- P3 : étudier une couverture XDR (identité/réseau/endpoint) et Deception à partir d'écarts prouvés.

## Capabilities

### New Capabilities

- `cyberbench-infrastructure` : routage de test et sources de sécurité traçables pour CyberBench.

### Modified Capabilities

Aucune. `add-ai-security-lab`, `define-intrusion-alerting`, `receive-ctem-crypto-h13`, `plan-workstation-security-scanners` restent propriétaires de leurs contrats.

## Impact

Compose possède profil/clé LiteLLM, Alloy/Loki/Mimir/Alertmanager/Apprise, flux Wazuh/Suricata et catalogue ; Workstation possède moteur GPU ; FastAPI possède `cyberbench/v1`. Priorités transverses inchangées. Aucun Docker/Helm apply, création de clé, notification, appel cloud ou scanner déclenché.
