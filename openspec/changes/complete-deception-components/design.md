# Conception — Composants et observabilité du Deception Lab

## Décision

Plan de contrôle de confiance sur TrueNAS : Gatus, Prometheus/Mimir, Grafana/Alloy, Apprise, Catalogue V2, FastAPI OWNER et éventuellement Wazuh existants. Sujet/instrumentation séparés sur workstation : INetSim, Suricata EVE, auditd et proxy local sans upstream. OpenCanary optionnel si besoin établi ; modèles et artefacts uniquement synthétiques. Pas de nouveau Redis, Langfuse ou SIEM permanent, ni connexion directe guest→SI.

## Contraintes

Réutiliser les composants et les contrats natifs ; aucune nouvelle instance permanente sans justification de capacité. Échantillons et marqueurs strictement synthétiques. Ne pas présumer qu'un code fusionné est déployé. Les actions connectées et les transitions nécessitent une autorisation opérateur distincte, un périmètre et un rollback approuvés. Pas d'accès guest au SI, aux clés ni au réseau de production.

## Réception et retour arrière

Preuve privée par contrôle : SHA/code et version installée, date UTC, environnement et provenance, résultat attendu/réel, refus négatifs et restauration. Référencer l'ID d'origine dans le reçu. En cas d'échec ou information manquante, rester NOT_RUN/BLOCKED ; ne pas réactiver automatiquement un service.
