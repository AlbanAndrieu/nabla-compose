# Audit opérationnel homelab & Deception Lab — 2026-12-05

> Lecture seule, fail-closed. **Aucune** mutation : ni activation DECEPTION, ni
> pare-feu, ni redémarrage, ni changement de profil actif, ni merge, ni écriture
> sur `master`. Données brutes : [`inventory.json`](inventory.json).

## Provenance des preuves

| Élément | Vantage | Date | Commit de revue |
|---|---|---|---|
| États Apps / VMs / cron / réseaux / stockage | Hôte TrueNAS `172.17.0.24` via ControlMaster SSH YubiKey + `midclt` (lecture seule) | 2026-12-05 | master `9d6301c0` (post-fusion #503 `56473ad6`) |
| Previews de profils | `plan-app-lifecycle-order.py --states __NONE__ --profile <p>` sur snapshot `app.query` live | 2026-12-05 | #503 `56473ad6` |
| Checks garanties (socket/privileged/host-net/kill-switch) | Analyse statique des `apps/*/compose.yml` + `docker network`/`vm.query` | 2026-12-05 | #503 `56473ad6` |
| Tests L2 | `pytest` hors ligne (workstation) | 2026-12-05 | #503 `56473ad6` |

TrueNAS **27.0.0-RC.1**. Hôte MS-7D73, Ryzen 7 7700 (16 threads), 62 GiB RAM.

## 1. Inventaire réel (résumé)

- **Apps TrueNAS** : 103 — **65 RUNNING**, 38 STOPPED.
- **VMs** : `taloscp01` RUNNING (6 GiB, control-plane) ; `taloswk01`/`taloswk02`
  STOPPED (workers) ; `haos` RUNNING, autostart **on** (H19). Talos workers et
  autostart VM à **False** : le cluster n'est pas maintenu levé automatiquement.
- **Cron middleware** : 15 jobs (sync horaire, night-window start 01:00 Lun-Sam /
  stop 07:00, smart long hebdo, clamav, disk-temp `*/5`, prune hebdo,
  `fastapi-rss-publish` `17 1-6 * * 1-6`). 2 jobs désactivés (`OFF`).
- **Réseaux Docker** : 40 — segments dédiés `nabla-security`, `openclaw-devbox` +
  `openclaw-devbox-egress`, `secrets-backend`, `sample-observer`, `ix-honeypot`.
  **Aucun réseau `deception`/`honeynet`/`inetsim`** : le lab n'est pas déployé.
- **Ressources** : RAM 54,8/62 GiB utilisée, **dispo 8,6 GiB** ; **ARC ≈ 8,6 GiB**
  (réduit par l'overcommit mémoire — cf. risque ARC-starvation → flaps etcd).
- **Stockage** : `cpool` 10,9 To, 27 % alloué, FRAG 43 %, `ONLINE`, 7,87 To libres ;
  `boot-pool` 14 %, `ONLINE`.

## 2. Rapport d'écarts (déclaratif Git vs réel)

| Écart | Apps | Classement |
|---|---|---|
| **Déclaré actif (défaut) mais STOPPED, inattendu** | `dockhand`, `drawio`, `openhands` | à réconcilier : marquer `status: disabled` (reflète la réalité). `dockhand`/`openhands` portent un **socket Docker RW** → les laisser `disabled` est le choix sûr. |
| Running malgré déclaration `disabled`/`planned` | *(aucun)* | **PASS** — rien ne tourne qui ne devrait pas. |
| Night-window arrêtés de jour (attendu) | `bitcoind`, `clamav`, `domain-watchdog`, `paperless-ai`, `paperless-ngx`, `speedtest-tracker` | conforme (label `operational-schedule=night`). |
| Arrêts volontaires propriétaire (confirmés) | `sentry`, `sentry-clickhouse`, `code`, `mongo`, `graylog`, `ollama` | préservés — **ne pas redémarrer**. |

Observation : FreshRSS n'apparaît plus comme night (retrait du label le 05/12,
PR #507) — il est désormais 24/7 pour la chaîne RSS.

## 3. Matrice de validation des profils (preview read-only, snapshot live 05/12)

| Profil | Verdict | Détail / raison |
|---|---|---|
| CORE | ✅ RÉSOUT | 5 apps sélectionnées |
| DEVSECOPS | ✅ RÉSOUT | 8 apps |
| PRIVATE_AI | ✅ RÉSOUT | 11 apps |
| SMART_HOME_SECURITY | ✅ RÉSOUT | 5 apps |
| MAINTENANCE | ✅ RÉSOUT | 1 app |
| ECO_NIGHT | ✅ RÉSOUT | 3 apps |
| MEDIA | ⛔ REFUS (correct) | `profile root is absent or not mapped to an installed App: component:default/jellyfin` — root non installé |
| DECEPTION | ⛔ REFUS (correct, fail-closed) | `exclusive/blocked profile requires independent security gates` |

Les deux refus sont des **comportements conformes**, pas des régressions : MEDIA
exige Jellyfin (non installé) ; DECEPTION est exclusif/bloqué tant que les gates
TP-06/TP-07 ne sont pas réceptionnés. Aucun profil n'est **activé** (preview seule).

## 4. Matrice des garanties de sécurité — Deception Lab

**Verdict global : BLOCKED (fail-closed).** Le lab n'a **aucune empreinte runtime**
(ni réseau, ni VM, ni App deception) ; la majorité des garanties sont `NOT_RUN`
faute d'objet à tester. Toute garantie non démontrée **bloque** l'activation.

| # | Garantie (réf. HP) | Statut | Preuve expurgée | Recommandation |
|---|---|---|---|---|
| 1 | Isolation réseau IPv4/IPv6 (HP-02/10) | **NOT_RUN** | aucun segment deception ; rien à isoler | créer VM+segment dédiés avec politique hyperviseur deny-all avant tout test |
| 2 | Pas d'accès LAN/WAN/admin non autorisé (HP-02/10) | **NOT_RUN** | pas de lab ; 5 apps `network_mode: host` sont des outils réseau/IDS (ntopng, suricata, scanopy, traefik, npmplus), **aucun composant deception** | interdire host-net pour tout composant deception |
| 3 | Isolation stockage/sauvegardes | **NOT_RUN** | pas de dataset deception ; secrets hors dépôt (`/mnt/cpool/secrets/runtime`) | dataset chiffré dédié + pas de backup croisé |
| 4 | **Pas de montage socket Docker** | **FAIL (homelab)** | `dockhand` et `openhands` déclarent `/var/run/docker.sock` **RW** (les 2 **STOPPED**) ; `traefik`/`portracker` en `:ro` ; `docker-socket-proxy` légitime | passer au socket-proxy ou `:ro` ; marquer dockhand/openhands `disabled` ; **jamais** de socket dans un composant deception |
| 5 | Pas de conteneur privileged injustifié | ✅ **PASS** | aucun `privileged: true` (seul un commentaire l'interdit dans dsomm) | maintenir ; refuser en admission |
| 6 | Isolation identités/secrets/comptes de service | **UNKNOWN** | secrets en `/mnt/cpool/secrets/runtime/<svc>` (hors dépôt) ; réseaux `secrets-backend` séparés ; audit par-service non exhaustif | compte de service deception dédié, aucun secret partagé |
| 7 | Persistance des restrictions après reboot | **NOT_RUN** | pas de reboot de test ; pas de lab | rejouer les contrôles d'isolation après chaque reboot/MAJ VM |
| 8 | Mécanisme d'arrêt d'urgence | ✅ **PASS** | `kill-switch.py` présent, disarm gated **FIDO2/YubiKey** (PIN+touch), `check`/`plan` n'exécutent rien | étendre le kill-switch au périmètre deception |
| 9 | Journalisation / supervision | **PASS partiel / NOT_RUN (lab)** | Gatus, Prometheus, Grafana, Loki, pyroscope RUNNING ; **capteurs deception indépendants non déployés** | capteur indépendant + preuve de zéro paquet hors lab |
| 10 | Protection services familiaux/domotique/pro (HAOS, Flexom, pro) | **NOT_RUN** | HAOS VM RUNNING et isolée du planner App ; pas de lab pour menacer ces services aujourd'hui | prouver l'absence de route lab→HAOS/LAN avant activation |

## 5. Résultats L2 / L3 réellement exécutés

- **L2 (hors ligne, workstation)** : `pytest` profils/catalogue/deception/cron =
  **62 passed, 5 skipped** (root-gated) ; suite complète via le gate pre-push =
  **3695 passed, 2 skipped** (sur le commit FreshRSS). Les 2 tests app-ops
  approved-apply exigent root (garde de profil `EUID==0`) → `skipif` non-root.
- **L3 (runtime, lecture seule)** : `app.query` (103 Apps), `vm.query` (4 VMs),
  `cronjob.query` (15), `docker network ls` (40), `zpool list`, previews des
  8 profils. Aucune écriture.
- **NOT_RUN** : toutes les recettes deception runtime (isolation réseau, egress
  deny-all, kill-switch sur périmètre lab, persistance post-reboot) — le lab
  n'existe pas. L2/L3 intrusifs et activation = `NOT_RUN` par conception.

## 6. Architecture — séparation des responsabilités

- **nabla-compose** garde : orchestration, `operational-profiles.json`, le
  planner/preview `plan-app-lifecycle-order.py`, le garde `operational-profile-guard.sh`
  (verrou root), le kill-switch, et le futur mécanisme d'**application** des profils.
- **fastapi-sample** (#490) devrait porter : l'**observation** read-only de
  l'inventaire réel. Les collectes de cette passe (`app.query`, `vm.query`,
  `cronjob.query`, réseaux, zpool, ressources) sont de l'observation pure →
  candidates à un endpoint read-only `/'api/homelab/inventory'` dans l'observer,
  que nabla-compose consomme pour le **drift continu** (déclaratif vs réel) au
  lieu d'une collecte manuelle.

## 7. Roadmap restante & recommandations pour l'agent distant

**nabla-compose** (#503 fusionné ; suites dans la PR de cet audit) :
1. Réconcilier le drift : `status: disabled` pour `dockhand`, `drawio`,
   `openhands` (régénérer le catalogue).
2. Durcir G4 : socket-proxy/`:ro` pour `traefik`/`portracker` ; aucun socket RW.
3. TP-06/TP-07 restent **non réceptionnés** → DECEPTION reste exclusif/bloqué ;
   ne pas lever le fail-closed.
4. Ne pas lever l'arrêt volontaire de Sentry/code/mongo/graylog/ollama.

**fastapi-sample (#490)** :
5. Exposer un endpoint read-only d'inventaire réel (Apps/VMs/cron/réseaux/ressources)
   pour alimenter le drift, sans aucune capacité de mutation.
6. Comparer en continu l'inventaire observé au déclaratif catalogue ; publier les
   écarts comme signaux (pas d'action).

**Garanties avant toute activation DECEPTION (fail-closed)** : chaque ligne
`NOT_RUN`/`UNKNOWN`/`FAIL` de la §4 doit passer `PASS` avec preuve indépendante
avant même une demande d'activation. Statut actuel : **non éligible**.
