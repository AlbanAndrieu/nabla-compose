# DNS and ingress ownership

> **Décision confirmée le 27 octobre 2026 — Garage S3 privé :**
> `s3.int.albandrieu.com` doit rester accessible depuis le LAN
> (ou un réseau privé autorisé) uniquement. L'interface
> `garage.albandrieu.com` peut être publiée via Cloudflare Tunnel
> avec contrôle d'accès ; ce n'est **pas** l'API S3.
> Le snapshot HAProxy 20:47 contient `acl s3` mais aucun refus
> ciblé. Un relevé DNS public ultérieur retourne `present` :
> **dérive à corriger**, sans supprimer automatiquement les accès
> des clients OpenTofu ou modifier les règles WAN dans cette PR.
> [Audit multicouche](pfsense/runbooks/pfsense-ingress-exposure-policy.md).


This document separates DNS publication from request routing. A DNS component
decides **where a hostname resolves**. HAProxy and Traefik decide **what happens
after a client has connected**; they do not publish DNS records.

## Resolver architecture and precedence

pfSense is gone since 2026-11-18 and **Quad9 stopped serving France on
2026-11-24** (from the Free public IP, every Quad9 address times out on UDP/53,
refuses TCP/53 and DoT, and its DoH answers `403`). Cloudflare replaces Quad9
everywhere. The LAN resolver contract since 2026-12-24 is below. AdGuard Home is kept to
encrypt the public names (owner decision, 2026-12-28); Pi-hole goes back to it at the last
step of [its migration](../apps/adguardhome/README.md):

```text
LAN client (DHCP from the R7000, DNS = 172.17.0.1)
          |
          v
R7000 DNS relay 172.17.0.1 (Internet Setup > "Use These DNS Servers")
  primary:   Pi-hole 172.17.0.24:53
               |-- int.albandrieu.com --> explicit private A records (Traefik labels)
               `-- public names --------> Cloudflare 1.1.1.1 / 1.0.0.1 (plain DNS)
  secondary: Freebox 192.168.1.254 (public names only)

Workstation (ansible-workstation): Cloudflare 1.1.1.1 / 1.0.0.1 over strict DoT,
  ~int.albandrieu.com routed to Pi-hole on eno1 in plain DNS.
```

Measured on 2026-11-25: with the Freebox as secondary, the relay answers public
names and `*.int` names. Without it, TrueNAS is a single point of failure for
every relay client: on that evening Pi-hole's upstreams (AdGuard over Quad9 DoH,
then `9.9.9.9`) were dead and `dig @172.17.0.1 example.com` timed out. When
TrueNAS is down, public names still resolve through the Freebox; `*.int` names do
not, and they all point to TrueNAS anyway.

Measured on 2026-12-01: the relay does answer `*.int` names from the Freebox
while Pi-hole is slow under TrueNAS IO load. The Freebox resolves them publicly,
so `hello.int.albandrieu.com` came back as its Cloudflare record `82.66.4.247`
(the WAN IP, whose `:443` refuses) in 4 of 5 `dig @172.17.0.1` queries, while
`dig @172.17.0.24` always answered `172.17.0.24`. A client that must reach a
`*.int` name reliably, such as a monitoring probe, resolves through Pi-hole
`172.17.0.24` directly: Gatus does (`apps/gatus/compose.yml`, `dns:`).

On TrueNAS the persistent resolver order is configured in **System -> Network ->
Network Configuration -> Settings**. Target:

```text
nameserver 172.17.0.1
nameserver 1.1.1.1
nameserver 1.0.0.1
```

Applied on 2026-11-30 with `midclt call network.configuration.update`
(`9.9.9.9` was still second). Public resolvers cannot resolve
`*.int.albandrieu.com` and must not precede the LAN relay.

Do not configure TrueNAS itself to use its locally hosted Pi-hole as its only
system resolver. Pi-hole runs on TrueNAS, so doing so would introduce a circular
boot/runtime dependency; the R7000 secondary and the public fallbacks break it.

### pfSense / Unbound (historical)

pfSense is retired since 2026-11-18: this section and the later pfSense ones
describe the previous path and its incidents. Until then, Unbound was the normal
LAN resolver. **DNS Forwarder/dnsmasq is not part of this
path.** Keep Unbound recursive mode enabled by leaving **Forwarding Mode disabled**.
The private zone is configured as a Domain Override:

```text
int.albandrieu.com -> 172.17.0.24
```

The generated Unbound configuration also contains `private-domain` and
`domain-insecure` handling for this split zone. **Outgoing Network Interfaces must
include the LAN path; the validated setting is `All`.** A previous `WAN`-only
setting caused Unbound to know the correct forwarder while timing out every query
to `172.17.0.24`. `unbound-control lookup` exposed the forwarder as `expired`.
Changing the outgoing interface policy to `All` and flushing the Unbound infra
cache restored the private path.

Useful layer-specific diagnostics are:

```bash
# Pi-hole authority / private records
dig +time=2 +tries=1 @172.17.0.24 sample.int.albandrieu.com A

# LAN resolver / Domain Override
dig +time=2 +tries=1 @172.17.0.1 sample.int.albandrieu.com A

# system resolver as applications actually see it
getent hosts sample.int.albandrieu.com

# Unbound runtime forwarding decision (on pfSense)
unbound-control -c /var/unbound/unbound.conf lookup sample.int.albandrieu.com
```

These checks deliberately test different layers and must not be collapsed into a
single `getent` result.

## Internal `*.int.albandrieu.com`

The repository-managed internal DNS publication path is:

```text
Traefik Docker labels
        |
        v
pihole-dns-sync
  DOMAIN_SUFFIX=int.albandrieu.com
  TARGET_IP=172.17.0.24
        |
        v
Pi-hole 172.17.0.24:53
        |
        v
sample.int.albandrieu.com -> 172.17.0.24
        |
        v
pfSense/Unbound Domain Override exposes that answer to LAN clients
        |
        v
Traefik :443 -> service container
```

Pi-hole owns host port `53/tcp` and `53/udp` on TrueNAS. Docker's embedded DNS is
used inside Docker networks and does not own the TrueNAS LAN `:53` listener.
AdGuard Home publishes its DNS port on host port `553`, for Pi-hole only.
Kubernetes/CoreDNS
is likewise a cluster service and is not the authority for this LAN private zone.

For example, `sample.int.albandrieu.com` and the **private** S3 endpoint
`s3.int.albandrieu.com` resolve to `172.17.0.24` on the private path. `pihole-dns-sync` derives private records from eligible Traefik
Docker labels. AutoXpose is not the authoritative publisher for this `*.int`
namespace.

The legacy Traefik Cloudflare companion explicitly excludes the `int`
subdomain tree so it must not publish `*.int.albandrieu.com` into public
Cloudflare DNS. AutoXpose must not be attached to services whose only Traefik
hostname is under `*.int.albandrieu.com`.

Public Cloudflare DNS entries under `*.int.albandrieu.com` are configuration
drift by default. Historical records created before the companion exclusion was
fixed must be inventoried and removed unless the service has a documented,
temporary direct-exposure exception. New public services must use a non-`.int`
hostname and an explicit Cloudflare Tunnel/Access or direct-ingress contract.

### DNS resilience

Incident de référence : [`incidents/2026-09-27-pfsense-dns-truenas-dependency.md`](pfsense/incidents/2026-09-27-pfsense-dns-truenas-dependency.md) documente le cycle de dépendance Talos → Pi-hole/TrueNAS révélé lors du reboot du 27 septembre 2026, ainsi que le retour au resolver LAN pfSense/Unbound `172.17.0.1`.

General LAN DNS availability must not depend on every query traversing Pi-hole.
pfSense/Unbound resolves public DNS independently and delegates only
`int.albandrieu.com` to Pi-hole. If Pi-hole or TrueNAS is unavailable, private
services hosted there are expected to be unavailable, but unrelated public DNS
must remain resolvable by Unbound/public fallback paths.

Because the current `*.int` Traefik endpoints normally converge on
`172.17.0.24`, a future resilience improvement may make pfSense/Unbound
authoritative for a small set of critical internal names using reviewed
`local-zone`/`local-data` or host overrides generated from the repository. Pi-hole
can then remain the dynamic synchronized publisher without being the only source
for critical infrastructure names.

### Verification contract

`scripts/ingress/verify-sample-exposure.sh` separates the layers intentionally:

1. direct Pi-hole DNS must resolve the private hostname to `172.17.0.24`;
2. pfSense/Unbound must return the same answer through its Domain Override;
3. the system resolver view is reported separately so resolver-order drift is
   visible;
4. internal TLS/SNI and FastAPI health are tested through Traefik;
5. public DNS, Cloudflare TLS and Cloudflare Access/Tunnel are tested separately.

Authoritative/split-DNS failures are blocking because they violate the private
namespace contract. Environment-dependent observations that do not invalidate
the architecture can be emitted as warnings rather than hiding the healthy
layers behind one generic failure.

### Garage exposure boundary

Garage has **one private S3 API** and **separate web/admin interfaces**.
The S3 route can remain enabled on the **LAN Traefik entrypoint**,
but must be denied at the public HAProxy frontend (and no public DNS
record or Tunnel ingress should publish that S3 hostname):

```text
s3.int.albandrieu.com   [PRIVATE, LAN]
  -> pfSense/Unbound -> Pi-hole private A:172.17.0.24
  -> TrueNAS Traefik :443 -> Garage S3 :3900

garage.albandrieu.com  [PUBLIC WEB UI, Access required]
  -> Cloudflare Tunnel -> cloudflared -> Garage WebUI :3909

garage-admin.albandrieu.com [SEPARATE ADMIN API, restrictive Access]
  -> Cloudflare Tunnel -> cloudflared -> Garage Admin :3903
```

The web UI and Admin API tunnel origins must be validated separately;
admin API publication must have a reviewed authorization policy.
**No public access to the S3 API is authorized.** For OpenTofu and
other clients, check LAN/private-network state operations before
removing a stray public DNS entry or changing pfSense routing.
Use path-style S3 addressing; public wildcard bucket DNS is not
required.

### S3 decision, evidence and remaining remediation (27 October)

The earlier docs that described a "temporary direct S3 public exception"
are superseded by the operator's explicit private-only decision.
The 27 October DNS observer reported `s3.int.albandrieu.com=present`
from public recursive resolvers, despite an earlier documented
Cloudflare DNS removal on 17 October. This is **evidence of current
public resolution**, not proof a new Cloudflare record exists:
confirm authoritative DNS and CNAME chain before removing anything.
Generated HAProxy has `acl s3` with no `http-request deny`, and
its generic `int` route forwards to Traefik. Deny the S3 Host on
`main_Web_HTTPS`, preserve LAN direct ingress and Garage WebUI,
then verify public-DNS and WAN-refusal independently.

OpenWebUI uses an outbound Cloudflare Tunnel without Traefik. Desired
canonical route in PR #273:
`openwebui.albandrieu.com -> Cloudflare Tunnel + Access -> cloudflared ->
172.17.0.24:31028`. The previously deployed
`open-webui.albandrieu.com` is a **legacy hostname**, to be retained until
the new DNS record, Tunnel public hostname, Access policy and browser flow
are proven. Changing Compose metadata does not change Cloudflare remotely.
See [the migration runbook](runbooks/openwebui-homeassistant-canonical-rename.md).

### Anti-pattern: hostname public tunnelé réécrit vers le LAN

Incident de référence :
[`incidents/2026-10-10-vaultwarden-public-split-dns.md`](./incidents/2026-10-10-vaultwarden-public-split-dns.md).

Le 10 octobre 2026, `vaultwarden.albandrieu.com` était correctement publié par
Cloudflare Tunnel vers `http://172.17.0.24:30032`, mais pfSense/Unbound
répondait `172.17.0.24` aux clients LAN pour ce même hostname public. TrueNAS
contactait donc `172.17.0.24:443` directement et recevait un `404`, tandis
qu'une workstation utilisant la résolution Cloudflare obtenait `200`.

Un hostname public appartenant à Cloudflare Tunnel ne doit pas être réécrit vers
une IP LAN simplement pour optimiser le chemin interne. Ce split-DNS bypass le
contrôle d'ingress public et peut diriger le client vers un port/frontend qui
n'implémente pas le même contrat.

Avant d'accuser Cloudflare ou l'application, comparer systématiquement :

```bash
getent ahostsv4 <hostname-public>
dig +short A <hostname-public> @172.17.0.1
dig +short A <hostname-public> @1.1.1.1
curl -sv https://<hostname-public>/... -o /dev/null 2>&1 |
  grep -E 'Trying |Connected to|< HTTP|server:|cf-ray:'
```

Si un accès LAN direct est souhaité, utiliser de préférence un nom distinct sous
`*.int.albandrieu.com` avec son propre contrat Traefik/service.

## Public `*.albandrieu.com`

There is not one universal publication mechanism for every public hostname.
The homelab currently has several exposure classes:

1. **Cloudflare Tunnel + Access** for services whose exposure contract says they
   are tunneled.
2. **Direct pfSense HAProxy -> Traefik** for deliberately direct hostnames.
3. **Cloudflare Tunnel + Access** for protected public services such as
   `fastapi-sample.albandrieu.com`, which maps to the private origin
   `http://172.17.0.24:8091`.
4. **AutoXpose -> Cloudflare DNS / NPM** for other Docker services explicitly
   assigned to AutoXpose ownership.
5. Legacy DDNS / Traefik Cloudflare companion services that remain in the
   Traefik stack and should be consolidated over time.

`cloudflared` is therefore not equivalent to "the DNS manager for all
`*.albandrieu.com`". A Cloudflare Tunnel can create/use DNS records for its
own tunnel hostnames, but direct HAProxy/Traefik hostnames still require a
normal DNS record pointing at the public edge.

## pfSense HAProxy

HAProxy does **not** create either public or internal DNS records. Its role is
request routing after DNS resolution:

```text
client -> resolved IP -> pfSense HAProxy :443 -> Traefik :443 -> service
```

For a direct public hostname intentionally using pfSense, the DNS record must
resolve to the pfSense WAN address and HAProxy must have a host ACL/backend path
that forwards the hostname to Traefik while preserving the HTTP Host.

`fastapi-sample.albandrieu.com` is no longer in that category: its target architecture
is Cloudflare Access -> Cloudflare Tunnel -> `http://172.17.0.24:8091`.

For a LAN-only `*.int.albandrieu.com` hostname resolving directly to
`172.17.0.24`, a LAN client can reach Traefik without traversing the WAN
HAProxy path. A public `*.int` record is forbidden by default. Any temporary
legacy exception must be declared explicitly, monitored as security debt and
migrated to a non-`.int` public hostname.

## Garage S3 and Vaultwarden legacy public-DNS retirement (2026-10-12)

The approved exception list now keeps only the deliberate Hello direct-ingress canary.
`s3.int.albandrieu.com` and `vaultwarden.int.albandrieu.com` are **not** approved for public DNS or WAN HAProxy/NAT exposure. Garage S3 still needs an internal `https://s3.int.albandrieu.com` LAN/VPN path, including OpenTofu callers.

A repository list change is **not** deletion of an existing Cloudflare DNS record, HAProxy frontend/backend, NAT rule or cached DNS result. Verify and retire the active public records/routes under separate reviewed changes; check OpenTofu state connectivity and rollback before any WAN routing changes. Use public DNS and an independent outside-in HTTP/SNI probe to confirm absence of exposure, while LAN FastAPI/TrueNAS TCP checks continue independent of `external=false`. Lack of a DNS answer alone does not prove a protected origin.

The observed S3 XML `AccessDenied` at `garage.albandrieu.com` means that hostname currently routes to an S3 API response. The declared WebUI is the separate `garage-webui` service on port 3909, while port 3903 is the Garage Admin API and 3900 is the S3 API. Audit Cloudflare Tunnel public hostname origin mapping before changing the displayed WebUI URL; do not presume that the Admin API hostname is a browser UI.


### Garage UI access policy and terminology (2026-10-13)

| Canonical service | Origin declared | Intended purpose | Exposure policy |
| --- | --- | --- | --- |
| Garage S3 API (`garage`) | `172.17.0.24:3900` | S3 object and bucket API, including state clients | LAN/VPN only |
| Garage Admin API (`garage-admin`) | `172.17.0.24:3903` | Garage administration REST API | Restricted; do not conflate with browser UI |
| Garage Web UI (`garage-webui`) | `172.17.0.24:3909` | Separate `khairul169/garage-webui` browser app | Temporarily reachable remotely with protection; eventually LAN/VPN only |

The user has confirmed that `https://garage-admin.albandrieu.com/` currently displays a browser UI, while `https://garage.albandrieu.com/` has returned an S3-style XML `AccessDenied`. This **does not establish the active Cloudflare Tunnel origin ports**. The declared configuration associates `garage-admin` with :3903 and `garage` with the WebUI :3909; compare actual Cloudflare public-hostname origin settings, deployment, and redirects before any rewrite. A UI response does not itself identify the backend origin.

Long-term, Garage Web UI should be private. Keep temporary remote access for now, preferably behind Cloudflare Access, until a reversible and convenient private-access mechanism (Tailscale/WireGuard or equivalent with least-privilege ACLs and MFA) is accepted. Preserve the independence of the S3 API and the Admin API; never assume private intent means proven lack of WAN access.

## Correction du split-DNS et contrôle des dérives — 15 novembre 2026

**Incident vérifié** : Pi-hole `172.17.0.24` répond avec
`sample.int.albandrieu.com A = 172.17.0.24` mais Unbound pfSense
`172.17.0.1` suit le DNS public Cloudflare sans A. Dans le GUI
`Services > DNS Resolver > Domain Overrides`, la liste est vide et
`unbound-control list_forwards` ne remonte pas de zone. Le redémarrage
a restauré la récursion publique mais pas le domaine privé.

Après la fusion de la PR #393, la recette `just pfsense-check` est sur
`master`. Une erreur `justfile does not contain recipe` signifie souvent
un checkout plus ancien ou une invocation dans un autre répertoire.
Vérifier `git branch --show-current`, `git status -sb`,
`git pull --ff-only` sur la bonne branche, puis `just --list`.
Les scripts sont exécutables directement sans Just.

### Réparation ciblée et idempotente

```bash
# Depuis un checkout contenant ce script ; lecture seule
bash scripts/pfsense/reconcile-split-dns.sh --check

# Modification explicite de la configuration native pfSense
bash scripts/pfsense/reconcile-split-dns.sh --apply

# Inventaire de dérive (lecture seule, non exhaustif)
bash scripts/pfsense/check-drift.sh --check
```

Raccourcis : `just pfsense-split-dns-check`,
`just pfsense-split-dns-apply` et `just pfsense-drift`.

Le correcteur utilise une seule session SSH native
`admin@172.17.0.1:9922`, exécute un contrôleur PHP via stdin
(sans déployer de script permanent sur pfSense), puis utilise
les mécanismes pfSense existants `config_get_path`,
`config_set_path`, `write_config` et `mark_subsystem_dirty`.
Le mode `--apply` exige que Pi-hole réponde directement pour
`sample.int.albandrieu.com`, refuse les conflits/duplicates,
les sélections sortantes personnalisées et les installations
de paquet en cours. Il crée seulement `int.albandrieu.com →
172.17.0.24` si absent et fait passer `outgoing_interface` de
`wan` à `all`. Le champ `forward_tls_upstream` est absent de
l'override ajouté (DNS classique sur 53 : pas de TLS implicite).
Il ne modifie ni DNS Forwarding général, ni
DNSBL, ni PF, ni Snort/CrowdSec. Après changement il relance
**uniquement Unbound** et teste le nom privé et la récursion
publique ; un résultat non vérifié ne peut être déclaré terminé.
Une nouvelle exécution ne modifie rien si la configuration converge.

### Portée exacte du contrôle de dérive

Le contrôleur `scripts/pfsense/check-drift.sh` compose les
vérifications existantes sans multiplier les moteurs :
1. configuration *et réponse* split-DNS ;
2. `diagnose-recover.sh --check-posture`
   (Snort/CrowdSec, Service Watchdog, profil mémoire, DNSBL,
   fonctions PHP-FPM, DHCP et seuils) ;
3. version pfSense, Boot Environment actif/prochain et versions
   de paquets ciblés ;
4. si `PFSENSE_DRIFT_BASELINE` désigne une sauvegarde `config.xml`
   connue bonne (hors Git, mode 600), un diff complet de la config
   live par `scripts/pfsense/config-drift.py` : règles et NAT, alias,
   HAProxy, VPN, certificats, interfaces et IPv6, DNS, syslog et
   toutes les autres sections. Les valeurs secrètes sont remplacées
   par une empreinte courte : un changement reste visible, la valeur
   jamais.

Sans `PFSENSE_DRIFT_BASELINE`, l'étape 4 est sautée et le contrôle
reste partiel. Aucune correction n'est automatique.
`PFSENSE_DESIRED_VERSION` (défaut `26.07`) sert uniquement à
signaler l'écart à l'objectif d'upgrade.
Le résultat est `SCOPED_BASELINE_CONVERGED`, `CONFIG_DRIFT_REQUIRES_REVIEW`
ou `INCOMPLETE_UNVERIFIED` ; aucun résultat d'un contrôle absent
ne doit être interprété comme conforme.

La configuration résolue actuelle provient de `default_clone`
(active `NR`), et l'incident du 13/11 décrit le rollback
de l'environnement 26.07 vers cet environnement.
Ne pas déclencher de changement de Boot Environment pendant la
réparation DNS.

## 2026-10-17 — Unbound private-zone regression and pfSense posture audit

Workstation SSH alias `home.albandrieu.com` resolves to user `admin`, port `9922`, identity `~/.ssh/id_ed25519`; `scripts/pfsense/audit-posture.sh` now defaults to this alias in SSH mode. Explicit `--ssh`, `--port`, `--api` and `--local` remain supported. The workstation successfully ran the read-only audit.

Operator's pfSense DNS Resolver entries:

| Host | Domain | Address | Comment |
| --- | --- | --- | --- |
| bitwarden | albandrieu.com | 172.17.0.24 | For bitwarden api intenal acces |
| vaultwarden | int.albandrieu.com | 172.17.0.24 | Override for internal use of vaultwarden |

These are **Host Overrides** (host + domain + IP), not the intended **Domain Override** forwarding all `int.albandrieu.com` queries to Pi-hole. Do not change the `vaultwarden` comment alone expecting zone forwarding, and do not delete either entry without validating its consumers. Confirm whether a separate Domain Override exists in the pfSense UI and the persisted configuration. Active generated Unbound configuration contains no `int.albandrieu.com` forwarding directive; `defectdojo.int.albandrieu.com` is resolved via public Cloudflare nameservers. Reestablish the canonical split zone only after checking Pi-hole upstream to avoid a forwarding loop. Do not publish DefectDojo publicly or add a WAN HAProxy route.

The 2026-10-17 read-only posture audit reported Unbound running, RSS 131604 KiB, available memory 212312 KiB, and kernel OOM evidence at 02:11:32 local time (`unbound` killed by memory reclaim). Native Unbound cache counters were ~4.97 MiB; they do not account for all process RSS. DNSBL loaded entries and RAM hot-swap guard remain WARN. The audit also reported **two separate FAIL checks**: missing pflow exporter domain 1 -> `172.17.0.24:2055` and domain 2 -> `162.159.65.1:2055`, with zero connected exporters. These are unrelated to DefectDojo DNS and should be tracked independently; do not alter pflow during DNS recovery. Zabbix agent remains stopped (WARN). No pfSense configuration change or restart was performed.

## 2026-10-17 23:33 — pfSense recovery accepted and configuration backups

Operator confirms that after changing DNS Resolver **Outgoing Network Interfaces** from `WAN` to `All` (while keeping Domain Override `int.albandrieu.com -> 172.17.0.24`), `dig @172.17.0.1` returned `172.17.0.24` for `defectdojo.int.albandrieu.com`, `vaultwarden.int.albandrieu.com`, and `hello.int.albandrieu.com`. This closes the immediate LAN DNS regression; a post-change memory/Unbound posture check remains prudent due to the prior OOM incident. Pi-hole returned an authoritative (`aa`) DefectDojo A record before the correction.

The operator made a pfSense XML backup (not stored in Git):

- `/media/backup/lab/infra/pfsense/2026-10/config-pfsense.albandrieu.com-20261017233344.xml`
- comparison: `/media/backup/lab/infra/pfsense/2026-09/config-pfsense.albandrieu.com-20260907184207-memory-optimized.xml`
- comparison: `/media/backup/lab/infra/pfsense/2026-09/config-pfsense.albandrieu.com-20260908172552-unbound-php-crash-pfsense-exporter-too-agressif.xml`

These backups can contain credentials, API tokens, certificates, and private keys. Never commit them or attach them to public CI logs. Compare locally using a redacted/semantic configuration diff, focusing on Unbound outgoing interfaces, Domain/Host Overrides, pfBlockerNG, and memory-related settings. Existence, integrity and contents of these local backup files have not been independently verified by the agent.

The operator also removed a public Cloudflare DNS record named `int.albandrieu.com`, which they had expected to behave as a wildcard. This change is distinct from the private pfSense Domain Override and must not be reversed for private services. A DNS record at `int.albandrieu.com` does not wildcard `*.int.albandrieu.com`; an explicit wildcard record would be needed for that public behavior, which is prohibited by the private-zone policy. The remaining public Hello exception must be reviewed separately. Re-run the Cloudflare DNS inventory to establish whether the prior unexpected record finding is cleared.

Cloudflare DNS configuration should be managed through reviewed OpenTofu/Terraform infrastructure as code, with imports of existing resources before changes, a read-only drift audit, least-privilege scoped API token sourced from a secret store, explicit protected exceptions, and CI `plan` without automatic `apply`. Never place Terraform state containing secrets in Git; use a protected remote backend. No Cloudflare API modification has been performed by this documentation update.

### Cloudflare inventory follow-up — 2026-10-17 23:39 CEST

Read-only `scripts/security/audit-public-int-dns.sh --check` returned exit 3, identifying exactly one unexpected record:

| Public Cloudflare record | Type | Target | Classification |
| --- | --- | --- | --- |
| `hello.int.albandrieu.com` | A | `82.66.4.247` | TEMPORARY-EXCEPTION (allowed) |
| `s3.int.albandrieu.com` | CNAME | `albandrieu.com` | UNEXPECTED (not allowlisted) |

Cloudflare record ID for the unexpected S3 alias: `8ed02a21a1b0b9e4cab48cea079962c7`. The operator has already removed the separate `int.albandrieu.com` record. **Do not add S3 to the public exceptions allowlist**: `config/public-int-dns-exceptions.txt` explicitly requires Garage S3 to remain internal. First inventory any external S3 clients and their dependencies, confirm internal `dig @172.17.0.1 s3.int.albandrieu.com A` and internal HTTPS/S3 operations, then remove the public CNAME through a reviewed change and rerun the audit. DNS publication does not by itself prove the S3 API is reachable through public ingress; test separately. No Cloudflare DNS record was modified by this documentation update.

### Cloudflare S3 cleanup accepted — 2026-10-17 23:42 CEST

Operator verified `dig +time=2 +tries=1 @172.17.0.1 s3.int.albandrieu.com A` returned `NOERROR` with `172.17.0.24` (TTL 0). They then removed the public Cloudflare CNAME `s3.int.albandrieu.com -> albandrieu.com`. A subsequent `bash scripts/security/audit-public-int-dns.sh --check` returned **exit=0, failed=0, warnings=1** with the expected finding `Only reviewed temporary public .int DNS exceptions remain`. This confirms the unexpected public `.int` record inventory is clean according to the audit's allowlist, not that every external ingress path has been independently penetration-tested. The temporary public Hello exception remains by policy. No further Cloudflare changes are needed for this specific finding. Evidence report: `/tmp/audit-public-int-dns-20261017-234223.697obp.log` (workstation-local, not checked into Git).
