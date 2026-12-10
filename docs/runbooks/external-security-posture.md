# Public attack surface: Nuclei, anti-spoofing, TCP and TLS

## Scope, provenance, limitations

- HTTP Nuclei inventory: config/security/external-attack-surface.txt.
- Email-apex inventory: config/security/public-mail-domains.json.
- Owned domains currently reviewed: albandrieu.com, albanandrieu.com,
  bababou.com. Enumerating their apex does not prove every outbound mail
  subdomain was checked. Do not add third-party fastapicloud.dev.
- Outside-in WAN: 82.66.4.247, explicitly scoped, not the internal LAN.
- No scans, remediation or permission changes are run from a PR.
- CODED is not SCANNED. A missing report or timeout is UNVERIFIED.

Nuclei (weekly/manual) is limited to HTTP panel/exposure/misconfiguration
templates. The GitHub artifact is now projected to hostname, severity,
template ID and matcher only. Raw curl commands, extracted environment
values, HTTP response content and URL paths must not enter a public artifact.
If projection rejects a finding, the upload fails closed.

The public DNS job runs read-only queries for SPF, DMARC (p, sp and pct),
configured DKIM selectors, MTA-STS DNS signal and SMTP TLS-RPT. Actual
message alignment, DKIM signing by each provider, and the MTA-STS HTTPS
policy are different tests. Missing DKIM selectors = UNVERIFIED, never PASS.
Before recommending p=reject or sp=reject, inventory legitimate sending
providers and review aggregate DMARC reports. For no-mail domains consider
null MX, SPF -all and DMARC reject after classification. No DNS changes.

The TCP/TLS job is intentionally manual because pfSense Netgate 1100
experienced severe eMMC and boot instability on 17 November 2026.
It scans only 36 common TCP ports of the reviewed WAN IP with Nmap
TCP connect and a low rate: no full 1-65535 scan, UDP, scripts,
aggressive probes or credentials. TLS uses a verified Python/OpenSSL
handshake on five reviewed public SNI names (443 and TrueNAS 7000).
Those checks do NOT constitute a complete cipher-suite evaluation.
A CDN or Access-protected endpoint may be measured instead of the origin.

## Next security probes: check metadata, not secret contents

Use Nuclei's bounded exposure/config templates for /.env, /.git/config,
terraform.tfstate, terraform.tfstate.backup, /metrics, /api,
/openapi.json, /swagger-ui/, /wp-login.php, /wp-admin/,
and /server-status. Before treating an HTTP 200 as a finding, test an
impossible path and distinguish the login portal / SPA fallback.
401/403 and Cloudflare Access redirects do not prove origin isolation.
Do not put response bodies, authenticated URLs, extracted .env or
Terraform state data into GitHub artifacts or public DefectDojo API calls.

## Deeper TLS and full port scan from an approved external vantage

With a separately installed, reviewed testssl.sh binary:

    ./testssl.sh --warnings batch --jsonfile manager-tls.json manager.albandrieu.com:443
    ./testssl.sh --warnings batch --jsonfile truenas-tls.json truenas.albandrieu.com:7000

Qualys SSL Labs: https://www.ssllabs.com/ssltest/
Use the public hostname's standard HTTPS port, with the private-results
option where available; it must not be assumed to assess :7000.
Keep raw reports encrypted/private with short retention.

After replacing/stabilizing Netgate, an authorized outside-in full
inventory can use:

    nmap -sT -Pn -n --max-retries 1 --max-rate 10 -p- \
      --host-timeout 2h -oX full-wan-ports.xml 82.66.4.247

The 36-port scan is an initial inventory, not proof that the other
65,499 TCP ports are closed. Compare with pfSense/NAT/HAProxy baselines.

## OSS options

Prowler: AWS/Azure/GCP/Kubernetes CSPM, most appropriate Wiz-like OSS pilot.
Kubescape: Talos/Kubernetes-specific posture and misconfiguration.
OpenEASD or reNgine: outside-in EASM orchestration.
Greenbone Community Edition: vulnerability scanning (not a full CNAPP).
Amass, Subfinder, httpx, Naabu, Nmap, Nuclei, testssl.sh and
Global Cyber Alliance Domain Security Scanner / checkdmarc supply the
individual discovery, DNS, TLS and email checks. Nothing is installed
or deployed automatically by this runbook.

## Manual bounded disclosure-path proof

The workflow_dispatch TCP/TLS job also performs an unauthenticated HTTPS
HEAD-only probe on the reviewed virtual hosts for .env, .git, Terraform
state, Prometheus /metrics, OpenAPI, WordPress login and common admin paths.
It never sends a GET, follows redirects, reads bodies or uses credentials.
A negative-control missing path helps distinguish SPA fallback 200 from a
path needing review. Results are classifications, not proof of leaked secrets.

## Manual workflow dispatch scope

Choose `scan_profile=mail` (the safe default), `nuclei`, `network`, or
`all`. The schedule executes only mail and Nuclei; no TCP/port scan is
scheduled. Choosing `network` avoids Nuclei's HTTP workload while the
Netgate remains unstable. A combined `all` run requires deliberate operator
selection and is not the safe default.

## H13 — attribution des campagnes externes (préparation du déploiement, 08/12/2026)

**Contrat canonique :** `scripts/security/scan_attribution.py` (unitaires :
`python3 -m unittest discover -s tests -p 'test_scan_attribution.py'` puis
`python3 -m unittest discover -s tests -p 'test_ctem_tls_audit.py'`).
Pour les sondes HTTP autorisées, les requêtes portent :

```http
User-Agent: Nabla-Security-Scan/1.0 (nabla-compose; nuclei)
X-Nabla-Scan: nabla-compose/nuclei/<github_run_id>
```

La syntaxe est `nabla-compose/<outil>/<run>` ; les autres dépôts réutilisent
`nabla-site-alban/<outil>/<run>` et `nabla-site-bababou/<outil>/<run>`.
Les valeurs du run proviennent de `GITHUB_RUN_ID` (chiffres seulement) ou,
sur Workstation autorisée, de `NABLA_SCAN_RUN_ID=manual-CHG123`.
Un identifiant manquant ou contenant des caractères de contrôle est refusé
par le helper. Ne jamais mettre de secret, adresse interne, token ou nom de
personne dans les marqueurs.

- **Nuclei** : `-H` dans le job HTTP déjà existant ; les sondes DNS n'ont
  pas d'en-tête HTTP.
- **HEAD** : `urllib.request.Request` conserve `HEAD`, le périmètre revu
  et la non-redirection ; il ajoute seulement les deux en-têtes.
- **testssl.sh 3.2** : `--user-agent` et `--reqheader` sur les contrôles
  HTTP ; l'option `-h` active explicitement une vérification d'en-têtes HTTP
  sur les HTTPS publics déjà approuvés pour rendre le marqueur observable.
  Les négociations TLS, SNI, ALPN et ClientHello restent sans marqueur HTTP.
  Aucun changement de suites ni de politique TLS ; preuve live `NOT_RUN`.
- **httpx ProjectDiscovery** : le helper fournit `scan_httpx_args()` pour
  une future campagne explicitement approuvée ; **aucun job httpx ajouté**.
- **ssh-audit / Nmap / pqcscan** : aucun en-tête HTTP possible dans le
  protocole natif. `run-lan-ssh-audit.py` écrit un `scan_run_ref` facultatif
  et l'instant de l'audit dans le reçu privé ; pour le serveur, corréler
  IP source réelle, port, horodatage UTC, cible et ID du run via les logs
  sshd/firewall. Ne pas modifier le banner SSH pour le déguiser en en-tête.

**Sécurité :** l'en-tête est **falsifiable** et ne doit JAMAIS suffire à
autoriser un scan, passer le WAF, désactiver CrowdSec, ZAP ou du rate limiting,
ni qualifier une alerte en faux positif. Une reconnaissance fiable requiert
la concordance `run/SHA/heure/egress IP`, la portée validée et la source
GitHub Actions/Workstation autorisée. Vérifier si Vercel/Cloudflare/Traefik
conservent réellement cet en-tête dans les logs ; sinon statut `NOT_RUN`.

**Déploiement :** code en PR Draft uniquement ; aucun déclenchement de scan
ni changement des pipelines de réception en Production. Recette : tests
hermétiques, revue CI exact-SHA, exécution manuelle sur une cible contrôlée,
observation du log et corrélation des événements WAF/SIEM avec le reçu.

La corrélation **hors ligne** entre le marqueur HTTP et les événements
WAF/SIEM est décrite dans [CTEM — corrélation des scans reconnus](ctem-scan-log-correlation.md).
Elle génère uniquement des agrégats privés et ne certifie pas la légitimité
du trafic. Export des journaux, réception et déploiement : **NOT_RUN**.

## Parité avec Bababou #307 — préflight et attribution (09/12/2026)

La [PR Bababou #307](https://github.com/AlbanAndrieu/nabla-site-bababou/pull/307),
déjà fusionnée, fournit la règle fail-closed avant les scans coûteux et les
en-têtes d'identification ZAP. Ici le même comportement est adapté **sans
modifier les budgets ni élargir le périmètre**.

- **Nuclei HTTP** : avant le scan multi-cible existant (20 req/s, concurrence
  10), chaque URL HTTPS déjà autorisée doit répondre en 2xx, sans redirection,
  HTTP 402/429, challenge Vercel/Cloudflare, Retry-After ni WWW-Authenticate.
  Timeout 5 s connexion / 12 s total par cible ; aucun suivi des redirections.
  Les en-têtes sont conservés dans un fichier temporaire privé, détruit même
  sur erreur, jamais dans l'artefact. **Un seul blocage → ensemble du scan
  NOT_RUN/INCOMPLETE**, jamais zéro finding ou un statut DOWN de l'application.
  Les mêmes `User-Agent` et `X-Nabla-Scan` sont transmis par curl et Nuclei.
- **ZAP privé** : le Replacer porte `nabla-compose/zap/manual-<run>` et
  `Nabla-Security-Scan/1.0`. L'identifiant de run est non secret, extrait de
  l'archive privée, et vérifié avant l'appel Replacer. Extension absente ou
  refus : démarrage rejeté. Le débit 1 rps, l'opt-in et la conservation des
  rapports complets sur TrueNAS restent inchangés.
- **HEAD et testssl** : les adaptateurs HTTP existants conservent leurs
  marqueurs ; les tests TLS natifs restent sans en-tête applicatif.
- **httpx** : adaptateur préparé, aucun job lancé automatiquement.
- **ssh-audit, pqcscan, Nmap, Amass et checkdmarc** : pas d'en-tête
  HTTP dans les sondes natives ; corréler reçu, date UTC, SHA, IP source et
  périmètre vérifié. **Prowler, Opengrep et Trivy** : mêmes preuves d'exécution
  locales/SARIF/OCSF, sans modifier des appels API tiers en faux HTTP DAST.

Le marqueur `X-Nabla-Scan` est falsifiable : ne jamais s'en servir comme
allowlist Cloudflare, exception CrowdSec ou bypass WAF. Un succès du préflight
ne prouve pas qu'un scan complet aura lieu. Le résultat réel et l'attribution
dans les journaux Cloudflare/Traefik/ZAP restent `NOT_RUN`.

**Tests offline :** `python3 -m unittest tests.test_nuclei_preflight_contract
tests.test_scan_attribution tests.test_external_attack_surface_contract
tests.test_zap_private_pipeline -v`.
