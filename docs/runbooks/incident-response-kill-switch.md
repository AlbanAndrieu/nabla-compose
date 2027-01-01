# Réponse à compromission — quatre phases (H13/H15)

**Propriétaire uniquement pour les actions réelles.** Ce runbook complète
[le kill switch historique](kill-switch-20261129.md), et non une activation.
Exercice initial avec compte/VM non sensibles ; depuis un poste sain,
avec deux clés FIDO2 et une voie console indépendante. Ne jamais utiliser
le compte suspect pour administrer l'incident. UTC, incident ID opaque,
SHA du dépôt, acteurs et résultats privés ; ne pas publier logs bruts,
tokens, mails, pièces personnelles ou captures de secrets.

En cas d'exfiltration, propagation ou chiffrement en cours : isoler
immédiatement la machine/le réseau concerné, même si les snapshots n'ont
pas été réceptionnés. Documenter l'écart, sans attendre une phase parfaite.

## Phase 1 — casser les sessions et refresh tokens

Déterminer les UUID/realm/tenant à partir des journaux, comptes fédérés et
applications, conserver Wazuh/Suricata, Keycloak, Entra sign-in/audit,
Cloudflare Access, Vaultwarden, GitHub, LiteLLM et FastAPI (horodatage,
source et hash). Qualifier la confiance du poste d'administration et les
comptes de secours hors périmètre.

| Fournisseur | Action ciblée propriétaire | Preuve / limite |
| --- | --- | --- |
| Keycloak | Admin REST `POST /admin/realms/{realm}/users/{id}/logout` ; inspecter sessions ordinaires et offline ; dans le compte retirer les consentements/offline sessions concernés, et invalider les sessions clientes | 204 seul insuffisant ; vérifier absence de session et refresh refusé pour chaque client, offline et JWT access déjà émis inclus |
| Entra ID | Microsoft Graph `POST /v1.0/users/{id}/revokeSignInSessions` (ou Revoke sessions dans Entra), identité du bon tenant | Contrôler `signInSessionsValidFromDateTime` et refus ; délai possible, invité externe dépend du tenant d'origine |
| Cloudflare Access | `cf zero-trust access users revoke --email "$INCIDENT_USER_EMAIL"` après contrôle de l'account et identité ; API `POST /accounts/{id}/access/organizations/revoke_user` avec email ciblé | Révoquer sessions Access indépendamment de l'IdP, vérifier anciennes cookies et nouvelle connexion ; ne pas révoquer tous les utilisateurs |
| Vaultwarden | Désautoriser sessions du compte dans les réglages de sécurité ou console admin selon version ; `bw lock` sur poste sain | Lock CLI seul ne révoque pas les sessions serveur ; caches locaux déjà déchiffrés non effaçables à distance |
| Applications | FastAPI, OpenWebUI, GitHub, LiteLLM, Grafana, MCP et autres sessions/tokens natifs des comptes/services concernés : révoquer sessions, PAT, clés API, SSH compromis et secret de client, selon l'autorité native | SSO logout ne purge ni sessions locales ni clés machine ; n'enregistrer que l'identifiant de clé et le résultat |

Exemples pour une identité de test approuvée (pas de token en argument,
historique shell ou logs ; authentification administrative depuis poste
sain avec scopes limités ; prendre l'origine et le realm de l'inventaire,
jamais d'une URL fournie par l'incident) :

```bash
# Keycloak, kcadm authentifié sur l'origine de confiance, UUID exact.
kcadm.sh get "users/$INCIDENT_USER_ID" -r "$INCIDENT_REALM" --fields id,enabled
kcadm.sh create "users/$INCIDENT_USER_ID/logout" -r "$INCIDENT_REALM"
kcadm.sh get "users/$INCIDENT_USER_ID/sessions" -r "$INCIDENT_REALM"
# UUID client et ID session vérifiés dans la liste de ce compte uniquement.
kcadm.sh get "users/$INCIDENT_USER_ID/offline-sessions/$INCIDENT_CLIENT_UUID" -r "$INCIDENT_REALM"
# API Admin : DELETE /admin/realms/{realm}/sessions/{session}?isOffline=true
# Répéter uniquement pour les sessions de ce compte, puis vérifier liste et refus.
```

```powershell
# Graph authentifié sur le tenant approuvé, ID objet vérifié.
Get-MgUser -UserId $IncidentUserId -Property Id,AccountEnabled
Revoke-MgUserSignInSession -UserId $IncidentUserId
```

Ne pas attendre la phase 2 si une personne compromise peut se
réauthentifier : désactiver son compte maintenant, puis répéter la
révocation. Un JWT hors ligne peut rester accepté jusqu'à expiration ;
réduire l'accès au resource server/policy edge, vérifier le refus réel.
Ne jamais copier le refresh token compromis dans une console ou un ticket.

## Phase 2 — verrouiller les comptes et préserver les preuves

Pour Keycloak, désactiver le seul compte confirmé dans l'admin ou
`kcadm.sh update "users/$INCIDENT_USER_ID" -r "$INCIDENT_REALM" -s enabled=false`.
Pour Entra, bloquer la connexion (`Update-MgUser -UserId $IncidentUserId
-AccountEnabled:$false`) et répéter la révocation. Pour Cloudflare, bloquer
l'identité à l'IdP et dans la politique concernée si nécessaire, sans
désactiver tout Access. Préserver utilisateur, rôles, traces et preuve de
désactivation ; ne pas supprimer le compte. Ne jamais verrouiller le
compte de secours, les deux YubiKeys, l'accès console ou le canal SSH.

Avant arrêt, si sûr : recueillir métadonnées des processus, connexions,
journaux, événements et captures volatiles à l'aide d'outils de confiance ;
isoler les pièces de leur producteur (stockage chiffré, accès restreint,
manifest UTC SHA-256, chaîne de possession). Ne pas exporter automatiquement
les variables d'environnement Docker ni les fichiers secrets.

Inventorier chaque VM (disques/zvols, configuration et état) et conteneur
(image/digest, volumes/bind mounts, couche écrite et dépendances vers bases
partagées). Pour TrueNAS, identifier datasets `cpool/...` exacts et
zvols à partir de l'inventaire **réel**, pas du nom de service ; pour Talos,
repérer les PVC et CSI effectifs. Un snapshot Docker n'est pas une sauvegarde :
capturer les données persistantes ZFS et l'image/configuration déclarative ;
la RAM et la couche writable hors dataset nécessitent une capture distincte
si autorisée. Un snapshot ZFS live est au mieux crash-consistent, pas
nécessairement cohérent pour la base/VM ; utiliser quiesce/flush si possible
sans compromettre la preuve. Une copie isolée hors du pool protège d'un
compromis root ; contrôler capacité, rétention et droit de conservation.

Script versionné, check hors ligne (remplacer les exemples de datasets par
ceux explicitement vérifiés, ne pas utiliser le parent cpool) :

```bash
python3 scripts/truenas/incident-snapshot.py --api 26 --incident IR-001 \
  --dataset cpool/dataset-valide --dataset cpool/zvol-valide
# Opérateur sur TrueNAS uniquement après vérification de la famille API :
# reprendre la même commande avec --apply --acknowledge I_APPROVE_INCIDENT_SNAPSHOTS
```

API 25 utilise `pool.snapshot.create`, API 26 `zfs.resource.snapshot.create`
(version installée à confirmer). Chaque snapshot est non récursif, son
existence est vérifiée ; aucun rollback, purge ou export automatique.
Segmentation et snapshots ciblés peuvent être préférables à l'arrêt global.
Un échec de snapshot est PARTIAL et ne doit pas retarder une isolation urgente.

## Phase 3 — confinement et kill switch

Le propriétaire suspend les acteurs de redémarrage identifiés (Doco-CD,
cron, autostart, profils, HA) sans détruire leurs configurations. Examiner
[la procédure historique](kill-switch-20261129.md), le plan exact et le
canal de secours :

```bash
python3 scripts/truenas/kill-switch.py check
python3 scripts/truenas/kill-switch.py unlock-test
# Propriétaire exclusivement, depuis la workstation saine, après accord :
python3 scripts/truenas/kill-switch.py arm --apply --acknowledge I_ARM_THE_HOMELAB_KILL_SWITCH
```

Priorité tunnel Cloudflare, IA/bots, gel Vaultwarden, egress host puis
arrêts par criticité. Ne pas utiliser `--include-critical` dans le premier
exercice. Vérifier depuis un poste indépendant le refus WAN, l'absence de
flux host WAN déjà établis (IPv4/IPv6), des flux Docker/VM et workstation
compromis, l'arrêt durable (Doco-CD) et la continuité SSH sur LAN.
Le code actuel n'isole **pas** tous les flux forward Docker, VM, Talos,
ni les autres hôtes du LAN ; appliquer le confinement réseau indépendant
validé, notamment Freebox/switch/console. Aucun bouton HA automatique tant
que les contrôles ne sont pas réceptionnés.

Le journal privé `~/.config/nabla/kill-switch/armed.json` conserve les intentions,
succès observés et horodatés, incertitudes et pare-feu. Un second arm est refusé pour éviter
d'écraser la preuve. Une action incertaine exige un contrôle de réalité
indépendant : app/container/tables réellement arrêtés, modification
partielle, redémarrage parasite. Ne jamais supprimer le journal pour
contourner un refus.

## Phase 4 — éradication et reprise

1. Maintenir une barrière amont indépendante pendant la reprise ; vérifier
   contrôle du compte de secours, deux clés et chemin console. Déterminer
   cause, périmètre, persistance ; reconstruire depuis images et commit
   connus, en réseau isolé. Restaurer des clones validés, pas de rollback
   aveugle d'un snapshot d'incident potentiellement infecté.
2. Corriger la cause et renouveler secrets, sessions, PAT, service accounts
   et clés impactés depuis une station saine. Vérifier absence de nouveaux
   jetons et refus des anciens. Ne pas restaurer des jetons depuis backup.
3. Vérifier le journal et les profils TrueNAS ; si action incertaine,
   résoudre manuellement avec preuves avant de poursuivre : vérifier/retirer
   la table éventuelle si son état est inconnu, reconnaître les workloads
   réellement arrêtés et récupérer séparément ceux non confirmés. Après
   cette revue, l'opérateur peut ajouter
   `--acknowledge I_HAVE_RECONCILED_UNCERTAIN_ACTIONS` au disarm.
   Un journal v1 ancien n'est pas accepté automatiquement : rapprochement
   manuel et procédure historique indépendante.
4. Le propriétaire fait `python3 scripts/truenas/kill-switch.py disarm --apply`
   avec PIN/touch FIDO2. Le journal est actualisé après chaque reprise, et
   archivé après réussite ; le tunnel démarre en dernier. Ne pas rouvrir
   l'accès WAN tant que la barrière amont est maintenue et la recette finie.
5. Contrôler dépendances, Gatus, Prometheus, FastAPI OWNER et WAN depuis
   un poste indépendant, tests négatifs d'identité puis positifs limités.
   Réactiver comptes et accès WAN lors d'une décision séparée, surveiller
   les sign-ins et IOC, faire un RETEX et consigner le statut ACCEPTED.

### Références officielles

- [CISA StopRansomware — checklist](https://www.cisa.gov/sites/default/files/2025-03/StopRansomware-Guide%20508.pdf#page=21)
- [NIST SP 800-61r3](https://csrc.nist.gov/pubs/sp/800/61/r3/final)
- [Entra révocation en urgence](https://learn.microsoft.com/entra/identity/users/users-revoke-access)
- [Graph revokeSignInSessions](https://learn.microsoft.com/graph/api/user-revokesigninsessions)
- [Keycloak Admin REST](https://www.keycloak.org/docs-api/26.8.1/rest-api/index.html)
- [Keycloak offline access](https://www.keycloak.org/docs/latest/server_admin/index.html#_offline-access)
- [Cloudflare Access session management](https://developers.cloudflare.com/cloudflare-one/access-controls/access-settings/session-management/)
- [Cloudflare revoke user](https://developers.cloudflare.com/api/zero-trust/access/users/methods/revoke/)
- [TrueNAS snapshots](https://www.truenas.com/docs/scale/datasets/snapshots/creatingsnapshots/)
- [TrueNAS API 26 snapshot](https://api.truenas.com/v26.0/api_methods_zfs.resource.snapshot.create.html)
- [TrueNAS API 25 snapshot](https://api.truenas.com/v25.10/api_methods_pool.snapshot.create.html)
