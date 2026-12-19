# Conception — Fiabilité des observations et des alertes

## Contexte et décision

H05 qualité du relais partiellement reçue ; arrêt Langfuse/ClickHouse documenté, pression IO et réception des alertes restent à mesurer. H14 métriques par App et OTLP non reçus.

Préserver Gatus/Prometheus/Alloy/Grafana/Apprise existants ; FastAPI projette, aucune sonde Cloud→LAN. H05 préflight reste prioritaire.

## Réception et retour arrière

Réutiliser les scripts, contrats et gates natifs. Preuve au SHA exact, UTC, environnement, périmètre et résultat attendu/réel. Les reçus privés restent privés ; un résultat absent, périmé ou non exécuté ne vaut pas PASS. Aucun apply, activation, changement de droits, rotation de secret, scan connecté ou dépense supplémentaire implicite. Toute action réelle suit le runbook revu, l'autorisation opérateur et le retour arrière. Ne pas clôturer sur le seul merge.
