# Alertes d'intrusion — contrat et fiches de réponse

Spec : [define-intrusion-alerting](../../openspec/changes/define-intrusion-alerting/specs/intrusion-alerting/spec.md). Une fiche par règle ; le titre est le nom exact de l'alerte, car Alertmanager en déduit le lien envoyé sur Slack. Le contrôle hors ligne est `tests/test_security_alert_contract.py`.

## Contrat des libellés

| Champ | Valeur |
| --- | --- |
| `state` | `TENTATIVE`, `INTRUSION_PROBABLE` ou `VISIBILITE_PERDUE`. `INTRUSION_CONFIRMEE` est une décision humaine, jamais une règle. |
| `asset` | Actif visé, jamais un nom de compte |
| `alertname` | Nom de la règle, et ancre de sa fiche ci-dessous |
| `severity` | `warning` ou `critical` |
| `notify: observation` | Facultatif : visible dans Alertmanager, **muet sur Slack** |

Une règle nouvelle naît avec `notify: observation`. Après 14 jours de mesure (tâche 5.1) et au plus 2 fausses alertes par semaine, retirer ce libellé par une PR ; sinon régler la règle. Pendant l'observation, consulter Alertmanager : **l'absence de message Slack ne prouve rien pour ces règles**.

## Conduite commune

1. **Vérifier** dans Grafana (sources `loki` ou `loki-talos`), sur la fenêtre de l'alerte. Les noms de compte et adresses restent dans Loki, jamais dans Slack ni GitHub.
2. **Écarter une cause connue** : maintenance déclarée, scénario bénin autorisé, import `keycloak-config-cli`.
3. **Conserver les preuves** avant toute action : exporter les lignes utiles et l'heure UTC dans un dossier privé. Loki efface après 30 jours.
4. **Confiner** seulement avec **l'accord du propriétaire** : blocage, révocation, arrêt ou suppression sont décidés par lui, à chaque fois.
5. **Conclure** : fausse alerte (la compter), tentative, ou `INTRUSION_CONFIRMEE`. Une intrusion confirmée ouvre un compte rendu expurgé dans `docs/incidents/`.

## Identité — Keycloak

### KeycloakLoginErrorBurstByIp

Plus de 10 échecs en 5 min depuis une adresse. Vérifier `{namespace="keycloak"} |= "LOGIN_ERROR"` pour cette adresse : un seul compte (oubli, client mal configuré) ou plusieurs (pulvérisation de mots de passe). Chercher ensuite un succès de la même source. Confinement possible : bloquer l'adresse dans Cloudflare.

### KeycloakLoginErrorBurstByUser

Plus de 5 échecs en 15 min sur un compte. Demander au titulaire par un autre canal s'il en est l'auteur. Le verrouillage temporaire de Keycloak agit déjà. Confinement possible : désactiver le compte.

### KeycloakLoginAfterFailureBurstByIp

Une connexion réussit depuis une source qui vient d'échouer plus de 10 fois. Traiter comme un compte compromis jusqu'à preuve du contraire : relever compte, client et heure, puis lire les actions suivantes de cette session. Fausse alerte typique : plusieurs personnes derrière une même adresse. Confinement possible : fermer les sessions, désactiver le compte, changer son secret et vérifier ses rôles et facteurs.

### KeycloakLoginAfterFailureBurstByUser

Une connexion réussit sur un compte qui vient d'échouer plus de 5 fois, quelles que soient les adresses. Même conduite que la fiche précédente ; comparer l'adresse du succès à celles des échecs. Fausse alerte typique : mot de passe oublié puis retrouvé.

### KeycloakAdminAction

Une action d'administration a eu lieu. Elle est attendue pendant un import `scripts/talos/apply-keycloak-config.sh` ou une session par port-forward. Sinon, lire `operationType`, `resourceType` et `resourcePath`, puis comparer le realm à `kubernetes/keycloak/config-cli/realms/`. Confinement possible : désactiver l'administrateur concerné, fermer ses sessions, réappliquer la configuration versionnée.

### KeycloakLogsAbsent

Aucune ligne de Keycloak depuis 30 min : les règles d'identité sont aveugles. Contrôler le pod, puis la collecte, puis Loki de Talos. Une coupure sans maintenance est un signal, pas un simple incident technique.

## Réseau

### SuricataHighSeverityAlert

Signature de gravité 1. Elle corrobore mais ne prouve pas : chercher un effet sur l'hôte visé (connexion, processus, nouvelle destination). Tableau de bord « Suricata IDS ». Confinement possible : isoler l'hôte ou bloquer la destination.

### WorkstationSuricataAlert

Signature de gravité 2 impliquant la workstation. Identifier le processus à l'origine du flux avec le journal de l'hôte. Fausse alerte typique : outil qui demande son adresse publique.

### SuricataEventsAbsent

Plus d'événement réseau depuis 20 min. Contrôler l'App Suricata, la rotation de `eve.json`, puis la lecture par Alloy.

### NtopngAlert

Alerte ntopng de niveau erreur ou plus. Lire le détail dans ntopng, puis comparer à Suricata sur la même fenêtre.

## CrowdSec

### CrowdSecLocalDecision

Un scénario local a décidé d'un bannissement. `cscli alerts list` et `cscli decisions list` en donnent la cause. L'attaque est vue ; elle n'est bloquée que là où un bouncer est attaché. Fausse alerte typique : adresse du réseau local ou d'un proxy Cloudflare, à lever avec `cscli decisions delete` après accord.

### CrowdSecMetricsTargetDown

Prometheus ne lit plus `:6060` depuis 2 min. Contrôler l'App, puis la LAPI séparément.

### CrowdSecMetricsTargetAbsent

La cible a disparu de la configuration. Contrôler le job `crowdsec` de `apps/prometheus/prometheus.yml` et son chargement.

## Hôtes et conteneurs

### WorkstationAuthFailureBurst

Plus de 5 échecs PAM en 10 min. `sudo` ou le verrou d'écran indiquent souvent le propriétaire ; `sshd` indique une source distante à identifier. Chercher ensuite une ouverture de session réussie.

### WorkstationJournalAbsent

Le journal n'arrive plus depuis 30 min. Workstation éteinte : normal. Allumée : contrôler Alloy, et traiter un arrêt inexpliqué comme une tentative de dissimulation.

### FalcoRuntimeAlert

Falco a vu un comportement de gravité avertissement ou plus, ou un shell interactif dans un conteneur. Lire la règle, l'espace de noms et le pod dans `{namespace="falco"}`. Un `kubectl exec` du propriétaire est une fausse alerte. Confinement possible : isoler le pod par NetworkPolicy **avant** de le supprimer, sinon les preuves sont perdues.

### FalcoHeartbeatAbsent

Aucun relevé périodique de Falco depuis 45 min, tous nœuds confondus. Contrôler le DaemonSet avec `scripts/talos/install-platform-tools.sh --check falco`, puis la collecte. Limite : la panne d'un seul nœud n'est pas détectée.

## Mise en service

`NOT_RUN` depuis une session distante. Prérequis, à déployer ensemble :

1. **Keycloak** : `kubernetes/keycloak/deployment.yaml` passe le niveau des succès à `info`. Le pod redémarre (stratégie `Recreate`, coupure brève du SSO). Les succès, avec compte et adresse, sont alors conservés 30 jours dans Loki.
2. **Falco** : réappliquer les valeurs (`json_output`, relevé périodique), puis `kubernetes/platform-tools/falco-loki-rules.yaml`.
3. **Loki, Prometheus, Alertmanager** : recharger règles et routage.

Vérifier que Loki a chargé les groupes : **un seul fichier de règles invalide empêche le chargement de toutes les règles du même Loki**. Retour arrière : revert Git, puis redéploiement revu ; supprimer le ConfigMap `falco-loki-rules` si nécessaire.
