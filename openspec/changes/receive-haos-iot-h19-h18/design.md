# Conception — Home Assistant OS et inventaire physique

## Contexte et décision

HAOS installé, onboarding et redémarrage documentés ; sauvegarde restaurée et intégrations radio restent ouvertes. Import NetBox initial idempotent déjà reçu ; collecteurs natifs et jointure restent non reçus.

Respecter H19 avant H18. Aucun appairage, achat ou action sur alarme/volets ; conserver ancienne App arrêtée pour rollback.

## Réception et retour arrière

Réutiliser les scripts, contrats et gates natifs. Preuve au SHA exact, UTC, environnement, périmètre et résultat attendu/réel. Les reçus privés restent privés ; un résultat absent, périmé ou non exécuté ne vaut pas PASS. Aucun apply, activation, changement de droits, rotation de secret, scan connecté ou dépense supplémentaire implicite. Toute action réelle suit le runbook revu, l'autorisation opérateur et le retour arrière. Ne pas clôturer sur le seul merge.
