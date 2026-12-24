# TrueNAS — profils opérationnels et isolation de sécurité (04/12/2026)

Statut PARTIAL / NOT_VERIFIED. Proposition opérateur validée dans son principe, aucun changement runtime, stockage, réseau, secret ou horaire. Extension H10/H11 (ressources et exploitation) et H04 ([Deception Lab](../security/deception-lab.md)), sans modifier l'ordre global H17 → H13 → H05, H18 en parallèle.

## Principes

Le profil est une politique d'exploitation au-dessus des Apps TrueNAS et du catalogue V2, pas un remplacement de leurs manifestes. Deux axes : disponibilité/ressources (profils combinables) et frontière de confiance (DECEPTION exclusif). Le fait de stopper une App n'est pas une barrière de sécurité. Le NAS conserve son rôle stockage ; les programmes réellement malveillants restent sur hôte physique distinct. Le profil DECEPTION sur NAS ne permet que simulations bénignes/leurres et instrumentation de confiance dans VM dédiée ; aucun échantillon inconnu ni contre-exploitation active. Pour un futur mode haute assurance, étudier un hôte ou disque de boot/pool lab distinct avec données privées physiquement déconnectées ; ne pas assimiler cela à un simple profil Docker.

## Profils candidats (IDs runtime à résoudre dans le catalogue V2 et app.query)

| Profil | Applications / capacités candidates | Données et exclusions |
| --- | --- | --- |
| CORE | Administration hors bande, DNS minimal, surveillance stockage et santé, supervision légère ; Cloudflare/Traefik/CrowdSec/honeypot publics seulement selon routes approuvées | Pas de dépendance implicite à Vaultwarden pour entrer/sortir du mode lab ; secrets d'administration de secours hors NAS |
| DEVSECOPS | sample, sentry, postgres, redis, nexus, grafana/pyroscope, Gatus, DefectDojo et Dependency-Track à la demande ; MCP Sentry/Gatus/Grafana autorisés selon besoin | Bases et comptes de test dédiés, pas de dump de données privées ; Sentry télémétrie expurgée et quotas |
| PRIVATE_AI | openwebui, openrag, docling, litellm, langfuse, opensearch, clickhouse, postgres, redis, minio selon dépendances ; Ollama workstation | Corpus Bababou et index/vector stores, journaux/prompts, pièces jointes, cache ; accès privé, pas d'envoi externe de pièces sans approbation |
| SMART_HOME_SECURITY | HAOS VM (déployée H19 ; ancienne App désactivée), Pi-hole, Zigbee/EnOcean/Overkiz/Hue ; CrowdSec, Suricata, Wazuh/ntopng selon besoin | Segmentation IoT, alarmes indépendantes préservées ; vérifier fonctions critiques avant toute interruption ; ne pas réveiller HA natif et HAOS en double |
| MEDIA | Jellyfin/Emby/Plex selon arbitrage, ARR et indexeurs/téléchargements selon inventaire, Recyclarr/Cleanuparr | Dataset média uniquement, accès privé ; éviter plusieurs transcodeurs ; ARR ne reçoit aucun accès aux corpus juridiques |
| MAINTENANCE | sauvegarde PostgreSQL, snapshots/replication/scrub, ClamAV, diagnostics, mises à jour autorisées | Fenêtres dédiées, holds jobs, sauvegardes testées ; pas de scan lab vers datasets de production ; maintenance destructive exclue |
| ECO_NIGHT | CORE et traitements nocturnes approuvés (H21 RSS, night-window existant) | Budgets CPU/RAM/disque, pas de réveil implicite d'App interdite |
| DECEPTION | VM lab dédiée, INetSim, proxy local sans upstream, honeytokens synthétiques, capteur local, supervision de confiance minimale et export expurgé après run | Exclusif : aucune route vers LAN/WAN/host/management depuis guest, pas de Vaultwarden, données privées, NFS/SMB/iSCSI, credentials, agents MCP/LLM de production, socket Docker ou passthrough ; uniquement fixtures bénignes |

CORE est un ensemble de capacités, non un allowlist universel : le noyau autorisé en DECEPTION est plus strict (management hors bande et contrôle de santé indépendant, pas d'accès depuis guest). Vérifier impact DNS, accès Internet du foyer et alarmes avant bascule ; déplacer les fonctions critiques hors NAS si nécessaire. Les listes ne sont ni exhaustives ni des ordres de démarrage. Toute App inconnue ou non classée interdit l'entrée DECEPTION. Pas de doublon HAOS/HA ou Ollama NAS/workstation.

## Réutilisation des primitives existantes

- [custom-apps.yml](../../config/truenas/custom-apps.yml) : état de base et identités, ne pas réécrire à chaque switch. [restore-app-set.sh](../../scripts/truenas/restore-app-set.sh) utilise le graphe généré V2, vagues et checks ; adapter pour calculer arrêt en ordre inverse et démarrage en ordre direct. [restore-optional-apps.sh](../../scripts/truenas/restore-optional-apps.sh) possède les start/stop middleware et les holds par App.
- [reconcile-custom-apps.py](../../scripts/truenas/reconcile-custom-apps.py) peut redémarrer les Apps déclarées running ; [reconcile-night-window-cron.py](../../scripts/truenas/reconcile-night-window-cron.py) et cron RSS/ClamAV/backup/restore, reboot, mises à jour et automation doivent respecter le même verrou et profil actif. Risque : redémarrage automatique Vaultwarden ou service sensible pendant lab. Ne pas supprimer les protections existantes ; ajouter un garde commun fail closed, persistant après reboot, et audit de tous les acteurs avant apply. Aucun job de maintenance ne doit bloquer indéfiniment une transition ni être tué en plein traitement.
- API middleware app.query/start/stop via adaptateur testé sur version installée ; éviter arrêt Docker direct et mutation de config Apps hors middleware. Compose profiles utiles dans une seule App, pas frontière de sécurité ni gestion multi-App.
- Proposition : config/truenas/operational-profiles.yml (références d'entités V2 et groupes de capacités), planificateur scripts/truenas/plan-operational-profile.py sans réseau, contrat de preuves et tests. Ne pas créer de seconde nomenclature d'actifs ; utiliser entityRef/appId/dependsOn, enrichir catalogue seulement après validation du schéma. Projection runtime distincte (profile, expected_state, reason, timestamp, catalogRevision), non changement global operational-state/retired.

## Protection données et transitions

Inventorier toutes les copies : datasets personnels, corpus Bababou, Vaultwarden (base, fichiers, sauvegardes), secrets matérialisés sur disque, env et volumes de conteneurs, snapshots/clones/réplications, caches/indexes, bases partagées, logs/traces, swap et clés d'auto-unlock. Identifier encryptionroot, type de clé, key loaded, mountpoint, mounts/holders et exports. Prévoir racines ZFS chiffrées indépendantes à passphrase pour groupes sensibles (noms à décider après inventaire, aucun changement de dataset existant implicite). Les racines héritées se verrouillent avec le parent ; TrueNAS ne propose le verrouillage normal que pour les datasets chiffrés à passphrase. Une migration éventuelle exige capacité et restauration validées, clé de secours hors NAS, jamais de conversion irréversible implicite. Ne pas mettre les clés privées dans Git, logs, variables d'automatisation ou dans lab. Le dataset verrouillé ne protège pas de copies accessibles ni d'un hôte compromis qui attendrait le prochain unlock.

Transition : plan read-only (inventaire live + SHA catalogue + graphe + budgets + diff start/stop + shares + VM + tâches) -> approbation explicite liée au hash -> verrou transactionnel et persistance état TRANSITION -> empêcher réactivation automatique et vérifier jobs actifs -> fermer routes/tokens et accès réseau concernés -> arrêt gracieux consommateurs puis providers -> vérifier aucun conteneur/processus/montage/export résiduel, fermer SMB/NFS/iSCSI concernés -> verrouiller racines sensibles après vérification (pas de force-unmount automatique) -> tester refus LAN/WAN/host, absence secrets et datasets -> démarrer instrumentation/VM bénigne -> profil ACTIVE uniquement si toutes preuves passent. Si une étape échoue : FAILED_SAFE, ne pas démarrer lab, ne pas restaurer automatiquement secrets/réseau. À la sortie : arrêter VM, collecter/valider preuves, détruire instance jetable, vérifier intégrité hôte ; si anomalie, quarantaine et restauration depuis environnement de confiance avant déverrouillage. Sinon déverrouillage manuel, restauration exacte du set initial autorisé et routes/jobs après healthchecks ; pas de réveil global. Pas d'auto-unlock après reboot en DECEPTION/FAILED_SAFE ; test reboot et interruption entre étapes.

## Budget et observabilité

Mesurer mémoire disponible, ARC, RSS/cgroups, CPU/GPU, I/O, disque et pics par App, y compris dépendances PostgreSQL/Redis/ClickHouse partagées. Calculer union des dépendances sans compter deux fois. Pas de capacité inventée ; réserver marge OS/ZFS/VM et seuil d'abort après baseline. En DECEPTION bénin POC, 4–7 GiB pour 2 VM à la demande, hors overhead/inférence, conditionné au préflight NAS. Pas de nouvelle stack de logs permanente. Profil switch n'implique pas réduction ARC garantie. Gatus/Prometheus/FastAPI OWNER affichent planned/profile_inactive séparément de DOWN, CRASHED, DENIED et STALE ; conserver preuve et historique, aucun détail sensible public. Apprise alerte transition échouée.

## Premier incrément TP-02 — preview des waves V2 (04/12)

CODED, tests ajoutés ; réception NOT_RUN. Le fichier [operational-profiles.json](../../config/truenas/operational-profiles.json) porte uniquement les racines candidates par entityRef Backstage, sans duplication d'App IDs ni de relations. Le planificateur existant [plan-app-lifecycle-order.py](../../scripts/truenas/plan-app-lifecycle-order.py) joint identityBindings et le graphe operator-inventory V2, ferme les dépendances required des Apps entières, ordonne les waves et refuse racine non résolue, provider TrueNAS absent, état déclaré non active, cycle ou override. Les dépendances externes restent NOT_VERIFIED. Le profil MEDIA peut être bloqué par ses workloads planned/absents ; DECEPTION est explicitement bloqué. CORE n'est pas ajouté automatiquement aux autres profils : son union et les services critiques non-App restent à arbitrer après TP-01. Composition multi-profils ajoutée dans le deuxième incrément ci-dessous.

```bash
# Hors NAS : snapshot app.query privé, minimal (id/state), obtenu séparément.
python3 scripts/truenas/plan-app-lifecycle-order.py \
  --apps /path/to/private-apps.json --states __NONE__ \
  --profile devsecops --pretty

# Sur TrueNAS, lecture seule ; ne démarre aucune App.
sudo bash scripts/truenas/restore-app-set.sh --check --profile devsecops

# Prévisualisation séparée du manifeste de reboot existant.
sudo env NABLA_REBOOT_PROFILE_PREVIEW=devsecops \
  bash scripts/truenas/reboot-homelab.sh --check
```

Le résultat expose profile_preview (catalogRevision, operatorRevision, profileRevision, rootEntityRefs, rootApps, dependencyApps, externalDependenciesNotVerified, observedOutsideProfile, securityAccepted=false, resourceBudgetAccepted=false, applySupported=false). start_waves et stop_waves décrivent uniquement le set candidat, pas une transition réelle ; observedOutsideProfile n'est pas un ordre d'arrêt. Le bundle reboot embarque la politique. Les manifests historiques shutdown/resume et la restauration effective sont inchangés. Aucun état de profil actif n'est persisté, aucun verrou de sécurité n'est installé. --apply/--prepare/--resume avec option preview refusés. TP-03 et TP-06/07 restent des prérequis, y compris toutes les voies de redémarrage automatique. Ne pas traiter la preview comme un reçu de sécurité.

Tests : `python3 -m pytest -q tests/test_operational_profile_preview.py tests/test_truenas_lifecycle_ordering.py tests/test_restore_app_set_contract.py tests/test_homelab_reboot_contract.py`. Vérifier ensuite une capture privée réelle, dépendances manquantes, Apps natives et delta ressources. Interface FastAPI en lecture seule : [PR #487](https://github.com/AlbanAndrieu/fastapi-sample/pull/487).

## Deuxième incrément — composition et garde TP-03 (04/12)

CODED, réception NOT_RUN. Le planificateur accepte maintenant une liste séparée par virgules (par exemple `core,devsecops`). Les racines et dépendances sont dédupliquées ; aucune union implicite de CORE, aucun calcul de capacité ou d'autorisation d'exécution. DECEPTION est refusé seul ou combiné. Le résultat conserve `profile` pour compatibilité et ajoute `profiles` trié.

```bash
sudo bash scripts/truenas/restore-app-set.sh --check --profile core,devsecops
sudo bash scripts/truenas/restore-app-set.sh --check --profile core,smart-home-security,media
python3 scripts/truenas/operational_profile_state.py status
```

[Contrat d'état](../../scripts/truenas/operational_profile_state.py) : chemin canonique `/mnt/cpool/var/nabla/profiles/state.json`, fichier privé root 0600, schemaVersion 1, phase TRANSITION/ACTIVE/FAILED_SAFE, liste profiles non vide, planHash SHA-256 ; DECEPTION exclusif. L'absence d'état signifie LEGACY uniquement pendant ce rollout sans activation et sans marqueur d'enrôlement. Aucune commande d'activation n'existe ; le writer du [sixième incrément](#sixième-incrément--writer-transactionnel-et-couverture-des-déployeurs-2312) refuse ce chemin. Ne pas créer manuellement le fichier. Un fichier présent invalide ou un profil géré bloque les mutations historiques couvertes, même ACTIVE. Le troisième incrément vérifie un marqueur indépendant ; avant activation, qualifier sa persistance et vérifier la disponibilité et l'identité du pool/état ; ne pas déduire une frontière de sécurité de cette première garde.

[Garde commune](../../scripts/truenas/operational-profile-guard.sh) : verrou partagé non bloquant sous /run, tenu pendant les opérations historiques, y compris les appels imbriqués ; future transition exclusive via même verrou. Ce verrou ne sérialise pas entre eux tous les anciens acteurs et n'est pas une barrière contre root, middleware direct ou ancien bundle. Garde raccordée à restore-app-set, restore-optional-apps (cron night-window indirect), reboot normal, recovery reboot, reconcile-reboot-resume, reconcile-custom-apps et scan ClamAV. Bundle inclut les deux helpers. Le troisième incrément étend la couverture à des chemins RSS, sauvegardes et déploiement ; l'audit exhaustif (auto-restart middleware/Docker, VM, restaurations externes, scripts anciens) reste ouvert. Tant que couverture exhaustive, transitions atomiques, verrou exclusif, preuve de stockage et gates TP-06/07 ne sont pas reçus, interdiction d'activer DECEPTION ou tout autre profil géré.

Tests ajoutés : `python3 -m pytest -q tests/test_operational_profile_state.py tests/test_operational_profile_preview.py tests/test_truenas_lifecycle_ordering.py tests/test_homelab_reboot_contract.py tests/test_restore_app_set_contract.py`. Historique #495 : CodeQL, Production Security, CTEM offline et Entra réussis sur un HEAD précédent ; Pre-commit avait signalé biome-check. Ne pas réutiliser cette CI comme preuve sur master courant.


## Troisième incrément — réconciliation et garde DECEPTION (04/12)

Base inspectée : `0eff77873911f8326acfe7a084178386ccbe6f5e` ; [journal opérateur 04/12](2026-12-04-roadmap-loop-state.md) et [portefeuille](../roadmap-portfolio.md) font foi pour les observations datées. Inventaire V2 déclaré sur cette base : `schemaVersion=2`, catalogRevision `sha256:de6ffa21e8df22ddffba195c738fd01ed1d443b19cc177cd87dd0a49a607a0d3`, operatorRevision `sha256:9551ed15b6a7dd85365474f3c7d59df1d6694d5a920d3aa91afe0591ea57baf0`. 185 nœuds, 145 liaisons d'identité, 145 services et 385 relations ; 98 active (défaut inclus), 32 planned, 15 disabled. Pas de nouvelle projection ni de compteur live dérivé de ces déclarations.

- TP-01/05 : #498/#501 ont aligné les états déclarés code, mongo, HA et Ollama ; graphe IA vers GPU workstation, HAOS hors du planificateur Apps. Sentry arrêté volontairement selon journal, mais déclaré active : préserver cette dérive intentionnelle, ne pas déduire une autorisation de start d'une preview. `mcpentra` est planned, pas DEPLOYED. Recette HAOS, alarme/DNS, ressources et jointure NetBox restent ouvertes.
- TP-03 : le marqueur de refus indépendant `/etc/nabla-operational-profile-enrolled` (toute présence, y compris symlink cassé) empêche le retour LEGACY si le fichier d'état est perdu. État/lock root:root 0600, fichier régulier à lien unique, lecture bornée, refus FIFO et clés JSON dupliquées. Aucune écriture d'enrôlement, transition ou activation ; absence simultanée du marqueur et de l'état reste LEGACY en phase pré-enrôlement. **La perte du marqueur lors d'un rollback de boot environment ou d'une réinstallation reste un blocage** : qualifier le stockage du marqueur indépendamment de cpool, la vérification d'intégrité et l'ordre d'écriture avant tout passage au mode géré.
- TP-03 : garde étendue à `update-fastapi-sample.sh` (appel cron), `app-ops.sh --apply`, `rollout-pending-apps.sh --apply`, mutations FreshRSS et aux quatre noms canoniques de tâches root RSS/backup via `cron-notify.sh`. Le refus du cron survient avant exécution, écriture de journal ou lecture du secret de notification. Vérifier les commandes et utilisateurs réellement installés (ancien cron/bundle ou appel direct contournent encore ces guards).
- Test ciblé : `python3 -m unittest -v tests.test_deception_guard_contract` (14 tests passés dans un sandbox hors réseau, montage source lecture seule, fixtures temporaires et identité root mappée) ; syntaxe Bash/Python et diff vérifiés. L2/L3 et TrueNAS NOT_RUN ; pytest/mise indisponibles ici.

Les contrôles suivants restent des **portes cumulatives** : [matrice de sécurité DECEPTION](../security/deception-lab.md#matrice-de-réception-sécurité--0412). Ne pas installer le marqueur à la main. Aucun changement de réseau, secret, VM ou dataset. `deception` reste bloqué dans le planificateur ; aucune dérogation par flag, ni déploiement implicite.


## Quatrième incrément — inventaire des crons et delta de profil (05/12)

Base PR #503 : `f4ecb945`. Deux sorties JSON privées, hors ligne et sans pouvoir d'exécution :

- `profile_preview.delta` (schemaVersion 1) compare l'ensemble candidat fermé par le graphe à une capture App id/state. `keptRunning`, `stoppedTargetReview`, `targetStateReview`, `runningOutsideTargetReview`, `outsideStateReview`, `outsideStopped`, `unmappedObservedApps`, `nonActiveCatalogRunning`. Aucun arrêt ni démarrage proposé automatiquement ; STOPPED dans le profil cible inclut les arrêts volontairement décidés (Sentry, etc.). Les états absents/inconnus restent UNKNOWN ; les IDs invalides ou dupliqués refusent la preview. `snapshotRevision` identifie uniquement la projection normalisée id/state (ordre indépendant), pas une preuve d'authenticité ou de fraîcheur. `currentProfileVerified=false`, `snapshotState=UNVERIFIED`, `applySupported=false`. Les waves historiques, dépendances et manifests reboot restent inchangés.
- [Audit cron](../../scripts/truenas/audit-operational-profile-crons.py) : réutilise les specs des réconciliateurs existants (OWNED, borrowed, refresh Apprise optionnel), sans catalogue parallèle. 17 contrats déclarés : 10 avec garde précoce dans le code, 1 garde de sécurité thermique à préserver, 6 nécessitant une revue. Compare utilisateur, commande, schedule, stdout/stderr exacts ; enabled vient exclusivement de la capture. Refus des IDs invalides/dupliqués, clés JSON dupliquées et snapshots trop grands. `MATCH`, `DRIFT`, `DUPLICATE`, `ABSENT_FROM_SNAPSHOT` distinguent conformité et absence ; les crons inconnus restent identifiés par ID numérique + enabled uniquement. Aucune commande, valeur de secret, utilisateur ou description inconnue n'est exportée. `contractRevision` est une empreinte des contrats déclarés, pas du runtime ; `runtimeVerified=false`, `activationAllowed=false`, observation non authentifiée. Aucune requête middleware dans l'auditeur.
- Garde `cron-notify.sh` étendue en amont à night-window start/stop, ClamAV full/exposed, prune Docker et collecte DefectDojo (en plus de RSS et sauvegardes). Elle refuse avant travail et lecture du secret de notification. Ne pas neutraliser le garde de température ; traiter les SMART long tests, cron horaire non-root, refresh Apprise et alertes de sécurité dans la revue de continuité. Les réconciliateurs, timers OS, vieux bundles, appels direct middleware/Docker, HAOS/Talos autostart, réplication/restauration et DISARM restent des surfaces distinctes.

Sur TrueNAS autorisé seulement, capture locale privée et éphémère, sans imprimer le JSON brut :

```bash
umask 077
snapshot=$(mktemp)
trap 'rm -f -- "$snapshot"' EXIT
sudo midclt call cronjob.query >"$snapshot" &&
  python3 scripts/truenas/audit-operational-profile-crons.py --cron-json "$snapshot"
```

Ne pas transmettre le snapshot brut à FastAPI, Git, Slack ou Cloud. **Frontière inter-dépôts :** TrueNAS/`nabla-compose` garde l'exécution, le graphe et l'audit ; FastAPI Sample OWNER consommera uniquement les projections minimales versionnées via un collecteur privé de confiance avec provenance, horodatage/fraîcheur, révisions et accès OWNER/no-store. Aucune lecture des fichiers root, socket Docker ou API middleware depuis FastAPI, aucun endpoint apply ; ne pas assimiler un rapport offline à un état actif ou à une attestation d'isolation. La roadmap FastAPI #487 est fusionnée ; ne pas modifier les PR pilote GPU pour ce chantier.

Tests ciblés : `python3 -m unittest -v tests.test_deception_guard_contract tests.test_operational_profile_cron_review tests.test_operational_profile_delta` — 26 tests réussis dans sandbox sans réseau (incluant parité de chaque contrat cron avec le wrapper et refus planner DECEPTION). Les 11 tests unittest historiques de lifecycle ordering passent également. Suites pytest / L2 / L3 et runtime NOT_RUN, dépendances indisponibles. TP-01/02/03 restent PARTIAL : comparaison d'inventaire et delta CODED/TESTED offline, pas de transaction, limite de ressources, plan de rollback accepté ou preuve d'isolation.

## Cinquième incrément — remise à l’agent connecté (05/12)

**TESTED hors ligne, activation toujours BLOCKED.** Les CLI de redéploiement d'Apps impactées, démarrage/arrêt Talos, création/démarrage/park HAOS, réconciliation des crons communs et inscription night-window/Apprise, inscription/activation PostgreSQL et DefectDojo tiennent maintenant le verrou partagé avant mutation. Les modes `--check` restent inchangés ; `--disable` des deux crons à approbation reste une voie manuelle d'arrêt, pas une autorisation de transition. ARM d'urgence non modifié, DISARM toujours à encadrer. Les tests simulent refus avant opération ; ils ne prouvent pas que le bundle est installé. Un cron déjà en cours, une VM autostart, un processus hors wrapper ou un autre client middleware ne participent pas forcément au verrou.

Nouvel [audit autostart](../../scripts/truenas/audit-operational-profile-autostart.py) : deux projections privées (VM id/state/autostart, conteneur id/state/restartPolicy), sans identités réseau, nom, montages, image, env ou secrets. Identifiants uniques, enums normalisés, tailles bornées, fichier régulier privé ; policy inconnue et toute policy différente de `no` nécessitent une revue. Une VM `STOPPED` avec autostart=true reste un acteur. Empreinte déterministe de la projection, aucun verdict d'isolement ni inférence de fraîcheur/complétude. `activationAllowed=false`, `runtimeVerified=false` même avec inventaire vide.

### Recette initiale exclusivement read-only (workstation autorisée)

1. Vérifier PR #503, SHA réellement testé et SHA/boot environment installé. Examiner les différences ; `mise run agent-context`, gates L2/L3 sur le HEAD exact. Ne pas installer le marqueur ni écrire l'état. Observer d'abord FastAPI Sample sur TrueNAS (`scripts/truenas/read-sample-observer.sh` avec privilèges approuvés), puis `/sickz` Cloud indépendamment ; `DENIED/STALE/NOT_RUN` ≠ DOWN. Aucun redémarrage, renouvellement automatique ou réveil global.
2. Sur TrueNAS, agent local autorisé, préparer les projections suivantes. Une commande échouée, un changement concurrent, un inventaire partiel ou une version de middleware non compatible invalide le relevé. Conserver les preuves dans un dossier privé hors Git et supprimer les captures brutes après revue ; joindre uniquement un résumé expurgé au rapport opérateur.

```bash
# Bash, depuis le checkout revu sur TrueNAS, sans set -x.
set -euo pipefail
umask 077
proof=$(mktemp -d)
trap 'rm -rf -- "$proof"' EXIT
# Date UTC, SHA de code et boot environment doivent être consignés séparément.
git rev-parse HEAD >"$proof/source-sha"
date -u +%FT%TZ >"$proof/captured-start"
sudo timeout 30s midclt call app.query | jq -e 'map({id,state})' >"$proof/apps.json"
sudo timeout 30s midclt call cronjob.query >"$proof/crons.json"
sudo timeout 30s midclt call vm.query | jq -e 'map({id,autostart,state:.status.state})' >"$proof/vms.json"
sudo timeout 30s docker ps -aq --no-trunc >"$proof/container-ids"
mapfile -t ids <"$proof/container-ids"
if (( ${#ids[@]} > 4096 )); then exit 2; fi
for id in "${ids[@]}"; do [[ $id =~ ^[0-9a-f]{64}$ ]] || exit 2; done
if (( ${#ids[@]} == 0 )); then
  printf '[]\n' >"$proof/containers.json"
else
  sudo timeout 60s docker inspect --type container \
    --format '{"id":{{json .Id}},"state":{{json .State.Status}},"restartPolicy":{{json .HostConfig.RestartPolicy.Name}}}' \
    "${ids[@]}" | jq -s . >"$proof/containers.json"
fi
date -u +%FT%TZ >"$proof/captured-end"
python3 scripts/truenas/audit-operational-profile-crons.py --cron-json "$proof/crons.json" >"$proof/cron-review.json"
python3 scripts/truenas/audit-operational-profile-autostart.py \
  --vm-json "$proof/vms.json" --containers-json "$proof/containers.json" >"$proof/autostart-review.json"
python3 scripts/truenas/plan-app-lifecycle-order.py \
  --apps "$proof/apps.json" --states __NONE__ --profile core,devsecops --pretty >"$proof/preview.json"
# Examiner uniquement les projections; ne pas transmettre les captures brutes.
```

3. Compléter l'inventaire des **acteurs indépendants** : jobs middleware actifs et programmés, autres instances VM/containers (selon version TrueNAS), réplication/cloud sync/scrub/restauration, OS timers et crontabs (dont non-root), Doco-CD, scripts de convergence/boot/rollback, accès API/SSH/Docker et tokens associés ; confirmer par empreintes que les scripts appelés sont ceux du HEAD revu. Lier chaque acteur à propriétaire, périmètre, version, état observé, contrôle de blocage/exception et preuve de préservation des fonctions critiques. Une exception non classée reste un blocage. Ne pas mettre hors service le garde thermique, les alarmes, HAOS/radios, DNS, stockage et accès hors bande.
4. **Avant tout pilote** : inventaire exhaustif ZFS des datasets/zvols/racines de chiffrement, état des clés (jamais les valeurs), mounts/holders, SMB/NFS/iSCSI, snapshots/clones/réplication, caches et toutes copies de données/secrets ; sauvegarde restaurée depuis environnement indépendant. Mesurer RAM disponible/ARC, pics CPU/cgroups/disque/I/O/GPU et dépendances externes. Le profil MEDIA est encore refusé sur l'inventaire synthétique déclaratif (`jellyfin`, `lidarr`, `media-acquisition` non actifs) : revue opérateur, pas de réactivation implicite. Ne pas modifier le catalogue pour faire passer une preview.
5. TP-03/07 : écrire et tester le **futur** orchestrateur transactionnel (état atomique, verrou exclusif, marqueur/pool vérifiés, hash du plan approuvé, DISARM indépendant, interruption et reboot) sur fixture et cible non sensible ; prouver que perte d'état/pool, rollback du boot environment et acteur concurrent ne restaurent pas d'accès. Le writer testé sur fixture (23/12) refuse les chemins canoniques et aucun apply de profil n'est livré ; ne jamais contourner le refus. Si la persistance du marqueur ne peut pas être démontrée, ne pas enrôler.
6. HP-02/HP-10 : seulement sur segment de test avec fixtures bénignes, preuve négative indépendante IPv4/IPv6, LAN/WAN/host/management, DNS et UDP, proxy sans upstream, pas de réutilisation d'identités ou montages/hyperviseur non fiables ; journal de capteur de confiance, arrêt indépendant, absence de flux/processus résiduels et restauration contrôlée. Pour les vrais échantillons malveillants : hôte physiquement dédié, hors NAS et poste contenant les données privées. Aucun test destructif ni activité externe.

**Critère de clôture :** dossier privé par gate TP/HP, SHA de code et d'installation, site/vantage, début/fin UTC, commande de lecture/fixture, résultat et limite ; joindre un résumé sans secrets et pointer la preuve privée. `NOT_RUN`, `DENIED`, `STALE`, résultat incertain ou écart non traité bloquent le gate. Après toutes les preuves seulement, solliciter une décision opérateur sur la recette d'activation ; aucune activation de DECEPTION dans cette PR.

**Contrat FastAPI :** `profile_preview.schemaVersion=1` ; module DTO de lecture dans le dépôt `fastapi-sample` (branche `feat/operational-profile-preview-20261205`), validation stricte des révisions attendues séparément, groupes et waves, projection sans provenance ou profil courant inventés. Le collecteur authentifié, ses bornes d'entrée/horodatage, route OWNER/no-store sans Cloud et UI restent conditionnés par recette dédiée. Pas de nouveau socket, montage root, HTTP public ni route de mutation.

Validation locale : 75 tests unittest ciblés Compose (gardes, delta, cron/autostart, lifecycle, Talos/cron) réussis en sandbox sans réseau ; le DTO FastAPI a 5 tests unitaires dédiés. Jointure synthétique depuis V2 déclaré, sans `app.query` live : CORE, DEVSECOPS, PRIVATE_AI, SMART_HOME_SECURITY, MAINTENANCE, ECO_NIGHT et CORE+DEVSECOPS valides en lecture seule ; MEDIA/DECEPTION refusés. Pytest complet, L2/L3, navigateur et runtime NOT_RUN.

## Sixième incrément — writer transactionnel et couverture des déployeurs (23/12)

**CODED / TESTED hors ligne ; DEPLOYED et ACCEPTED `NOT_RUN` ; DECEPTION BLOCKED.**

- **Couverture :** `truenas_job_compact` prend la garde avant chaque job. Les déployeurs qui passent par `scripts/lib/truenas.sh` sont donc refusés en mode géré, alors qu'ils ne l'étaient pas. Les reprises Sentry, Pyroscope et Docker fantôme, la politique des VM Talos, le redéploiement de masse, le redémarrage par vagues du catalogue V2 (`restart-catalog-v2-apps.py`), la capture Scrutiny, le changement de pool Docker et la relance de Docker après reboot prennent la garde directement. Les modes `--check` sont inchangés.
- **Inventaire :** `tests/test_operational_profile_actor_inventory.py` échoue si un script de `scripts/truenas` ou `scripts/lib` peut démarrer une charge sans garde ni exception motivée. Les quatre exceptions `OPEN` sont closes depuis le 24/12 : `kill-switch.py` prend la garde pour DISARM et jamais pour ARM ; `prepare-talos-factory-worker.py --apply`, `migrate-homeassistant-openwebui-names.sh --apply` et `apisix.sh up` la prennent avant leur première mutation, donc en root depuis le checkout canonique. La détection est textuelle : elle ne voit ni les acteurs hors dépôt, ni la version installée.
- **Writer :** [operational_profile_transition.py](../../scripts/truenas/operational_profile_transition.py), bibliothèque sans CLI qui refuse les chemins canoniques. Ordre : verrou exclusif, contrôle du pool, marqueur, `TRANSITION`, travail, `ACTIVE`. Un échec donne `FAILED_SAFE`, sans sortie prévue ici.
- **Preuves sur fixture :** SIGKILL avant chacune des neuf opérations durables, acteur concurrent, pool non monté, perte de l'état ou du marqueur. Dans chaque cas, un hôte enrôlé reste en refus.
- **Limites :** perdre à la fois l'état et le marqueur ramène à `LEGACY` (test explicite). La persistance de `/etc` à travers les boot environments, le comportement sur ZFS et le reboot réel restent à recevoir sur le NAS.

Recette à jouer quand l'accès TrueNAS revient, depuis le checkout canonique au SHA fusionné, sans créer d'état ni de marqueur :

```bash
sudo python3 scripts/truenas/operational_profile_state.py status   # attendu : phase LEGACY
sudo flock -x /run/nabla-operational-profile.lock \
  bash -c 'source scripts/lib/truenas.sh; truenas_profile_guard'; echo "rc=$?"   # attendu : 2
sudo python3 scripts/truenas/operational_profile_state.py run -- true; echo "rc=$?"   # attendu : 0
sudo flock -x /run/nabla-operational-profile.lock \
  python3 scripts/truenas/operational_profile_state.py run -- true; echo "rc=$?"   # attendu : 2
```

## Référence historique TP (H10/H11, H04 pour sécurité)

Les résidus DECEPTION TP-01 à TP-04, TP-06/07 et exclusivité TP-05 sont suivis dans [OpenSpec — complete-deception-profile](../../openspec/changes/complete-deception-profile/tasks.md). Les lignes datées ci-dessous conservent les preuves et IDs historiques ; ne pas les réimplémenter comme une seconde file. TP-08 projection FastAPI et TP-09 étude hôte dédié restent distincts. Aucune levée du blocage sans réception.

| ID | Priorité locale | Livrable / gate | État |
| --- | --- | --- | --- |
| TP-01 | P0 | Inventaire read-only Apps/VM/jobs/shares/datasets/encryption et coûts, mapping V2 ; inventaire déclaré réconcilié, audits cron/autostart offline TESTED, preuves runtime exhaustives ouvertes | PARTIAL |
| TP-02 | P0 | Planificateur offline profil + fermeture transitive : preview CODED ; composition et delta observation/cible TESTED offline ; budgets et recette restent ouverts | PARTIAL |
| TP-03 | P0 | Contrat état et garde des principaux mutateurs CODED ; marqueur de refus, garde précoce de 10 contrats cron, 8 CLI Python et tests de refus/contention offline ajoutés ; 23/12 : writer atomique sous verrou exclusif TESTED sur fixture, déployeurs et reprises raccordés, inventaire des scripts mutateurs contrôlé en CI ; exceptions OPEN, acteurs hors dépôt, persistance du marqueur et recette reboot restent ouverts | PARTIAL |
| TP-04 | P1 | Pilote non sensible ECO ↔ DEVSECOPS, arrêt gracieux et rollback exact ; aucun arrêt critique | PLANNED |
| TP-05 | P1 | PRIVATE_AI, SMART_HOME_SECURITY, MEDIA, MAINTENANCE et politiques d'accès ; previews IA/smart-home corrigées (#501), preuves HAOS et corpus ouvertes | PARTIAL |
| TP-06 | P0 | Threat model et matrice des preuves DECEPTION ; audit copies/keys, racines chiffrées indépendantes et restauration NOT_RUN | PARTIAL |
| TP-07 | P0 | Tests de refus offline TESTED ; recette négative sur cible, reboot/kill switch, approbation opérateur NOT_RUN | PARTIAL |
| TP-08 | P1 | Dashboard OWNER : profil, plan, ressources, raisons d'arrêt, journal privé et alertes ; DTO de preview CODED/TESTED offline, collecteur/API/UI/recette NOT_RUN | PARTIAL |
| TP-09 | P2 | Étude hôte dédié / pool lab physiquement séparé pour analyse malware réelle | PLANNED |

Tests offline : dépendance manquante/cycle, App inconnue, doublons, conflit DECEPTION+PRIVATE_AI, budget dépassé, job HELD, crash entre étapes, cron/reconcile refusés, fuite de secret ou dataset monté, rollback exact et reboot en FAILED_SAFE. Pas de déploiement avant réception des gates ; HP-02/HP-10 restent prerequisites de l'environnement lab.

Sources : [TrueNAS 26 chiffrement](https://www.truenas.com/docs/scale/26/datasets/encryption/encryption/), [TrueNAS 26 accès NAS depuis VM](https://www.truenas.com/docs/scale/26/network/containernasbridge/), [Docker Compose profiles](https://docs.docker.com/compose/how-tos/profiles/).
