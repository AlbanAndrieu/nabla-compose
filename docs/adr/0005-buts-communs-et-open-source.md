# ADR 0005 — Buts communs du code et projets open source adoptés

- Date : 2026-12-12
- Statut : **proposé**. Les lignes « garder » sont acceptées par défaut (réversibles, déjà testées). OpenBao, Argo CD et ESO attendent la décision du propriétaire. Rien n'est installé par cet ADR.
- Règle du propriétaire : n'utiliser que des projets sous licence OSI, adoptés par une large communauté. Les licences source-available (BSL, SSPL, Elastic) sont exclues.

## Contexte

`scripts/` compte 507 scripts et 92 600 lignes, dont 234 fichiers et 42 000 lignes sous `scripts/truenas/`. Les familles de noms les plus fréquentes sont `diagnose-*` (68), `check-*` (41), `audit-*` (32), `reconcile-*` (27), `bootstrap-*` (20) et `deploy-*` (19). 158 fichiers ont un mode `--apply`.

Deux contraintes justifient une partie du code maison :
- TrueNAS n'offre ni apt ni pip : on n'y dispose que de Python standard, bash et jq ;
- certains scripts sont envoyés par `ssh truenas 'sudo -n python3 -' < script` : ils doivent rester d'un seul fichier.

## Décision proposée par but commun

| But commun | Code du dépôt | Déjà en place (OSS adopté) | Proposition |
| --- | --- | --- | --- |
| État voulu, check puis apply | 158 `--apply`, 56 fichiers `midclt` | OpenTofu (Cloudflare), Ansible (`ansible-workstation`) | **Garder**. Ansible n'appellerait `midclt` que par le module `command`, dont le mode check est partiel, et aucun provider TrueNAS adopté n'existe. |
| Sondes et classification d'état | 68 `diagnose-*`, ~150 fichiers curl/urllib | Gatus, Uptime Kuma, Prometheus | **Garder**. Déplacer les sondes HTTP/TCP simples dans Gatus ; seul le classement `DENIED`/`UNVERIFIED` reste en script. |
| Distribution des secrets | 30 fichiers Vaultwarden | `bw-session` et fichiers 0600 | **Garder** sur TrueNAS. Côté Talos, External Secrets Operator (CNCF) le jour d'un besoin, avec `bw serve` derrière une NetworkPolicy. |
| Serveur de secrets Kubernetes prévu | `install-platform-tools.sh --apply vault` | — | **Remplacer HashiCorp Vault (BSL 1.1) par OpenBao** (MPL-2.0, OpenSSF) avant toute installation. |
| Politiques et contrats | 32 `audit-*`, 41 `check-*`, tests pytest | Checkov, check-jsonschema, pre-commit | **Garder**. Conftest/OPA seulement si les audits deviennent de nombreuses règles déclaratives. |
| Catalogue et configurations générées | `generate-*`, `scripts/nabla_ops` | Backstage (CNCF) | **Garder**. Aucun projet adopté ne génère les moniteurs Gatus/Kuma depuis un catalogue. |
| Sauvegardes et restauration | `pg_dump`, snapshots ZFS, exercices de restauration | Réplication ZFS native, restic | **Garder**. Borg et Velero feraient doublon. |
| Livraison Kubernetes | 32 fichiers `kubectl`/`talosctl` | Helm | **Adopter Argo CD** (CNCF graduated), déjà prévu par Kubara. Le bootstrap `talosctl` reste scripté (Omni est sous BSL). |
| Client HTTP Python | `scripts/lib/http_diagnostics.py` | Bibliothèque standard | **Ne rien ajouter**. requests et httpx exigent pip et cassent les scripts d'un seul fichier. |
| Alertes et notifications | Alertmanager vers Apprise | Alertmanager, Apprise | **Garder**. |

## Factorisation interne constatée

- **`dotenv_value`** est recopié à l'identique dans 6 scripts. C'est voulu : ces scripts passent par `python3 -`, et `tests/test_audit_dotenv_quoting.py` garantit que les copies restent identiques.
- **`app_state()`** a 8 variantes, dont les sentinelles diffèrent (`ABSENT`, `MISSING`, `UNKNOWN`). Les scripts de reboot s'appuient sur ces valeurs : on ne fusionne que famille par famille, avec leurs tests, vers `truenas_app_state`.
- **`ok`/`fail`/`warn`** sont redéfinis dans environ 20 scripts (observability, talos) alors que `scripts/lib/common.sh` les fournit. On migre famille par famille, après vérification des sorties attendues par les tests.

## Conséquences et retour arrière

Chaque adoption fait l'objet de sa propre PR, avec `check` puis `apply` et un retour arrière documenté. Le statut de cet ADR passe à `superseded` si une décision change.

Mesures : `find scripts -name '*.py' -o -name '*.sh'`, `grep -l -- --apply`, `grep -hoE '^def [a-z_]+'`. Licences, étoiles et versions relevées le 12/12/2026 :
- sur GitHub : [OpenBao](https://github.com/openbao/openbao), [Vault (LICENSE BSL)](https://github.com/hashicorp/vault/blob/main/LICENSE), [Argo CD](https://github.com/argoproj/argo-cd), [External Secrets](https://github.com/external-secrets/external-secrets), [Gatus](https://github.com/TwiN/gatus), [Conftest](https://github.com/open-policy-agent/conftest) ;
- maturités : [CNCF landscape](https://github.com/cncf/landscape/blob/master/landscape.yml).
