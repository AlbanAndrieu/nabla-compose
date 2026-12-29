# Alertes d'intrusion — contrat et fiches de réponse

Ce que ces alertes ne voient pas : [étude de couverture](../security/intrusion-coverage.md).

Spec : [define-intrusion-alerting](../../openspec/changes/define-intrusion-alerting/specs/intrusion-alerting/spec.md). Une fiche par règle ; le titre est le nom exact de l'alerte, car Alertmanager en déduit le lien envoyé sur Slack. Le contrôle hors ligne est `tests/test_security_alert_contract.py`.

## Contrat des libellés

| Champ | Valeur |
| --- | --- |
| `state` | `TENTATIVE`, `INTRUSION_PROBABLE` ou `VISIBILITE_PERDUE`. `INTRUSION_CONFIRMEE` est une décision humaine, jamais une règle. |
| `asset` | Actif visé, jamais un nom de compte |
| `alertname` | Nom de la règle, et ancre de sa fiche ci-dessous |
| `severity` | `warning` ou `critical` |
| `notify: observation` | Facultatif : visible dans Alertmanager, **muet sur Slack** |
| `notify: heartbeat` | Réservé au signal de vie, sans `state` |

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

### KeycloakAccountLockout

Keycloak vient de verrouiller au moins un compte après des échecs répétés. L'alerte ne nomme pas le compte : le lire dans les événements `USER_DISABLED_BY_*_LOCKOUT` du pod, puis suivre la fiche KeycloakLoginErrorBurstByUser. Fausse alerte typique : mot de passe oublié. Un verrouillage n'est pas une compromission ; chercher surtout une connexion réussie dans les minutes qui suivent. Ne pas déverrouiller avant d'avoir joint le titulaire par un autre canal.

### KeycloakAdminAction

Une action d'administration a eu lieu. Elle est attendue pendant un import `scripts/talos/apply-keycloak-config.sh` ou une session par port-forward. Sinon, lire `operationType`, `resourceType` et `resourcePath`, puis comparer le realm à `kubernetes/keycloak/config-cli/realms/`. Confinement possible : désactiver l'administrateur concerné, fermer ses sessions, réappliquer la configuration versionnée.

### KeycloakLogsAbsent

Aucune ligne de Keycloak depuis 30 min : les règles d'identité sont aveugles. Contrôler le pod, puis la collecte, puis Loki de Talos. Une coupure sans maintenance est un signal, pas un simple incident technique.

## Coffre — Vaultwarden

Loki ne reçoit que trois formes de lignes, compte masqué. Le compte visé se lit sur l'hôte : `docker logs vaultwarden`.

### VaultwardenLoginFailureBurst

Plus de 5 échecs en 10 min, tous comptes et adresses confondus. Lire les adresses dans `{container="vaultwarden"} |= "Username or password"`. Un client Bitwarden mal configuré ou un mot de passe oublié sont les fausses alertes typiques. Vérifier ensuite les appareils et sessions récents du compte : **Vaultwarden n'écrit pas les connexions réussies de façon exploitable, l'alerte ne dit donc pas si l'attaque a abouti**. Confinement possible : bloquer l'adresse dans Cloudflare, fermer les sessions, changer le mot de passe maître.

### VaultwardenAdminTokenFailure

Un jeton d'administration faux. Depuis Internet, Cloudflare Access protège `/admin` : une adresse publique signifie qu'Access a été franchi ou contourné. Une adresse du LAN désigne un poste à identifier. Confinement possible : désactiver la page d'administration, changer le jeton.

### VaultwardenLogsAbsent

Aucune ligne depuis 15 min. Gatus lit `/api/version` chaque minute, ce qui en produit une. Contrôler dans l'ordre Vaultwarden, Gatus, le proxy Docker, puis Alloy.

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

### WorkstationSshLogin

Connexion SSH acceptée, alors que `sshd` est installé mais arrêté par choix : **attendue seulement si vous venez de l'activer**. Lire l'adresse, le compte et l'empreinte de clé dans `{job="workstation-journal", syslog_identifier=~"sshd.*"}`. Confinement possible : arrêter `ssh.service`, fermer la session, retirer la clé.

### WorkstationSshKeyChanged

`authorized_keys` a été écrit, pour l'utilisateur ou `root`. Comparer le fichier à la sauvegarde Restic et relever le programme (`comm`, `exe`) et la session (`auid`, `ses`) de la ligne d'audit. Confinement possible : retirer la clé inconnue, puis chercher par où elle est arrivée.

### WorkstationPreloadChanged

`/etc/ld.so.preload` charge du code dans tous les programmes ; ce fichier n'a pas d'usage normal ici. Traiter comme une compromission jusqu'à preuve du contraire. **Ne pas se fier aux commandes du poste** : examiner le disque depuis un support externe.

### WorkstationPersistenceChanged

Tâche cron (`persistence`) ou unité systemd (`systemd_units`) écrite, système ou utilisateur. Fausses alertes typiques : installation d'un paquet, `systemctl enable`, Ansible. Les écritures de `snapd` sont ignorées. Confinement possible : désactiver l'unité et en garder une copie.

### WorkstationPrivilegeChanged

Écriture sur les comptes, `sudoers`, PAM, `sshd` ou la configuration d'audit ; `watch` dit lequel. Fausses alertes typiques : mise à jour de paquets, Ansible. L'usage de `sudo` lui-même n'est pas couvert. Confinement possible : restaurer le fichier, verrouiller le compte ajouté.

### WorkstationSensorStopped

`auditd`, CrowdSec, fail2ban, UFW ou AppArmor s'est arrêté sans redémarrage ni extinction du poste. Relancer le service, puis chercher qui l'a arrêté.

### WorkstationAuditDisabled

Des règles d'audit ont été retirées, ou l'audit coupé. `augenrules --load` retire aussi les anciennes règles : normal pendant un apply Ansible. Sinon, recharger les règles et traiter comme une tentative de dissimulation.

### WorkstationAuditAbsent

Le journal arrive mais aucun événement d'audit depuis 2 h : les règles ci-dessus sont aveugles. Contrôler `systemd-journald-audit.socket`, puis `auditctl -s` et `auditctl -l`. **C'est aussi le résultat attendu si la preuve 3.1 échoue.**

### FalcoRuntimeAlert

Falco a vu un comportement de gravité avertissement ou plus, ou un shell interactif dans un conteneur. Lire la règle, l'espace de noms et le pod dans `{namespace="falco"}`. Un `kubectl exec` du propriétaire est une fausse alerte. Confinement possible : isoler le pod par NetworkPolicy **avant** de le supprimer, sinon les preuves sont perdues.

### FalcoHeartbeatAbsent

Aucun relevé périodique de Falco depuis 45 min, tous nœuds confondus. Contrôler le DaemonSet avec `scripts/talos/install-platform-tools.sh --check falco`, puis la collecte. Limite : la panne d'un seul nœud n'est pas détectée.

## Chaîne d'alerte

### AlertChainHeartbeat

Ce signal est **toujours actif** quand la chaîne fonctionne ; Slack ne le reçoit jamais. Le journal de la workstation l'alimente : il prouve la collecte, Loki, ses règles et Alertmanager. `scripts/workstation/observe-alert-chain.py` le lit toutes les 5 min depuis la workstation et écrit directement à Slack `VISIBILITE_PERDUE`, avec un code :

| Code | À contrôler |
| --- | --- |
| `ALERTMANAGER_UNREACHABLE` | TrueNAS, réseau, puis App Prometheus |
| `HEARTBEAT_ABSENT` | Alloy de la workstation, Loki, puis le chargement des règles |
| `APPRISE_UNREACHABLE` | App Apprise ; les alertes sont calculées mais ne partent plus |
| `SILENCE_UNDECLARED` | Un silence Alertmanager que l'observateur ne connaît pas, actif, prévu ou terminé depuis moins de 15 min. Lire ses critères dans `http://172.17.0.24:9093/#/silences` et les alertes qu'il couvrait. S'il vient de vous : `observe-alert-chain.py accept-silence <ID>`. Sinon, le supprimer et traiter comme une tentative de dissimulation : Alertmanager n'authentifie pas le LAN et le nom de l'auteur est un texte libre |

L'observateur est sur la workstation parce que le plan de contrôle Talos est lui-même une VM de TrueNAS.

**Installation** (utilisateur, sans `sudo`), depuis un checkout publié :

```sh
install -D -m 0755 scripts/workstation/observe-alert-chain.py ~/.local/lib/nabla/observe-alert-chain.py
install -D -m 0644 -t ~/.config/systemd/user config/workstation/systemd/nabla-alert-chain.{service,timer}
install -d -m 0700 ~/.config/nabla
( umask 077; "${EDITOR:-vi}" ~/.config/nabla/alert-chain.env )  # NABLA_ALERT_CHAIN_SLACK_WEBHOOK_URL=…
~/.local/lib/nabla/observe-alert-chain.py check
systemctl --user daemon-reload && systemctl --user enable --now nabla-alert-chain.timer
```

Déployer d'abord la règle dans Loki, sinon l'observateur annonce `HEARTBEAT_ABSENT`. Pour observer sans session ouverte : `loginctl enable-linger`.

**Maintenance annoncée** : `observe-alert-chain.py maintenance --hours 2` (24 h au plus, `0` pour y mettre fin). La surveillance reprend seule à l'échéance ; un silence non déclaré est signalé même pendant la maintenance. La commande pose aussi un silence Alertmanager sur les alertes que des travaux déclenchent : clés SSH, persistance, privilèges, capteur arrêté, audit désactivé. Une connexion SSH et `ld.so.preload` alertent toujours. Le silence coupe seulement Slack : Alertmanager l'affiche et Mimir garde l'alerte.

**Réception** : déclarer l'essai, arrêter Apprise moins de 30 min, relever les heures des deux messages (perte, retour).

**Limites** : aucune surveillance quand la workstation est éteinte ou en veille ; `/status` d'Apprise ne prouve pas la livraison sur Slack ; le Loki de Talos (règles Keycloak et Falco) n'a pas ce battement.

**Retour arrière** : `systemctl --user disable --now nabla-alert-chain.timer`.

## Mise en service

`NOT_RUN` depuis une session distante. L'ordre de la recette et les preuves attendues sont dans les [tâches OpenSpec 5.4 à 5.11](../../openspec/changes/define-intrusion-alerting/tasks.md) ; détail par composant :

1. **Keycloak** : `kubernetes/keycloak/deployment.yaml` passe le niveau des succès à `info`. Le pod redémarre (stratégie `Recreate`, coupure brève du SSO). Les succès, avec compte et adresse, sont alors conservés 30 jours dans Loki.
2. **Falco** : réappliquer les valeurs (`json_output`, relevé périodique), puis `kubernetes/platform-tools/falco-loki-rules.yaml`.
3. **Loki, Prometheus, Alertmanager** : recharger règles et routage. Le redéploiement de l'App `grafana` active aussi l'envoi des alertes à Mimir : après une première alerte, `ALERTS{state!=""}` doit renvoyer une série dans la source Mimir de Grafana.
4. **Vaultwarden**, dans cet ordre : Alloy **avant** l'étiquette `com.albandrieu.nabla.logs`, sinon des lignes non filtrées, jetons de session compris, entrent dans Loki ; puis l'App Vaultwarden, Gatus, et les règles. Vérifier que `{container="vaultwarden"} |= "token="` ne renvoie rien, et que l'adresse d'un échec volontaire depuis Internet est bien celle du client.
5. **Workstation** : règles auditd par `playbooks/security-scans.yml` d'ansible-workstation, **avant** les règles Loki, puis réinstaller `observe-alert-chain.py`. Preuve 3.1 : déclarer une maintenance, exécuter `touch ~/.config/systemd/user/nabla-test.service`, le supprimer, puis chercher `{job="workstation-journal", transport="audit"} |= "systemd_units"`.

Vérifier que Loki a chargé les groupes : **un seul fichier de règles invalide empêche le chargement de toutes les règles du même Loki**. Retour arrière : revert Git, puis redéploiement revu ; supprimer le ConfigMap `falco-loki-rules` si nécessaire.
