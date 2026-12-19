# Conception — Réception du profil DECEPTION et des transitions TrueNAS

## Décision

Le profil déclaré reste exclusif, bloqué et sans racine exécutable. Réutiliser plan-app-lifecycle-order, garde opérationnelle, audit cron/autostart, restore-app-set, état de profil et contrats existants. H17/H05 fiabilisent l'identité des preuves, H10 et H16 restent dans l'ordre approuvé ; pas de déploiement ou de marqueur d'enrôlement sur NAS ici.

## Contraintes

Réutiliser les composants et les contrats natifs ; aucune nouvelle instance permanente sans justification de capacité. Échantillons et marqueurs strictement synthétiques. Ne pas présumer qu'un code fusionné est déployé. Les actions connectées et les transitions nécessitent une autorisation opérateur distincte, un périmètre et un rollback approuvés. Pas d'accès guest au SI, aux clés ni au réseau de production.

## Réception et retour arrière

Preuve privée par contrôle : SHA/code et version installée, date UTC, environnement et provenance, résultat attendu/réel, refus négatifs et restauration. Référencer l'ID d'origine dans le reçu. En cas d'échec ou information manquante, rester NOT_RUN/BLOCKED ; ne pas réactiver automatiquement un service.
