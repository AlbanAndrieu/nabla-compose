# Conception — Fiabilité des observations et des alertes

## Contexte et décision

H05 qualité du relais partiellement reçue ; arrêt Langfuse/ClickHouse documenté, pression IO et réception des alertes restent à mesurer. H14 métriques par App et OTLP non reçus.

Préserver Gatus/Prometheus/Alloy/Grafana/Apprise existants ; FastAPI projette, aucune sonde Cloud→LAN. H05 préflight reste prioritaire.

### Entrées d'Alloy (23/12/2026)

Décision prise sans attendre le propriétaire, car elle réduit l'exposition et s'annule par une variable :

- **Interface d'Alloy** : seules les sondes et les métriques sont servies au LAN, par `observability-gateway`. Aucun usage de l'interface depuis le LAN n'est déclaré ; l'ouvrir ponctuellement par `docker exec` ou un tunnel SSH.
- **OTLP** : publié sur la boucle locale de TrueNAS. Aucun émetteur n'est déclaré dans nabla-compose, fastapi-sample, nabla-site-alban ou ansible-workstation. Un émetteur non déclaré perdrait ses envois : la recette 2.1 le cherche avant le redéploiement.
- **Écarté** : un filtrage par adresse source, qui n'identifie pas l'émetteur et dépend de la traduction d'adresses de Docker.
- **Reste au propriétaire** : un secret pour authentifier les envois vers Loki et Mimir. Ils restent falsifiables depuis le LAN, comme le syslog UDP 1514.

## Réception et retour arrière

Réutiliser les scripts, contrats et gates natifs. Preuve au SHA exact, UTC, environnement, périmètre et résultat attendu/réel. Les reçus privés restent privés ; un résultat absent, périmé ou non exécuté ne vaut pas PASS. Aucun apply, activation, changement de droits, rotation de secret, scan connecté ou dépense supplémentaire implicite. Toute action réelle suit le runbook revu, l'autorisation opérateur et le retour arrière. Ne pas clôturer sur le seul merge.
