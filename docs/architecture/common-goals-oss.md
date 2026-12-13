# Buts communs du code et briques open source (12/12/2026)

Complète [la mutualisation CTEM](../security/oss-reuse-ctem.md) (I/O de
preuves privées, HTTP authentifié, NetBox, Ansible, télémétrie, Backstage,
DefectDojo, scanners) sans la répéter. Source : inventaire des duplications
sous `scripts/`, `tests/` et `.github/workflows/` (comptes approximatifs, par
motif).

**Contrainte qui décide de tout :** une partie des scripts s'exécute sur
TrueNAS avec le Python de l'hôte (3.13), en root ou par stdin
(`ssh truenas python3 - < script`). Aucun `pip`/`apt` sur l'hôte : ces
scripts restent **stdlib seule** et ne peuvent pas importer le dépôt. Une
bibliothèque tierce n'est retenue que pour le code exécuté via `uv`
(workstation, CI).

Critère d'adoption : projet libre, maintenu et massivement utilisé
(bibliothèque standard Python, PyPA/PSF, CNCF, ou dépendance déjà présente
dans `uv.lock`). Pas de nouvelle dépendance pour quelques lignes.

| # | But commun | Duplications observées | Brique open source | Décision |
| --- | --- | --- | --- | --- |
| 1 | Lire une valeur `.env` comme Docker Compose | 6 copies identiques de `dotenv_value` + 4 variantes | [python-dotenv](https://github.com/theskumar/python-dotenv) (BSD-3) ; référence : [compose-go](https://github.com/compose-spec/compose-go) | **Garder les copies** : scripts lancés par stdin sur TrueNAS, copies verrouillées par `tests/test_audit_dotenv_quoting.py`. python-dotenv interprète échappements et expansions, alors que la règle locale échoue fermé dès qu'une ligne est ambiguë : pas de remplacement à l'identique. |
| 2 | Lancer une commande avec délai et sortie bornée | ~52 enveloppes `run`/`command`, ~100 appelants directs | `subprocess` (stdlib) | Module existant `scripts/lib/bounded_subprocess.py`. Migrer au fil des modifications, pas en masse. |
| 3 | Journal Bash `log`/`fail`/`warn` | 63 définitions dans 36 fichiers, dont 26 sans `common.sh` | Bash + `scripts/lib/common.sh` | Sourcer `common.sh` quand un script est modifié. Aucun framework de log externe. |
| 4 | Valider une structure JSON/YAML | 25 fichiers `require`/`_require`, ≥7 `*.schema.json` déjà présents | [jsonschema](https://github.com/python-jsonschema/jsonschema) (MIT, déjà dans `uv.lock`) | jsonschema pour les contrats exécutés via `uv` (schémas existants) ; garder les gardes stdlib dans les scripts TrueNAS. |
| 5 | Réessayer ou attendre qu'un service réponde | 5 boucles `for attempt`, ~21 `time.sleep`, 8 boucles Bash | Python : boucle stdlib ; Bash : `scripts/lib/probe.sh` | Pas de tenacity (nouvelle dépendance, inutilisable sur l'hôte). Les attentes récurrentes relèvent de [Gatus](https://github.com/TwiN/gatus) et du [blackbox exporter](https://github.com/prometheus/blackbox_exporter) déjà déployés, pas de scripts. |
| 6 | Charger YAML/JSON | ~20 `load_yaml`/`read_json` locaux, 29 imports directs de yaml | [PyYAML](https://github.com/yaml/pyyaml) (MIT, déjà présent), `json` (stdlib) | Appeler `yaml.safe_load`/`json.load` directement ; ne pas ajouter de nouvel utilitaire maison. |
| 7 | Sonde TCP/HTTP ponctuelle | 5 `socket.create_connection`, 9 Bash `curl %{http_code}` | `scripts/lib/probe.sh`, `scripts/lib/http_diagnostics.py` | Réutiliser les deux modules existants ; les contrôles permanents vont dans Gatus. |
| 8 | Verdict PASS/FAIL/NOT_RUN et rendu | ≥11 classifieurs | — (logique métier) | Pas d'outil générique adapté ; garder `probe_verdict` et `common.sh`. |
| 9 | Lire une date ISO 8601 et sa fraîcheur | 20 `fromisoformat(x.replace("Z", "+00:00"))` | `datetime.fromisoformat` (stdlib ≥ 3.11 lit `Z`) | **Fait** : contournement supprimé dans 14 fichiers (4 laissés à #581). `TypeError` désormais traité dans `pull-ctem-mail-artifact.py`. |
| 10 | Verrou d'instance unique | ~16 fichiers, `flock` Bash et `fcntl` Python | [util-linux flock](https://github.com/util-linux/util-linux) ; `fcntl` (stdlib) | Garder ; pas de [filelock](https://github.com/tox-dev/filelock) tant que l'hôte ne peut pas l'importer. |
| 11 | Envoyer une notification | Alertmanager, Sample, cron, FreshRSS, ntopng | [Apprise](https://github.com/caronc/apprise) (BSD-2, déployé) | **Contrat H05** : `config/monitoring/notification-senders.yml` + `tests/test_notification_senders_contract.py`. Seul chemin d'alerte : Alertmanager → Apprise ; ntopng est une exception déclarée. |

## Plateforme et cycle de vie (reprend l'ADR 0005)

Règle du propriétaire : licence OSI uniquement. Les licences
source-available (BSL, SSPL, Elastic) sont exclues par défaut, même pour un
projet populaire. Décision du 13/12 : abandon de la cible HashiCorp Vault
sur Talos au profit d'ESO ; l'exception BSL du 12/12 est retirée pour ce lot. Rien n'est installé par ce document : chaque adoption a sa PR,
avec `check` puis `apply` et un retour arrière.

| But commun | Code du dépôt | Brique open source | Décision |
| --- | --- | --- | --- |
| Serveur de secrets Kubernetes | Ancien candidat Vault (non installé) | Aucun nouveau serveur retenu | **Vault et OpenBao hors cible** ; conserver le coffre existant. ESO synchronise, ne stocke pas comme Vault et ne fournit pas de PKI. |
| Distribution des secrets | Vaultwarden, bw-session et fichiers privés | [External Secrets Operator](https://github.com/external-secrets/external-secrets) (CNCF) | **ESO sur Talos** après H10. Source applicative compatible à vérifier ; Vaultwarden reste opérateur/bootstrap. Pas de bw serve non authentifié ni de nouveau coffre. |
| Livraison Kubernetes | ~32 fichiers `kubectl`/`talosctl`, Helm | [Argo CD](https://github.com/argoproj/argo-cd) (CNCF graduated) | Adopter sur la trajectoire Kubara (décision en attente). Le bootstrap `talosctl` reste scripté : Omni (Sidero) est sous BSL ; Talos et talosctl sont en MPL-2.0. |
| Politiques et contrats | ~32 `audit-*`, ~41 `check-*`, pytest | Checkov, check-jsonschema, pre-commit ; [Conftest](https://github.com/open-policy-agent/conftest) | Garder. Conftest/OPA seulement si les audits deviennent de nombreuses règles déclaratives. |
| Catalogue et configurations générées | `generate-*`, `scripts/nabla_ops` | Backstage (CNCF) | Garder : aucun projet adopté ne génère les moniteurs Gatus/Kuma depuis un catalogue. |
| Sauvegardes et restauration | `pg_dump`, snapshots ZFS, exercices de restauration | Réplication ZFS native, restic | Garder ; Borg et Velero feraient doublon. |
| État des Apps TrueNAS | 8 variantes d'`app_state()` | `midclt` (TrueNAS) | Les sentinelles diffèrent (`ABSENT`, `MISSING`, `UNKNOWN`) et les scripts de reboot en dépendent : migrer **famille par famille**, avec leurs tests, vers `truenas_app_state`. |

## Cible H16 — ESO et identités

- External Secrets Operator (ESO) synchronise des secrets depuis un
  fournisseur externe vers les Secrets Kubernetes. Il ne remplace pas
  les fonctions de coffre, PKI ou secrets dynamiques de Vault.
- Vaultwarden reste le coffre opérateur/bootstrap. Le provider Bitwarden
  Secrets Manager exige un SDK serveur distinct et n'est pas le Password
  Manager Vaultwarden. Ne pas supposer la compatibilité. Étudier une
  source existante et authentifiée (sans nouveau coffre), valider un
  SecretStore namespaced ; aucun service bw serve sans authentification.
- Keycloak realm nabla reste l'IdP OIDC des opérateurs ; les workloads
  gardent ServiceAccounts et RBAC Kubernetes, pas de dépendance circulaire.
- Après H10 : chart officiel épinglé, budget mesuré, PSA Restricted,
  RBAC minimum, NetworkPolicy deny-all avec egress API/CA/backend autorisés,
  TLS vérifié, rotation/absence backend, refus inter-namespace et restauration.
  Pas de ClusterSecretStore global, pas de valeurs sensibles dans Git ;
  encryption at rest et audit à vérifier. Pas de déploiement avant recette.
- Références : [ESO](https://external-secrets.io/latest/),
  [Bitwarden](https://external-secrets.io/latest/examples/bitwarden/),
  [Secrets Manager](https://external-secrets.io/latest/provider/bitwarden-secrets-manager/).
  DEPLOYED/ACCEPTED NOT_RUN. Voir [outils Talos](../kubernetes-platform-tools.md).

## Prochaines étapes, sans nouvelle dépendance

- Converger l'exception ntopng vers Apprise après recette des doublons avec
  les règles Loki/Suricata (`NOT_RUN`).
- Migrer vers `bounded_subprocess` et `common.sh` uniquement les scripts que
  l'on modifie déjà (pas de réécriture en masse non testée au runtime).
- Évaluer jsonschema pour les validateurs `uv` qui disposent déjà d'un
  `*.schema.json`.
