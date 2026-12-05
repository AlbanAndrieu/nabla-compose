# Alertmanager → Apprise : transport de notification unifié

**CODED, NOT_RUN** : le Big Bang autorise l'interruption des services, pas la perte silencieuse d'alertes critiques.

Alertmanager 0.35 reste l'autorité pour la déduplication, l'agrégation, les silences et les inhibitions. Sa sortie devient un webhook vers **l'Apprise déjà déployé**, sans token Slack injecté dans Alertmanager. Le réseau privé `intranet` permet d'utiliser `http://apprise:8000/notify` directement : aucune nouvelle exposition publique, aucune instance Apprise additionnelle.

Le champ `webhook_configs.payload` est supporté par Alertmanager 0.35 et produit `{title,body,type}` pour le endpoint Apprise stateless. Les champs dynamiques passent par `toJson` pour garantir l'échappement. Ne pas envoyer de descriptions libres/prompt/PII. La destination Slack et les autres canaux sont contrôlés **uniquement** par `APPRISE_STATELESS_URLS` dans le secret `/mnt/cpool/secrets/runtime/apprise/.env.secrets` root-only.

Préflight sur Workstation : `docker compose config --quiet`, `amtool check-config apps/prometheus/alertmanager.yml` (version 0.35), inspection des conteneurs et réseaux, vérification que l'API Apprise a une destination active (sans imprimer l'URL). Tester deux alertes factices FIRING/RESOLVED, le rendu des guillemets dans les labels, la réception Slack et les métriques Apprise. La réponse HTTP 2xx seule ne garantit pas la remise. Si le test échoue, restaurer le fichier précédent et l'ancienne configuration de secrets **avant** de supprimer l'ancienne destination.

Ne pas mettre tous les producteurs directement sur Apprise : Gatus, Uptime Kuma, Wazuh et Sentry doivent produire des événements vers une chaîne dédupliquée, avec Apprise comme transport final. Les connecteurs sans webhook compatible restent à qualifier dans la roadmap.

Références : https://prometheus.io/docs/alerting/0.35/configuration/ et https://github.com/caronc/apprise-api.
