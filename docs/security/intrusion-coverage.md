# Couverture des intrusions — homelab et workstation

Étude des tâches 1.1 à 1.4 de [define-intrusion-alerting](../../openspec/changes/define-intrusion-alerting/tasks.md), le 23/12/2026. **Lecture du code et essais locaux seulement : aucun accès au runtime.** Alertes et fiches de réponse : [runbook](../runbooks/intrusion-alerts.md).

**Aucune technique n'est comptée comme couverte** : une règle dans Git sans événement récent observé reste `NOT_RUN`. La réception (tâches 5.x) peut seule changer ce statut.

## 1. Sources

« Centralisé » signifie que le code l'envoie dans un Loki ou dans Prometheus, donc qu'une règle peut le lire.

| Source | Événements utiles | Chemin dans le code | Rétention | Propriétaire | Centralisé |
| --- | --- | --- | --- | --- | --- |
| Suricata | Signatures, TLS, DNS, flux du LAN et de la workstation (miroir) | `eve.json` → Alloy → Loki, et CrowdSec | Loki 30 j ; fichier 7 rotations (1 j ou 1 Go) | nabla-compose | Oui |
| ntopng | Anomalies de flux | syslog → Alloy → Loki | Loki 30 j | nabla-compose | Oui |
| CrowdSec | Décisions locales | métriques → Prometheus → Mimir | Mimir 90 j | nabla-compose | Oui, en nombre par raison |
| Traefik | Requêtes HTTP, statut, adresse | `access.log` → CrowdSec | Non établie | nabla-compose | Non : lu par CrowdSec seul |
| Keycloak | Connexions, échecs, administration | pod → Alloy → Loki de Talos | 30 j annoncés ; configuration dans le dépôt Kubara, à vérifier | nabla-compose, Kubara | Oui |
| Falco | Comportement des conteneurs Talos | pod → Alloy → Loki de Talos | Idem | nabla-compose, Kubara | Oui |
| Journal workstation | sudo, SSH, PAM, unités systemd | journald → Alloy → Loki (rôle optionnel) | Loki 30 j | ansible-workstation | Oui |
| auditd workstation | Écritures sur identités, sudoers, PAM, sshd, cron, unités, modules, `ld.so.preload` | `/var/log/audit` | 8 × 32 Mo | ansible-workstation | **À prouver (3.1)** |
| AIDE, rkhunter, Lynis, ClamAV | Intégrité et rootkits, chaque jour ou semaine | rapports locaux | Non établie | ansible-workstation | Non |
| Docker workstation | Journaux des conteneurs | `json-file` local, écarté : lire le socket équivaut à root | Rotation Docker | ansible-workstation | Non, choix documenté |
| Docker TrueNAS | Journaux des conteneurs | proxy en lecture → Alloy, sur étiquette | Loki 30 j | nabla-compose | Rôles `media` et `security` (Vaultwarden) |
| TrueNAS | Sessions, sudo, partages SMB | [audit intégré](https://www.truenas.com/docs/scale/25.10/scaletutorials/systemsettings/auditingscale/) | Une semaine au moins selon l'éditeur | nabla-compose | Non |
| Vaultwarden | [Échecs de connexion et de jeton d'administration](https://github.com/dani-garcia/vaultwarden/wiki/Fail2Ban-Setup) | sortie standard → Alloy (liste blanche, compte masqué) → Loki | Loki 30 j | nabla-compose | Oui, échecs et battement seuls |
| Cloudflare Access | Autorisations et refus | portail Cloudflare | [24 h en offre gratuite, 30 j ou 180 j sinon](https://developers.cloudflare.com/cloudflare-one/insights/logs/) | nabla-compose | Non |
| Wazuh | Intégrité, paquets, journaux d'hôte | gestionnaire et indexeur dédiés | Non établie | nabla-compose, ansible-workstation | Non : agent désactivé, alertes non reliées |
| Microsoft Sentinel | Connexions Entra ID, règles `kc01` à `kc06` | Azure | Non établie | nabla-compose | Séparé, voir 1.5 |

## 2. Matrice ATT&CK

- **RÈGLE** : règle codée et testée hors ligne, runtime `NOT_RUN`.
- **SOURCE** : la donnée est centralisée, mais aucune règle ne la lit.
- **AVEUGLE** : aucune donnée centralisée.

### Homelab

| Tactique | Technique | Actif | Source et règle | Statut |
| --- | --- | --- | --- | --- |
| Accès initial | T1190 service exposé | Applications derrière Traefik | `CrowdSecLocalDecision`, `SuricataHighSeverityAlert` ; HTTPS opaque pour Suricata | RÈGLE (tentative) |
| Accès initial | T1078 compte valide | Keycloak | `KeycloakLoginAfterFailureBurstByIp`, `KeycloakLoginAfterFailureBurstByUser` | RÈGLE |
| Accès initial | T1078 compte valide | Cloudflare Access, TrueNAS | Journaux non centralisés | AVEUGLE |
| Identifiants | T1110 force brute | Keycloak | `KeycloakLoginErrorBurstByIp`, `KeycloakLoginErrorBurstByUser`, `KeycloakAccountLockout` | RÈGLE |
| Identifiants | T1110, T1555 coffre de mots de passe | Vaultwarden | `VaultwardenLoginFailureBurst`, `VaultwardenAdminTokenFailure` ; le succès ne laisse aucune ligne exploitable | RÈGLE (tentative) |
| Élévation | T1611 évasion de conteneur | Talos | `FalcoRuntimeAlert` | RÈGLE |
| Élévation | T1611 évasion de conteneur | Docker TrueNAS | Aucun capteur d'exécution | AVEUGLE |
| Persistance | T1098, T1136 comptes | Keycloak | `KeycloakAdminAction` | RÈGLE |
| Persistance | T1098, T1136, T1610 comptes et conteneurs | TrueNAS | Audit local seulement | AVEUGLE |
| Mouvement latéral | T1021 services distants | LAN | `NtopngAlert`, `SuricataHighSeverityAlert` | RÈGLE (signal réseau) |
| Exfiltration | T1048, T1567 | LAN | `NtopngAlert` ; contenu chiffré | RÈGLE (indice faible) |
| Neutralisation | T1562 capteur arrêté | Suricata, CrowdSec, Keycloak, Falco, Vaultwarden | `SuricataEventsAbsent`, `CrowdSecMetricsTargetDown`, `CrowdSecMetricsTargetAbsent`, `KeycloakLogsAbsent`, `FalcoHeartbeatAbsent`, `VaultwardenLogsAbsent` | RÈGLE |
| Neutralisation | T1562 chaîne d'alerte arrêtée | Loki de TrueNAS, Alertmanager, Apprise | `AlertChainHeartbeat` et observateur de la workstation | RÈGLE |
| Neutralisation | T1562 alertes mises en silence | Alertmanager | Observateur de la workstation, code `SILENCE_UNDECLARED` | RÈGLE |

### Workstation

| Tactique | Technique | Source et règle | Statut |
| --- | --- | --- | --- |
| Accès initial | T1078 connexion SSH | `WorkstationSshLogin` | RÈGLE |
| Accès initial | T1078 connexion locale inhabituelle | Journal | SOURCE |
| Accès initial | T1566, T1189 logiciel ou page piégés | `WorkstationSuricataAlert` ; contenu chiffré | RÈGLE (signal réseau) |
| Identifiants | T1110 force brute | `WorkstationAuthFailureBurst` | RÈGLE |
| Élévation | T1548.003, T1098, T1136 règles sudo, comptes, PAM modifiés | `WorkstationPrivilegeChanged` | RÈGLE, sous réserve de 3.1 |
| Élévation | T1548.003 usage de sudo | Journal ; sans mot de passe demandé, un abus ne produit aucun échec | SOURCE |
| Persistance | T1543.002, T1053.003 unités système et utilisateur, cron | `WorkstationPersistenceChanged` | RÈGLE, sous réserve de 3.1 |
| Persistance | T1574.006 préchargement | `WorkstationPreloadChanged` | RÈGLE, sous réserve de 3.1 |
| Persistance | T1547.006 modules du noyau | auditd ; aucune règle, usage légitime fréquent | SOURCE, sous réserve de 3.1 |
| Persistance | T1098.004 clé SSH ajoutée | `WorkstationSshKeyChanged` | RÈGLE, sous réserve de 3.1 |
| Mouvement latéral | T1021.004 SSH vers le LAN | `NtopngAlert`, Suricata par le miroir | RÈGLE (signal réseau) |
| Exfiltration | T1048, T1567 | `WorkstationSuricataAlert`, `NtopngAlert` ; contenu chiffré | RÈGLE (indice faible) |
| Neutralisation | T1562 journal coupé | `WorkstationJournalAbsent` | RÈGLE |
| Neutralisation | T1562 capteur arrêté, audit coupé ou muet | `WorkstationSensorStopped`, `WorkstationAuditDisabled`, `WorkstationAuditAbsent` | RÈGLE |

### Écarts, par exposition et impact

| Rang | Écart | Pourquoi ce rang | Fermeture avec l'existant | Tâche |
| --- | --- | --- | --- | --- |
| 1 | Vaultwarden | Exposé sur Internet, contient tous les secrets | Codé le 23/12, à déployer : collecte filtrée et trois règles | 2.9 |
| 2 | TrueNAS : sessions, sudo, comptes | Héberge presque tout, chaîne d'alerte comprise ; exposition LAN et Access | Audit intégré vers Alloy, faisabilité à établir | 2.10 |
| 3 | auditd de la workstation, clés SSH, sudo | Poste d'administration de tout le reste | Règles codées le 23/12 (3.2) ; arrivée des événements à prouver sur le poste | 3.1, 3.2 |
| 4 | Cloudflare Access | Porte d'entrée publique, mais Keycloak et les applications voient la suite | Lecture périodique, à étudier après les rangs 1 à 3 | — |
| 5 | Docker TrueNAS, exécution | Impact fort, exposition indirecte | Aucune sans nouveau capteur | — |

Aucun nouvel outil n'est justifié : les rangs 1 à 3 se ferment avec Alloy, Loki et auditd.

**Écarts dont l'acceptation est proposée au propriétaire, à revoir le 31/03/2027 :**

- **Exécution Docker sur TrueNAS** : un capteur eBPF demanderait des privilèges élevés et de la mémoire sur l'hôte qui porte la chaîne d'alerte.
- **Contenu chiffré et exfiltration** : l'inspection TLS créerait un point de compromission plus grave que l'écart.
- **Cloudflare Access** : revoir après les rangs 1 à 3.
- **Docker de la workstation** : la collecte donnerait à Alloy un accès équivalent à root.

## 3. Synthèse sur 24 h : option A retenue

Essai du 23/12 avec Loki 3.7.11, Mimir 3.2.7 et leurs configurations du dépôt ; règles Suricata et workstation réelles, fenêtres raccourcies à 8 s.

| Critère | A : `ALERTS` de Loki vers Mimir | B : rejouer les requêtes LogQL | C : API d'Alertmanager |
| --- | --- | --- | --- |
| Alerte résolue avant la synthèse | **Conservée**, début et fin compris | Retrouvée | **Perdue** : liste vide après résolution |
| Alertes de Prometheus (CrowdSec) | Déjà dans Mimir, même requête | Autre moteur à interroger | Oui |
| Coupure de 12 s du stockage | Alerte reçue au retour, aucun échantillon en échec | Sans objet | Sans objet |
| Fidélité | État réellement calculé par la règle | Recalcul : ignore les pannes d'évaluation, à tenir égal aux règles | État réel |
| Coût | Une option de Loki, aucun service | Une requête par règle et par Loki | Aucun |

Requête de la synthèse, limitée à des champs fermés :

```promql
count by (alertname, state, asset, severity) (
  max_over_time(ALERTS{alertstate="firing", state!=""}[24h])
)
```

Début et fin : `min_over_time` et `max_over_time` de `timestamp(ALERTS{…})[24h:1m]`, avec le même regroupement.

Mise en œuvre (tâche 2.8) dans `apps/grafana/config/loki.yml`, essayée avec cette configuration :

- **Dossier du journal d'écriture :** `/loki/ruler-wal`, sur le volume. Le défaut est un chemin relatif hors du volume.
- **Filtre :** seule la série `ALERTS` part vers Mimir.
- **Texte hostile :** Mimir reçoit tous les libellés, dont `signature`, `user` et `src_ip`, et les garde 90 jours contre 30 dans Loki. Le collecteur ne lit que le résultat regroupé ci-dessus.
- **Deux Loki :** celui de Talos demande la même option dans le dépôt Kubara (tâche 2.11), sinon Keycloak et Falco manquent à la synthèse.
- **Délai après une panne de Mimir :** de 8 s à plus de 45 s, car Mimir peut demander à Loki d'attendre (1 min 21 s relevée).
- **Perte confirmée par essai :** une alerte émise pendant une panne de Mimir disparaît de l'historique si Loki redémarre avant le retour de Mimir. Slack l'a tout de même reçue par Alertmanager. Autres pertes possibles : panne plus longue que `ruler.wal.max-age` (4 h par défaut), évaluation pendant le démarrage de Loki ([documentation](https://grafana.com/docs/loki/latest/operations/recording-rules/)).
- **Arrêt de Loki :** environ 3 s avec Mimir, plus de 10 s sans ; Docker le tue alors.
- **Absence de résultat :** elle ne prouve rien sans les signaux de vie. La synthèse vérifie d'abord la fraîcheur des sources.

Mémoire de Loki dans l'essai : 154 à 166 Mio avant, 187 à 198 Mio après 500 alertes simultanées (limite 640 Mio) ; ce relevé inclut l'évaluation des règles. Charge réelle de Loki et de Mimir (960 Mio) : non mesurée.

## 4. Workstation : auditd + Loki retenu

| Critère | auditd + journal → Loki | Wazuh |
| --- | --- | --- |
| Connexion, sudo, unité, préchargement, arrêt de capteur (3.2) | Oui, règles LogQL à écrire | Oui, règles fournies |
| Clé SSH | Surveillance auditd à ajouter | Chemin à ajouter au contrôle d'intégrité |
| Intégrité des fichiers | AIDE, chaque nuit | Plus fréquente |
| Vulnérabilités des paquets | Suivi CTEM existant | Oui, en doublon |
| Limites mémoire sur TrueNAS | Aucune nouvelle | 3 968 Mio : gestionnaire 1 536, indexeur 2 048, tableau de bord 384 |
| Chemin d'alerte | Existant et testé | À construire vers Alertmanager |
| Exploitation | Un fichier de règles auditd, un fichier Loki | Certificats, comptes, versions liées, enrôlement à durcir |

Wazuh sait aussi exploiter auditd : pour les besoins de 3.2, il lirait la même donnée par un chemin plus lourd. L'agent reste donc désactivé et **3.3 n'est pas retenue**. L'arrêt éventuel du gestionnaire relève du [pilote H08](../runbooks/wazuh-opensearch-resource-convergence-2026-12-05.md), pas de cette étude.

**Rouvrir ce choix si** 3.1 échoue, si un second poste entre dans le périmètre, ou si l'observation de 14 jours montre un manque que Loki ne sait pas exprimer.

Preuve attendue de 3.1, sur la workstation : modifier un fichier surveillé sans effet, puis chercher la clé auditd dans Loki.

```logql
{job="workstation-journal", transport="audit"} |= "persistence"
```

Journald collecte les événements d'audit par `systemd-journald-audit.socket`, qui [peut être désactivé](https://www.freedesktop.org/software/systemd/man/latest/journald.conf.html). Si la requête est vide, contrôler d'abord cette unité.

Non mesuré : mémoire réelle des deux solutions. Les chiffres de Wazuh sont des limites Compose, pas une consommation.
