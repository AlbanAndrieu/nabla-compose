# Cloudflare — OpenTofu (Tunnel, DNS, Access)

**État : import-first, rien n'est appliqué.** Premier changement porté :
renommer le hostname public `sample.albandrieu.com` en
`fastapi-sample.albandrieu.com`. Le routeur Traefik privé historique `sample.int.albandrieu.com` est retiré du Compose FastAPI (21/11/2026). L'App TrueNAS `sample` et son port LAN 8091 restent inchangés. Le canary HTTPS utilise SNI `traefik.int.albandrieu.com` et Host public `fastapi-sample.albandrieu.com`, sans désactivation de la vérification TLS.

Provider `cloudflare/cloudflare` épinglé en `= 5.28.1` (dernière v5 au
31/10/2026). État distant : bucket Garage `opentofu-state`, clé
`cloudflare/tfstate.json`, hérité de [`root.hcl`](../../root.hcl).
Garage n'a pas de verrou natif : passer **toujours** par
`scripts/infra/terragrunt-safe.sh` (verrou local, sauvegarde de l'état avant
apply), depuis une seule workstation sur le LAN (`s3.int.albandrieu.com`).

## Ressources et propriété

| Adresse                                                       | Objet Cloudflare                                                             | Particularité                                                                                                                                                                                                                                                                                                                                             |
| ------------------------------------------------------------- | ---------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `cloudflare_zero_trust_tunnel_cloudflared_config.homelab`     | Public Hostnames du tunnel partagé `1d98bede-…` (`config_src=cloudflare`)    | Remplace la configuration **entière** : possède les routes de **tous** les services (Garage, OpenWebUI, Vaultwarden, 2FAuth…). Une route absente du code est supprimée à l'apply.                                                                                                                                                                         |
| `cloudflare_zero_trust_tunnel_cloudflared_config.workstation` | Routes du tunnel workstation `nabla-albandrieu` (`ab5097ef-…`)               | Remplace la configuration **entière** de ce tunnel ; voir [Tunnel workstation](#tunnel-workstation-nabla-albandrieu).                                                                                                                                                                                                                                     |
| `cloudflare_dns_record.fastapi_sample`                        | CNAME proxied vers `<tunnel>.cfargotunnel.com`                               | Renommage = update in-place (`name` ne force pas de remplacement).                                                                                                                                                                                                                                                                                        |
| `cloudflare_zero_trust_access_application.fastapi_sample`     | Application Access `fastapi-sample` (tout le hostname)                       | Politiques `nabla` (allow), `fastapi-sample-monitor` (jeton de service) et, une fois le jeton créé, `zap-dast-service-auth` ([jeton ZAP partagé](#jeton-zap-partagé)). Le tag AUD ne change pas : la validation JWT côté FastAPI reste valide.                                                                                                            |
| `cloudflare_zero_trust_access_application.fastapi_sample_api` | Application Access `fastapi-sample-api` (chemin `/api`)                      | Mêmes politiques que l'application principale (`nabla`, monitor, ZAP). À renommer **avec** l'application principale, sinon `/api` retombe sous ses politiques.                                                                                                                                                                                            |
| `cloudflare_zero_trust_access_application.keycloak_oidc`      | Application Access `keycloak-oidc` (chemins `/realms/nabla` et `/resources`) | **Créée**. Politique réutilisable `Everyone bypass` : sans application Access, le compte répond 403 « error code: 1050 » (Default-Deny). `/realms/master` et les autres chemins restent refusés au bord, puis par le Tunnel. Depuis le 16/11, la route Tunnel des chemins publics répond aussi 404 tant qu'aucune App Keycloak n'écoute sur :30238 (H01). |
| `cloudflare_zero_trust_access_application.vaultwarden_admin`  | Application Access `vaultwarden-admin` (chemin `/admin`)                     | **Créée**. Politique `nabla` : l'application `vaultwarden` du dashboard laisse passer tout le hostname pour les clients Bitwarden ; ce chemin plus précis garde `/admin` derrière Access.                                                                                                                                                                 |
| `cloudflare_zero_trust_access_application.honeypot_login`     | Application Access `honeypot-login` (tout `login.albandrieu.com`)            | **Créée**. `Everyone bypass` : le piège doit être joignable par tous, collecteurs compris (décision du propriétaire du 20/11). Ni challenge WAF ni règle Bot Fight sur ce nom. La route Tunnel vise `http://172.17.0.24:31090`, le port publié de l'App honeypot (en service sur TrueNAS depuis le 21/11).                                                |
| `cloudflare_managed_transforms.albandrieu`                    | Managed Transforms de la zone `albandrieu.com`                               | **Importée** le 22/11, sans `remove_visitor_ip_headers` : ce réglage retirait `CF-Connecting-IP` avant chaque origine, donc le honeypot signalait la passerelle Docker `10.200.49.1` pour tout visiteur, et CrowdSec (décision du 21/11) ne voyait pas l'IP cliente. Les origines ne croient l'en-tête que depuis le pool de `cloudflared`.               |
| `cloudflare_zero_trust_access_application.joplin`             | Application Access `joplin` (tout le hostname)                               | **Créée**. `Everyone bypass` : les clients de synchronisation ne savent pas passer un login Access ; l'authentification Joplin protège le serveur.                                                                                                                                                                                                        |

Les politiques réutilisables ne contiennent aucun hostname et `nabla` est
partagée avec d'autres applications : elles restent gérées dans le dashboard,
référencées par identifiant (`locals` de `access.tofu`).

Après adoption, ne plus modifier ces objets dans le dashboard : la dérive
serait écrasée au prochain apply. Le module voisin
[`cloudflare-ops`](../cloudflare-ops/README.md) reste dédié à un tunnel séparé.

## Honeypot : record A supprimé et bascule Traefik préparée (21/11)

Le propriétaire a supprimé le A historique
`login.albandrieu.com → 82.66.4.247`. Le nom n'a
désormais **aucune résolution publique observée** par
`dig @1.1.1.1` ; l'App répond `ok` en LAN :31090.
Le CNAME `login.albandrieu.com` →
`${var.tunnel_id}.cfargotunnel.com`, proxifié, est déjà
déclaré dans `dns-policy.yaml:new_tunnel_hostnames` ;
`honeypot_login` conserve la politique Access
`Everyone bypass`. **Aucun apply n'est effectué par cette PR.**

Un nouveau flag `honeypot_tunnel_via_traefik` vaut false :
le Tunnel reste direct vers 31090. Après réception du
routeur Traefik (peer cloudflared exact, SNI
`traefik.int.albandrieu.com` vérifié, Host
`login.albandrieu.com`, WAF/AppSec et chemins POST 403),
un plan ciblé peut faire passer **uniquement ce hostname**
à `https://traefik:443`. Revenir à false est le rollback.
Aucun CAPTCHA ne doit masquer toutes les visites de
Project Honey Pot ; décisions CrowdSec progressives seulement.

**Ordre requis :** préflight état Garage / imports, vérifier
`CNAME login` absent, accepter l'intégralité du plan DNS/Access/Tunnel
partagé, apply contrôlé, réception `/healthz` depuis l'extérieur
sans visiter `/`, puis déploiement et tests Traefik.
[Runbook](../../apps/honeypot/README.md).

## Access « Protect with Access » : JWT vérifié par cloudflared (22/11/2026)

Access bloque à l'edge. En plus, chaque route du tunnel porte `origin_request.access`
(`access-jwt.tofu`) : cloudflared vérifie la signature du JWT `Cf-Access-Jwt-Assertion`
(clés de `albandrieu.cloudflareaccess.com`), son expiration et l'**AUD** de l'application
de la route, sinon il répond 403 sans contacter l'origine. Une route dont l'application
Access disparaît ou est mal configurée échoue donc fermée au lieu de devenir publique.

- **Appliqué le 22/11** : 33 routes du tunnel TrueNAS + `famp-albandrieu` (tunnel workstation).
  Contrôle : sans session → 302 login ; jeton de service `fastapi-sample-monitor` → réponse de l'application.
  Décision du 22/12/2026 : ce jeton est conservé (32 rattachements de politique Access) ; il sert aussi aux
  scripts locaux de la workstation (variables `CF_ACCESS_CLIENT_*`). Ne pas le révoquer lors d'un nettoyage.
- **Exceptions (bypass, aucun JWT émis)** : `keycloak`, `login`, `joplin`, `n8n` (callback OAuth Slack),
  `vaultwarden`, `fastapi-sample` (webhook GitHub). Listées dans `tests/test_tunnel_access_jwt_contract.py`,
  qui fait échouer toute nouvelle route sans AUD ni exception.
- **Applications du tableau de bord adoptées** : 29 applications des routes, importées dans
  `access-routes.tofu` (`for_each`, IDs dans `access-application-ids.auto.tfvars`), destinations
  privées WARP conservées ; cookie `CF_Authorization` passé en HttpOnly comme les autres.
- **Ce que l'AUD ne couvre pas** : l'accès direct aux ports LAN de TrueNAS (UFW, Freebox sans
  redirection), l'authentification propre à chaque application, ni une session Access volée
  (durée 24 h).
- **Hors routes** : ~36 applications Access sans route (ollama, pfsense, traefik, doublons
  `nexus`/`truenas`…) restent dans le tableau de bord, à supprimer par plan après import.
- **Jeton** : `CLOUDFLARE_API_TOKEN` n'a pas les droits Access ; lancer le plan avec
  `CLOUDFLARE_API_TOKEN="$CLOUDFLARE_API_TOKEN_NABLA_OPENTOFU"`.

## Jeton ZAP partagé

Une seule identité de service pour tous les scans ZAP (décision du propriétaire, 11/12/2026),
distincte du jeton monitor : la révoquer arrête ZAP sans couper la supervision.

- Code : politique `zap-dast-service-auth` (`access.tofu`), rattachée en précédence 3 à
  `fastapi-sample` et `fastapi-sample-api` ; environnement GitHub `fastapi-sample:dast-truenas`
  limité à `master` (`terraform/github`, `dast_environments`, adopté par import).
- Le jeton est créé hors OpenTofu, comme `site_support` : son secret n'entre jamais dans l'état.

Mise en service (propriétaire) :

1. Zero Trust → Access → Service Auth → créer le jeton `zap-dast` (durée 1 an). Ranger l'ID
   client et le secret dans Vaultwarden (`nabla/prod/zap-dast`).
2. Renseigner son UUID dans `access-application-ids.auto.tfvars` (`zap_dast_service_token_id`),
   PR, puis plan et apply via `scripts/infra/terragrunt-safe.sh` (1 politique créée, 2 applications
   mises à jour in-place).
3. Plan et apply de `infrastructure/github` : 2 imports, aucun changement attendu.
4. Secrets d'environnement, sans les afficher :
   `bw-session run -- sh -c 'bw get username nabla/prod/zap-dast | gh secret set CF_ACCESS_CLIENT_ID --env dast-truenas -R AlbanAndrieu/fastapi-sample'`,
   idem `bw get password` → `CF_ACCESS_CLIENT_SECRET`.
5. Réception : run ZAP manuel sur `master`, préflight TrueNAS vert (les secrets écrasés à
   l'étape 4 portaient jusque-là le jeton monitor).
6. Nuclei (`external-attack-surface.yml`) réutilise ce jeton pour `famp-albandrieu` : secrets de
   dépôt `ZAP_CF_ACCESS_CLIENT_ID`/`ZAP_CF_ACCESS_CLIENT_SECRET` de `nabla-compose`, posés comme à
   l'étape 4 (11/12/2026). Sans eux, la cible reste comptée `ACCESS_PROTECTED`, non scannée.

## Jeton API (hors dépôt)

`CLOUDFLARE_API_TOKEN` vient de Vaultwarden, n'est jamais écrit dans un
fichier du dépôt ni affiché (vérifier avec `[ -n "${CLOUDFLARE_API_TOKEN:-}" ]`).
Deux jetons distincts, limités au compte `bdfe00ee…` et à la zone
`albandrieu.com` (plus `albanandrieu.com` pour [`mail.tofu`](mail.tofu)),
idéalement avec filtrage d'IP client et date d'expiration :

| Usage         | Type    | Élément                   | Permission |
| ------------- | ------- | ------------------------- | ---------- |
| capture, plan | Account | Cloudflare Tunnel         | Read       |
| capture, plan | Account | Access: Apps and Policies | Read       |
| capture, plan | Zone    | Zone, DNS                 | Read       |
| apply         | Account | Cloudflare Tunnel         | Edit       |
| apply         | Account | Access: Apps and Policies | Edit       |
| apply         | Zone    | DNS                       | Edit       |

Source : [guide Terraform Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/deployment-guides/terraform/).
L'état Garage exige en plus `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY`
(voir [infrastructure-bootstrap](../../docs/infrastructure-bootstrap.md)).

## 1. Capture (lecture seule)

```bash
scripts/cloudflare/capture-homelab-tofu.sh
```

Le script n'envoie que des `GET` à l'API, puis lance un `tofu plan` local
(aucun état écrit) avec `-generate-config-out`. Il produit :

- `import-ids.auto.tfvars` : identifiants (non secrets) à commiter ; les UUID
  Access portent `# gitleaks:allow`, comme ceux de `.doco-cd.yaml` ;
- `generated.tofu` (ignoré par Git) : configuration live des 4 ressources.

Le script échoue si une autre application Access vise ce hostname. Répartir
`generated.tofu` dans `tunnel.tofu`, `dns.tofu` et `access.tofu`, puis le
supprimer :

- recopier **toutes** les routes `config.ingress`, y compris la route finale
  `http_status:404` et les `origin_request = {}` vides (attribut non calculé :
  l'omettre crée une dérive) ; ajouter `lifecycle { prevent_destroy = true }`
  aux 4 ressources ;
- supprimer les attributs `null` et remplacer les identifiants littéraux par
  `var.account_id`, `var.tunnel_id`, `var.zone_id` ;
- le dépôt est **public** : aucune donnée personnelle (e-mail, IP publique)
  dans le code ; les règles `include`/`require` vivent dans les politiques,
  hors de ce module.

Plan de référence, **sans renommage** :

```bash
scripts/infra/terragrunt-safe.sh infrastructure/cloudflare init -reconfigure
scripts/infra/terragrunt-safe.sh infrastructure/cloudflare plan
```

Attendu : `4 to import, 0 to add, 0 to change, 0 to destroy`, plus les imports
DNS de la section « DNS as code » une fois `capture-dns-records.py --write`
exécuté. Toute autre différence signifie que le code ne reflète pas l'existant :
corriger le code, jamais Cloudflare, et relancer.

## 2. Renommage

- `tunnel.tofu` : `hostname = "fastapi-sample.albandrieu.com"` sur la route
  dont le `service` est `http://172.17.0.24:8091` ;
- `dns.tofu` : `name = "fastapi-sample.albandrieu.com"` ;
- `access.tofu`, pour **les deux** applications : `domain` devient le nouveau
  nom (`…/api` pour `sample-api`) ; les destinations publiques listent le
  nouveau nom **puis** l'ancien, pour qu'aucun des deux ne soit jamais servi
  sans Access pendant la bascule ; la destination privée reste inchangée ;
- ajouter `depends_on` vers les deux applications au tunnel et au DNS :
  Access protège le nouveau nom avant sa publication.

Attendu : `4 to import, 0 to add, 4 to change, 0 to destroy`, chaque
changement ne portant que sur le hostname. Toute autre ligne : s'arrêter.

Exception unique (04/11/2026) : le changement de
`cloudflare_zero_trust_tunnel_cloudflared_config.homelab` retire aussi les
23 routes de services `external=false` listées dans
[le runbook de remédiation des sondes](../../docs/runbooks/2026-11-04-probe-remediation.md#1-routes-tunnel-des-services-internes)
(20 en 403 Default-Deny, plus `garage-admin`, `bichon`, `clamav`) et, depuis
le 05/11/2026, la route `litellm.albandrieu.com` ; `keycloak.albandrieu.com`
devient trois règles : `^/realms/master(/|$)` → `http_status:404` (realm
d'administration, 6 novembre), `^/(realms|resources|\.well-known)/` vers
l'origine, puis `http_status:404`. Vérifier dans le plan que les `ingress`
modifiés sont exactement ceux-là et qu'aucune autre route ne change.

## 3. Apply (accord explicite du propriétaire)

```bash
scripts/infra/terragrunt-safe.sh infrastructure/cloudflare plan -out=rename.tfplan
scripts/infra/terragrunt-safe.sh infrastructure/cloudflare apply rename.tfplan
```

Jamais depuis la CI. Appliquer au moment de la fusion des PR qui renomment le
hostname côté code (catalogue, sondes, `apps/sample`, fastapi-sample) : FastAPI
ne filtre pas le `Host`, mais sondes et catalogue visent encore l'ancien nom
avant elles.

Réception :

```bash
curl -sS -o /dev/null -w '%{http_code}\n' https://fastapi-sample.albandrieu.com/
python3 scripts/cloudflare/diagnose-cloudflare-api.py \
  --tunnel-id 1d98bede-6fa0-42a8-971c-cd390d74d7f6 \
  --expect-hostname fastapi-sample.albandrieu.com \
  --access-url https://fastapi-sample.albandrieu.com/
scripts/infra/terragrunt-safe.sh infrastructure/cloudflare plan
```

Attendu : défi Access anonyme (302/403, pas 200), route présente dans
l'ingress, autres hostnames du tunnel inchangés, puis `No changes`.

## 4. Rollback

- Revert Git du commit de renommage, puis même séquence plan/apply :
  4 updates in-place vers `sample.albandrieu.com`.
- Urgence sans OpenTofu : remettre l'ancien hostname dans le dashboard, puis
  reverter le code avant tout nouvel apply (sinon il re-renomme).
- État corrompu : restaurer la sauvegarde prise par `terragrunt-safe.sh`
  (`${NABLA_STATE_BACKUP_DIR}` ou `~/.local/state/nabla-compose/opentofu-state-backups/`).
- Jamais de `destroy` : détruire la configuration du tunnel supprimerait les
  routes de tous les services.

## 5. Après réception

Fait le 22/11/2026 : `sample.albandrieu.com` (et `…/api`) ne figure plus dans les
`destinations` des deux applications Access (le nom ne résout plus publiquement).
Les blocs `import` deviennent des no-op une fois les ressources dans l'état.

## DNS as code (enregistrements publics)

Les CNAME des routes du tunnel ne sont plus créés à la main : chaque `hostname`
de `local.tunnel_ingress` (`tunnel.tofu`) produit un CNAME proxifié vers
`<tunnel>.cfargotunnel.com` via [`modules/dns-records`](modules/dns-records/)
(`fastapi-sample` garde sa ressource dédiée). Une route et son DNS sont donc
ajoutés ou retirés dans le même plan. [`dns-policy.yaml`](dns-policy.yaml)
déclare les noms retirés, les rares créations autorisées et le suffixe privé
interdit (`.int.albandrieu.com`, contrôlé par un bloc `check`).

Propriété : ce module possède les CNAME du tunnel et le retrait des noms
décommissionnés. Les enregistrements d'AutoXpose, de l'ancien companion Traefik,
de DDNS, de la messagerie et de l'apex restent hors module jusqu'à leur adoption
explicite ; le script de capture les classe `unmanaged`. Exception : les
enregistrements mail des 20 zones (section « Messagerie »).

1. **Inventaire et identifiants (lecture seule)** :

   ```bash
   scripts/quality/python-with-repo-deps.sh scripts/cloudflare/capture-dns-records.py
   scripts/quality/python-with-repo-deps.sh scripts/cloudflare/capture-dns-records.py --write
   ```

   Seuls des `GET` partent ; le contenu des enregistrements n'est jamais affiché
   (un A peut porter l'IP WAN). `--write` met à jour
   `dns-record-ids.auto.tfvars` (identifiants non secrets, à commiter ; chaque
   ligne porte `# gitleaks:allow`, car un nom comme `keycloak.*` déclenche
   l'heuristique `generic-api-key`).
   Classes à traiter : `tunnel-drift` (le plan le corrigera), `orphan-tunnel`
   (CNAME sans route : l'ajouter à `retired_hostnames`), `private-namespace`
   (dérive `*.int`), `missing` (route sans DNS : `new_tunnel_hostnames`).
2. **Adoption** : plan attendu `N to import`, aucun `add` hors
   `new_tunnel_hostnames`, aucun `destroy`. Une précondition refuse toute
   création aveugle d'un nom qui n'a pas d'identifiant d'import.
3. **Retrait** (deux plans relus, accord explicite du propriétaire) :

   ```bash
   scripts/infra/terragrunt-safe.sh infrastructure/cloudflare plan            # adopt : import des noms retirés, 0 change
   scripts/infra/terragrunt-safe.sh infrastructure/cloudflare apply ...
   TF_VAR_dns_retirement_phase=retire \
     scripts/infra/terragrunt-safe.sh infrastructure/cloudflare plan          # retire : uniquement les noms retirés en destroy
   ```

   Après réception (NXDOMAIN depuis l'extérieur), retirer les noms de
   `dns-policy.yaml` et leurs identifiants : le plan suivant est `No changes`.
   Les sept noms média (`emby`, `lidarr`, `prowlarr`, `radarr`, `sabnzbd`,
   `sonarr`, `transmission`) sont les premiers retirés (décision D5,
   [roadmap média](../../docs/arr-media-library-roadmap.md)). Premier tour
   fait le 10/11/2026 : 26 CNAME détruits, NXDOMAIN au serveur autoritaire,
   liste vidée (historique Git). Second tour fait le 11/11/2026 : `postgres`
   (PR #345), détruit en un seul apply, `dig @1.1.1.1` vide.

   Septième tour (20/11/2026) : dix A vers l'IP Free fixe `82.66.4.247`,
   morts depuis le retrait de pfSense et de son HAProxy le 18/11 (port 443
   fermé, ou 403 `error code: 1050` au bord pour les proxifiés) : `account`,
   `apache`, `api`, `login`, `manager`, `nexus-albanandrieu`, `toto`,
   `www.toto`, `truenas`, `warp`. `login` : son A mort part d'abord, puis le
   honeypot reprend le nom par le Tunnel, dans un second plan (décision du
   propriétaire du 20/11 ; un A et un CNAME ne peuvent pas coexister) :
   `new_tunnel_hostnames`, route `login.albandrieu.com` vers l'App honeypot
   (`:31090`) et application Access `honeypot_login`. Les consommateurs internes de `truenas`
   (Sample, CSI) épinglent déjà `172.17.0.24`. Restent hors circuit :
   l'apex et `www` (la Redirect Rule répond avant toute origine), `home`
   (PTR Free, `cloudflare_dns_record.home`), `hello.int` et `s3.int`
   (conservés, publiés par `cloudflare-ddns` de l'App Traefik : décision du
   propriétaire du 20/11 ; annulée le 17/12 : service retiré, A/AAAA publics
   supprimés, résolution LAN seule par Pi-hole).
   Huitième tour (20/11/2026) : `index`, CNAME proxifié vers l'apex qui
   répondait 403 1050 (retiré, décision du propriétaire du 20/11).
   **`mail2` : conservé**, don de MX Project Honey Pot créé par le
   propriétaire le 27/12/2025 (journal d'audit Cloudflare), en réception
   seulement : son A et son MX `mx3.mtahosting.com` restent tels quels
   (décision du propriétaire du 20/11). Ce n'est pas le honeypot TrueNAS.
   Ne pas lancer `capture-dns-records.py --write` sans relire son diff : il
   ajouterait `ollama` et `ollama-gpu`, dont le CNAME est peut-être déjà dans
   l'état sous `tunnel[...]` (paragraphe suivant).

   Un nom dont le CNAME est déjà dans l'état (`tunnel[...]`) n'a pas besoin
   de ce circuit : retirer sa route suffit, le plan détruit l'enregistrement.
   Le lister aussi dans `dns_retired_record_ids` l'importe une seconde fois
   sous le même identifiant ; après l'apply, le plan `adopt` voudrait alors
   recréer un `retired[...]` vide.

## Messagerie des 20 zones (`mail.tofu`)

Décisions du propriétaire (20/11/2026) : durcir les 20 zones du compte par
OpenTofu. Google Workspace est le seul fournisseur autorisé à envoyer et à
recevoir pour `albandrieu.com` et `albanandrieu.com`. Les rapports DMARC et
TLS-RPT de toutes les zones vont à `openclaw@albandrieu.com` : cette boîte ou
cet alias doit exister dans Google Workspace. Les MX et les DKIM restent gérés
dans le dashboard, sauf les deux clés DKIM Google de `mail_dkim` (23/11). [`mail.tofu`](mail.tofu) gère, avec les identifiants de
`mail-record-ids.auto.tfvars` (zones et enregistrements, lus en `GET` le
20/11) :

| Enregistrements                                                                                       | Zones                                                                                                                                                                            | Action                                                   |
| ----------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------- |
| SPF de l'apex `~all` → `-all` (`include:_spf.google.com`)                                             | `albandrieu.com`, `albanandrieu.com`, `bababou.com`, `dr-alban.com` ; créé sur `heoko.com`, `papapou.com` (23/11)                                                                | 4 imports et mises à jour du seul `content`, 2 créations |
| `_dmarc` : `rua`/`ruf` vers `openclaw@albandrieu.com`                                                 | `albandrieu.com`, `albanandrieu.com` (`p=reject` strict) ; `bababou.com`, `dr-alban.com` (`p=quarantine` depuis le 23/11, l'adresse DMARC Management de Cloudflare reste à côté) | 4 imports, 4 mises à jour                                |
| `_dmarc` `p=quarantine` avec `rua`/`ruf` (`p=none` du 22/11 au 23/11)                                 | `heoko.com`, `papapou.com` (MX et DKIM Google)                                                                                                                                   | 2 créations                                              |
| `_dmarc` `p=reject`, `sp=reject`, alignement strict ; MX nul `0 .` (RFC 7505) ; SPF `v=spf1 -all`     | les 14 zones sans mail (`no_mail_domains`)                                                                                                                                       | 42 créations                                             |
| `<domaine>._report._dmarc.albandrieu.com` (`v=DMARC1`, RFC 7489 §7.1)                                 | les 19 autres zones                                                                                                                                                              | 19 créations dans `albandrieu.com`                       |
| TLS-RPT `_smtp._tls` ; MTA-STS `testing` : domaine personnalisé `mta-sts.<domaine>` et TXT `_mta-sts` | les 6 zones qui reçoivent par Google (`mta_sts_mx`)                                                                                                                              | 18 créations                                             |
| Worker `mta-sts` ([`mta-sts-worker.js.tftpl`](mta-sts-worker.js.tftpl))                               | compte                                                                                                                                                                           | 1 création                                               |
| DKIM `google._domainkey` (`v=DKIM1; k=rsa; p=…`, clé publique copiée du dashboard)                    | `dr-alban.com` (import, saut de ligne retiré), `bababou.com` (création au bon nom)                                                                                               | 1 import, 1 mise à jour, 1 création                      |

Une précondition refuse de créer un second `_dmarc` sur une zone qui en publie
déjà un : deux enregistrements annuleraient la politique. Pour le SPF, rien
n'automatise ce contrôle : vérifier en `GET` qu'une zone n'en publie aucun avant
de l'ajouter à `mail_domains` sans identifiant d'import.

Décision du propriétaire (23/11/2026) : aucune zone ne reste en `p=none`. La
quarantaine précède `reject`, qui viendra après des rapports propres. La clé
DKIM de `bababou.com` était publiée sous
`google._domainkey._domainkey.bababou.com` (un `_domainkey` de trop), si bien que
le sélecteur `google` ne se résolvait pas. Elle est republiée au bon nom par
`mail_dkim`. L'ancien enregistrement reste dans le dashboard, sans effet, jusqu'à
ce qu'un en-tête `DKIM-Signature` reçu confirme `s=google`. Ensuite, le supprimer.

Le Worker est statique, sans origine ni binding. Il sert
`https://mta-sts.<domaine>/.well-known/mta-sts.txt` et répond 404 ailleurs.
Chaque politique contient `version: STSv1`, `mode: testing`,
`max_age: 86400` et exactement les MX publiés de la zone (`mta_sts_mx`).
Le TXT `_mta-sts` est créé après les domaines (`depends_on`). Toute
modification d'une politique change aussi `mta_sts_id`.

Prérequis : le jeton `nabla-opentofu` doit couvrir les 20 zones
(`DNS Write`, `Workers Routes Write`) et porter `Workers Scripts Write`
(compte). Appliquer d'abord l'unité [`cloudflaretokens`](../cloudflaretokens/README.md)
(1 mise à jour de la politique du jeton), sinon le plan échoue sur ces zones.
Le MX nul s'écrit `.` en priorité 0 ; si Cloudflare refuse ce contenu, le
plan ou l'apply le dira.

Le scan externe ([`check-public-mail-auth.py`](../../scripts/security/check-public-mail-auth.py),
`config/security/public-mail-domains.json`, 20 zones avec leur `mail_use`)
applique la même politique et sort en **code 4** (`PROVIDER_POLICY_VIOLATION`)
dans ces cas :

- **Toutes les zones** : un `rua` DMARC sans `openclaw@albandrieu.com`, ou,
  hors `albandrieu.com`, sans autorisation
  `<domaine>._report._dmarc.albandrieu.com`.
- **Zones sans mail** : MX nul absent, SPF autre que `v=spf1 -all`, ou DMARC
  non `reject`.
- **Zones qui reçoivent** :
  - TLS-RPT ou TXT `_mta-sts` absent ;
  - politique MTA-STS absente ou invalide ;
  - certificat invalide ou redirection ;
  - mode autre que `testing` ;
  - MX de la politique différents des MX publiés de l'apex.
- **Domaines Google** :
  - un MX hors `google.com`, à l'apex ou sur `mail2` ;
  - un SPF autre que `include:_spf.google.com -all` ;
  - un DMARC non strict ;
  - une DKIM `google` absente.

  Seule exception, explicite et documentée (`mx_exceptions`) :
  `mail2.albandrieu.com` → `mx3.mtahosting.com`, don de MX Project Honey
  Pot. Elle vaut pour ce nom exact et cette cible exacte : toute autre cible,
  ou ce MX à l'apex, échoue.

Une résolution DNS ratée reste `UNVERIFIED` et n'est jamais comptée comme
violation. Le résolveur local de la workstation renvoie SERVFAIL sur les
réponses NXDOMAIN de ces zones, alors que 1.1.1.1 répond bien : depuis le LAN,
beaucoup de contrôles restent donc `UNVERIFIED`.

Étape suivante : passer MTA-STS à `enforce` après quelques semaines de
rapports TLS-RPT propres. `mode`, `mta_sts_id` et la valeur attendue
`ENFORCE_MX_MATCH` du scan changent ensemble.

Proposé, **non appliqué** :

- **CAA** : à n'ajouter qu'après inventaire des émetteurs réellement
  utilisés : Let's Encrypt (Traefik en DNS-01, Vercel, GitHub Pages,
  Nabu Casa), puis l'Universal SSL et les certificats edge de Cloudflare
  (Google Trust Services, Let's Encrypt, SSL.com…). Un CAA incomplet casse
  le renouvellement.
- **SPF de `heoko.com` et `papapou.com`** : ces zones envoient par Google
  (DKIM publiée) sans SPF. Il faudrait `include:_spf.google.com`, puis
  durcir leur DMARC après lecture des rapports.

## Tunnel workstation `nabla-albandrieu`

[`tunnel-workstation.tofu`](tunnel-workstation.tofu) adopte le second tunnel
du compte (`ab5097ef-…`, cloudflared de la workstation, origines
`*-albandrieu.albandrieu.com`). Comme `homelab`, la ressource
`cloudflare_zero_trust_tunnel_cloudflared_config.workstation` remplace la
configuration **entière** de ce tunnel : une route ajoutée dans le dashboard
puis absente du code est supprimée à l'apply. Ses CNAME passent par une
seconde instance du module `dns-records` (`module.workstation_dns_records`),
avec la même table d'identifiants `dns_tunnel_record_ids` ; un bloc `check`
interdit qu'un hostname soit routé par les deux tunnels.

Adopté le 14/11/2026 (configuration live v54 : 14 routes, 13 CNAME). La route
**16/11/2026** : seule `famp-albandrieu` reste routée (application Access ajoutée par la branche honeypot). Les 12 autres routes sont retirées : aucune application Access, Error 1050 partout. Leurs 11 CNAME (`stirling` n'en a pas) passent par le circuit de retrait (`retired_hostnames`, plans `adopt` puis `retire`). Si le plan `adopt` montre au contraire un destroy de `module.workstation_dns_records`, l'adoption du 14/11 était appliquée : retirer alors ces noms de `retired_*`, le retrait de route suffit.

`stirling-albandrieu` n'a jamais eu de DNS : elle est listée dans
`unpublished_tunnel_hostnames` (`dns-policy.yaml`) et n'est pas publiée. La
publier = la déplacer dans `new_tunnel_hostnames`.

`plumber-api-albandrieu` est la seule différence avec le live : la décision
du 13/11 la publie depuis TrueNAS (`tunnel.tofu`, port 31071), son CNAME passe
donc dans `module.dns_records`. Le premier plan contient ainsi, côté
workstation : 13 imports (1 configuration + 12 CNAME) et 1 change (la route
`plumber-api-albandrieu` quitte la configuration workstation) ; côté homelab :
l'import du CNAME `plumber-api-albandrieu` puis son update vers le tunnel
homelab, en plus des changements déjà en attente sur `master`. Aucun destroy.

Ajouter ou retirer une route ensuite se fait dans
`local.workstation_tunnel_ingress`, avant la règle `http_status:503`.

Test hors ligne du module (fournisseur simulé, aucun appel API) :

```bash
tofu -chdir=terraform/cloudflare/modules/dns-records init -backend=false
tofu -chdir=terraform/cloudflare/modules/dns-records test
```

## Validation hors ligne

```bash
tofu -chdir=terraform/cloudflare fmt -check
tofu -chdir=terraform/cloudflare init -backend=false -input=false
tofu -chdir=terraform/cloudflare validate
```

## Freebox bridge — DNS direct de `home.albandrieu.com` pour le PTR Free

Free confirme l'IPv4 publique de la connexion fibre : `82.66.4.247`.
Le record Cloudflare demandé est **un A direct**, pas un PTR :

```dns
home.albandrieu.com. IN A 82.66.4.247
```

Il est volontairement **DNS only** (`proxied = false`), car le nom sert
également aux accès pfSense/HAProxy sur des ports hors proxy Cloudflare.
Cela révèle l'adresse IPv4 publique et **ne constitue pas** un contrôle
d'accès : conserver les restrictions WAN/HAProxy, sans ajouter de route Tunnel
ni d'exception à Cloudflare Access. Le DNS inverse n'intervient pas dans le
rétablissement de la connectivité IP.

**Import d'abord, création uniquement après preuve d'absence** :
`cloudflare_dns_record.home` est désactivé par défaut, sans effet sur les
plans Cloudflare existants. Vérifier dans le dashboard ou via un GET API
`/zones/<zone_id>/dns_records?type=A&name=home.albandrieu.com` si le record
existe. Le script `scripts/cloudflare/capture-dns-records.py` peut fournir un
inventaire read-only mais classe les A hors tunnel `unmanaged`.

1. **A existant** : vérifier type/valeur/proxy, puis versionner dans un fichier
   `terraform/cloudflare/home-dns.auto.tfvars` la valeur
   `home_dns_a_record_id = "<record-id-existant>"` (ID non secret).
   Le plan doit montrer l'import de ce record et, si nécessaire, une mise à
   jour précise vers `82.66.4.247`, `DNS only` ; **0 création**.
2. **A réellement absent**, prouvé par API Cloudflare : versionner
   `home_dns_a_create_approved = true` dans ce même `.auto.tfvars`.
   Le plan doit montrer **une seule création A** ; ne pas autoriser ce cas sur
   la seule base d'un `dig` sans réponse. Garder l'opt-in versionné après
   création pour maintenir la ressource sous gestion OpenTofu.
3. Ne jamais activer ces deux variables simultanément. Garder
   `prevent_destroy`. Exécuter `tofu fmt -check` et `tofu validate` sur la
   workstation, puis le **plan complet** avec
   `scripts/infra/terragrunt-safe.sh infrastructure/cloudflare plan`.
   Des modifications Tunnel/Access sans rapport étant déjà en attente dans
   ce module, **ne pas appliquer globalement** avant une revue explicite de
   toutes les différences. Le state est sur Garage privé, accessible LAN.
4. Après validation du DNS direct, configurer le **PTR chez Free**, propriétaire
   de la plage IPv4, avec `home.albandrieu.com` comme cible si l'option de
   reverse personnalisé est disponible pour cette ligne. **Cloudflare ne peut
   pas écrire ce PTR**. Vérifier depuis l'extérieur :

   ```bash
   dig +short A home.albandrieu.com @1.1.1.1
   dig +short -x 82.66.4.247 @1.1.1.1
   ```

Cette modification DNS ne rétablit pas à elle seule la connectivité IPv4/IPv6
de pfSense. Si la passerelle WAN est DOWN, diagnostiquer d'abord le transport.

## WAF — inventaire IaC sans mutation

`waf_inventory_enabled` (default false) active les data sources v5.28.1 des rulesets zone entrypoint custom, managed et rate limit. `waf_inventory_summary` expose uniquement identifiants, phase et nombre de règles actives/total. Les détails de règles lus par Terraform restent dans le state Garage privé et peuvent être sensibles. Utiliser un jeton Zone WAF Read seul pour l'inventaire dans un environnement opérateur, et les autres droits read nécessaires au reste du module selon le plan. Plan ciblé ou revue normale : aucun apply de WAF à ce stade. Après inventaire, identifier propriétaire, entitlement et phase, importer chaque ruleset existant avec toutes ses règles et refs, générer/revoir HCL complet, et refuser toute suppression inattendue. Ne pas créer un second entrypoint ni réécrire un ruleset entier avec une règle isolée. Voir [runbook convergence](../../docs/runbooks/fastapi-control-plane-convergence.md).
