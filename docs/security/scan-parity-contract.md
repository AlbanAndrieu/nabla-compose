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
