# H13 — Scan parity: common contract and OSS reuse

The canonical HTTP v1 fixture is [http-preflight-v1.json](../../tests/fixtures/security/http-preflight-v1.json).
It contains 38 synthetic cases, SHA-256 `4659fb6d423f0dec2e1d400c25cf234790fbcdfc386296b54598769fb0843007`.
Run `python3 -B tests/test_http_preflight_vectors.py` offline. The three
policy modes are exact200, 2xx and preview. Compose's existing Cloudflare
Access closed-door classification is separate (exit 10, not scanned).
No header authorizes traffic or proves coverage. Do not copy credentials,
unredacted reports or production response bodies into fixtures.

## Ownership and refactoring

- Compose owns canonical vectors and scanner scope; Site Alban/Bababou
  and FastAPI consume an immutable revision and validate byte parity.
  No downloading or executing arbitrary upstream code in CI.
- Keep existing scanner binaries and their native report formats. Isolate
  target allowlists, bounded execution, report projection, provenance and
  policy decisions. Reuse shared functions only where protocol semantics
  agree. A positive preflight is not a successful scan.
- Keep correlation separate from completion; require independent run
  identity, attempt, SHA, coverage, freshness and report digest. No stale
  fallback after a failed newer observation.

## Reuse candidates (no new installation)

| Common goal | Established OSS to reuse | Decision |
| --- | --- | --- |
| HTTP probes | [curl](https://github.com/curl/curl), [httpx](https://github.com/projectdiscovery/httpx) | Keep curl preflight, use existing httpx only if approved; neither knows our access policy |
| HTTP DAST | [Nuclei](https://github.com/projectdiscovery/nuclei), [ZAP](https://github.com/zaproxy/zaproxy) | Retain complementary existing profiles, avoid extra scans |
| Schema validation | [jsonschema](https://github.com/python-jsonschema/jsonschema), [Ajv](https://github.com/ajv-validator/ajv) | Evaluate JSON Schema 2020-12 in test gates, no new runtime service |
| Generative tests | [Hypothesis](https://github.com/HypothesisWorks/hypothesis), [fast-check](https://github.com/dubzzz/fast-check) | Evaluate deterministic property tests alongside fixed vectors |
| Policy | [OPA](https://github.com/open-policy-agent/opa) | Evaluate CLI Rego only after proving parity; no daemon |
| TLS/SSH/DNS/cloud | [testssl.sh](https://github.com/testssl/testssl.sh), [ssh-audit](https://github.com/jtesta/ssh-audit), [checkdmarc](https://github.com/domainaware/checkdmarc), [Prowler](https://github.com/prowler-cloud/prowler) | Keep native evidence; specialized tools have narrower adoption |
| Vulnerability/SBOM | [Trivy](https://github.com/aquasecurity/trivy), [DefectDojo](https://github.com/defectdojo/django-DefectDojo), [Dependency-Track](https://github.com/DependencyTrack/dependency-track) | Reuse existing deployment and SARIF/CycloneDX, no duplicate database |
| Provenance and telemetry | [Sigstore](https://github.com/sigstore/cosign), [OpenTelemetry](https://github.com/open-telemetry/opentelemetry-collector) | Evaluate private verification and existing telemetry; no public log publication of private data |

Popularity is a selection signal, not proof of majority adoption. Verify
license, maintenance, pinned version and operational cost before adding
a dependency. No commercial add-on or parallel service required.

## Acceptance

1. Run existing Nuclei contracts and shared vectors locally.
2. Add scope parity for SSH/TLS/DNS/cloud; exact targets, no duplicates,
   invalid report or timeout must remain incomplete. Preserve distinct
   findings and execution status.
3. Reconcile existing TLS/PQC artifact bundle with its private collector.
4. Integrate consumers and existing H13 gates, then Workstation L2/L3.
5. Authorized receipt only: real scans, artifact pull, DefectDojo,
   FastAPI/CTEM. No deployment, import, scanner trigger or WAF change here.

## TLS/PQC acceptance increment (2026-12-12)

- The existing public TLS targets are unchanged. The shared PQC contract checks the native 0.8.0 envelope, unique exact target identities, boolean support and groups from [the pinned upstream group table](https://github.com/anvilsecure/pqcutils/blob/0.8.0/support/tls_groups.json). A negative supported flag with empty groups is an observed finding, not an execution failure; missing targets, duplicate keys, unknown groups, timeouts and invalid reports are incomplete.
- Producer and collector share `scripts/security/pqc_tls_contract.py` and the existing private I/O module. The runner writes an exclusive 0600 receipt; incomplete runs exit 3 and do not claim zero findings. No extra scan or new dependency.
- The collector accepts the legacy single TLS member (TLS evidence only) and the existing exact TLS/PQC bundle. A companion must match the GitHub run ID and full scope. Unexpected files, duplicate ZIP names and invalid or incomplete companion reports are refused. No fallback to a previous successful run. The whole job remains fail-closed if either scanner fails; independent TLS/PQC coverage projection is a future contract change.
- Run `python3 -B tests/test_pqc_tls_contract.py -v` plus existing crypto/CTEM tests. L2/L3, pinned binary format in live execution, GitHub artifact retrieval and private dashboard acceptance remain NOT_RUN. No authorization, negotiation or compliance certification is inferred.

## Cross-repository convergence — 2026-12-13

Compose owns scanner report schemas, import allowlists, provenance and
DefectDojo reconciliation. FastAPI is a producer and an OWNER read-model,
not a remote validation API for CI. Keep producer-side fail-closed checks
before artifact publication and independent consumer trust-boundary checks;
share their implementation by immutable, reviewed offline tooling where
profiles agree. Do not copy entire validators or introduce a network service.

- Native FastAPI image staging and import now share the same Compose profile;
  valid zero-finding reports may be observed but not imported by this path.
  The existing FastAPI producer must still prevent publication of raw secrets.
- [Alban #390](https://github.com/AlbanAndrieu/nabla-site-alban/pull/390)
  is merged. Its HTTP v1 vectors are the starting point for Bababou parity,
  retaining Bababou's 2xx policy and authenticated ZAP/OIDC boundary.
- Bababou's real workflow is `master-dast.yml` (Production DAST), not
  `production-dast.yml`. It emits `zap-production-safe-<run_id>` containing
  minimized SARIF, HTML and summary; the shared collector currently accepts
  only the one-member `zap-production-report/report_json.json` profile.
  Do not reinterpret Bababou SARIF as native XML, invent an affected URL,
  widen the import allowlist or accept raw ZIP members. Converge on an
  explicitly reviewed shared producer profile before enabling ingestion;
  retain MEDIUM/HIGH for Bababou presentation and HIGH-only import policy.
- Migrate FastAPI's historical LAN import CLI only after all native report
  profiles, private receipt checks, LAN TLS/RBAC and call sites are covered
  by the Compose importer. Until then retain it; no second scheduler.
  Move SARIF baseline aggregation to Compose before replacing the FastAPI
  raw-baseline reader with a bounded aggregate/receipt contract. Keep API
  authorization, shape/freshness checks and fail-closed projection in FastAPI.
- Distribution candidate: reviewed versioned offline CLI and shared CI
  entrypoint pinned to an immutable revision, with the 38-vector corpus
  and report fixtures; no download at scanner runtime, no new daemon.
  Preserve native scanner gates, profiles, credentials and artifact names
  until migration tests and private import/reimport acceptance pass.

Acceptance: offline shared collector and import-policy tests, producer
parity for all three repos, then approved TrueNAS receipt and negative
RBAC checks. No live scan, import or deployment in this change.

## H13 — CLI commune approuvée le 13/12/2026

- Compose maintient une seule CLI offline versionnée, `scripts/security/scan-contract.py`, réutilisant les validateurs HTTP, OASIS SARIF et DefectDojo existants. Distribuer un bundle de sources revu et épinglé par SHA, sans téléchargement à l'exécution ni dépendance FastAPI/TrueNAS en CI. Ne pas recopier le moteur dans chaque dépôt.
- Alban, Bababou et FastAPI convergent vers CodeQL et Semgrep (OpenGrep pilote, pas de second scan identique), BetterLeaks, Trivy, CycloneDX, Nuclei et ZAP selon leur périmètre. Vérifier CodeQL Default Setup avant Advanced Setup ; conserver la confidentialité et les gates natives.
- SARIF 2.1.0 OASIS pour SAST et projection DAST/SCA quand supportée ; garder le rapport natif et CycloneDX pour les parseurs spécialisés, un seul import par Test stable. Pas de SARIF brut public ni de conversion fictive des emplacements. Précontrôle HTTP sur le corpus 38 cas avec profil explicite exact200/2xx/preview ; OIDC et Cloudflare Access ne doivent pas être contournés.
- Un seul collecteur et importeur Compose, mêmes contrôles de provenance, empreinte, allowlists, RBAC et reçus pour tous les producteurs ; migrer Bababou ZAP/Nuclei puis FastAPI LAN. FastAPI ne reçoit que les agrégats/observations à exposer sous ACL. Retirer les anciens validateurs après parité et recette, jamais avant.
- Recette : tests du CLI et du schéma officiel épinglé, adoption des trois consommateurs, preuve d'import/réimport et non-duplication, échec/absence/scan partiel distincts. Aucune nouvelle campagne, Cron ou activation d'import dans ce lot.

### ZAP native import projection — 13/12

CLI 1.1 adds `zap-project`: same allowlisted HIGH-only profile for both sites, raw JSON read from a private file and exclusive 0600 output. Producer and collector share the canonical projection validator; only rule IDs and approved origins pass. The existing minimized JSON artifact remains `zap-production-report/report_json.json`; SARIF MEDIUM/HIGH remains separate for presentation and must not be reimported. No scanner, network, token or import in this CLI. A valid empty alerts array is non-actionable, an empty site set/malformed report is rejected. Consumers must migrate their existing producer and retain privacy/coverage gates; deployment and live import NOT_RUN.

## Workstation receipt — 13/12/2026

Operator-supplied workstation evidence: Compose #603 squash `60862754`;
24 tests / 130 subtests with the pinned OASIS schema, and 152 tests / 162
subtests for CTEM/DefectDojo/ZAP/attribution. Without schema: 3 skipped,
not accepted. Alban CodeQL Default Setup configured (actions, JS/TS,
Python, Ruby); no Advanced Setup required. Consumer pins must remain
ancestors of master, not transient PR tips. See Alban #397 and Bababou #320.

CLI 1.2 shares the SARIF run identity/structural guard with the existing
CodeQL parser gate (all runs must match, explicit results, failed invocation
rejected). Full OASIS schema validation still requires the pinned schema;
absence of invocation metadata is not proof of completion. Independent
trusted run receipt and confidentiality review remain mandatory. Sparse
checkout for SARIF/CodeQL needs the new sarif_report_contract.py module;
HTTP-only callers are unaffected because loading is lazy.

**CodeQL admission: BLOCKED pending live read-only parser/RBAC receipt.**
Existing Compose/FastAPI allowlist stays unchanged; Alban/Bababou are not
authorized by this change. Operator should export only installed test-type
names and ID, instance version, dedup configuration and separate engagement
identities via authorized LAN read-only access. Confirm exact parser and
source-only private SARIF before a separate policy PR; do not silently fall
back to generic SARIF or enable a second Test. Never transfer raw source
snippets, private paths or personal data into GitHub artifacts.

**Provenance:** existing report SHA/run-ID markers are not commit attribution
in DefectDojo. Before adding commit_hash/build_id/branch_tag, bind exact
trusted master run metadata to the staged report digest and preserve pending
markers across retries; no backfill of unknown provenance. Verify installed
API field support. Keep close_old_findings=false until a complete comparable
scan and independently verified fix/reopen/dedup acceptance exist. No import,
scan, deployment or closure authorized. Runtime NOT_RUN.
