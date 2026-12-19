# Conception — Software Factory et gouvernance GitHub

## Contexte et décision

Pilote OpenHands Talos reçu au niveau service ; jobs non basculés, stockage/egress, gouvernance et parité du moteur restent ouverts.

Compose possède Helm/PVC/réseau/VM, OpenClaw le moteur et l'admission ; Workstation capacité. Un seul writer/scheduler, pas de réactivation de devbox legacy.

## Réception et retour arrière

Réutiliser les scripts, contrats et gates natifs. Preuve au SHA exact, UTC, environnement, périmètre et résultat attendu/réel. Les reçus privés restent privés ; un résultat absent, périmé ou non exécuté ne vaut pas PASS. Aucun apply, activation, changement de droits, rotation de secret, scan connecté ou dépense supplémentaire implicite. Toute action réelle suit le runbook revu, l'autorisation opérateur et le retour arrière. Ne pas clôturer sur le seul merge.
