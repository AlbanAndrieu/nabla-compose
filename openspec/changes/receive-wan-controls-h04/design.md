# Conception — Réception WAN et capteurs publics existants

## Contexte et décision

Honeypot login via Traefik avec 429 observés ; certains contrôles WAN/Cloudflare et preuves indépendantes restant non reçus. Le lab privé est suivi séparément.

Maintenir refus POST, segmentation, règles et capteurs existants. Toute recette WAN nécessite autorisation et fenêtre, aucune exposition ni baisse de contrôle.

## Réception et retour arrière

Réutiliser les scripts, contrats et gates natifs. Preuve au SHA exact, UTC, environnement, périmètre et résultat attendu/réel. Les reçus privés restent privés ; un résultat absent, périmé ou non exécuté ne vaut pas PASS. Aucun apply, activation, changement de droits, rotation de secret, scan connecté ou dépense supplémentaire implicite. Toute action réelle suit le runbook revu, l'autorisation opérateur et le retour arrière. Ne pas clôturer sur le seul merge.
