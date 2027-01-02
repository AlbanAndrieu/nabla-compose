# Historical pfSense API and observer identities — verify before use

## REST API v2 authentication

FastAPI Sample production uses two dedicated identities over shared transport defaults:

- base URL: `PFSENSE_API_URL`;
- posture key: `PFSENSE_POSTURE_API_KEY`;
- security/Snort key: `PFSENSE_SECURITY_API_KEY`;
- TLS verification: `PFSENSE_API_VERIFY_SSL`, default `true`;
- optional per-identity URL/TLS overrides: `PFSENSE_POSTURE_API_URL`, `PFSENSE_POSTURE_API_VERIFY_SSL`, `PFSENSE_SECURITY_API_URL`, `PFSENSE_SECURITY_API_VERIFY_SSL`;
- authentication header: `X-API-Key`;
- JSON response header: `Accept: application/json`.

The historical generic `PFSENSE_API_KEY` was removed from FastAPI Cloud on 2026-09-02 after both dedicated identities were validated. FastAPI Sample may temporarily retain code-level migration fallback, but do not recommend restoring the generic shared key or merging the two privilege sets.

Never print, echo, commit or paste either dedicated API key into diagnostics.

### Prometheus exporter identity

TrueNAS Prometheus uses a separate pfSense service identity,
`pfsense_exporter`, with only:

```text
GET /api/v2/status/system
GET /api/v2/status/gateways
GET /api/v2/status/services
```

The corresponding steady-state privilege IDs are:

```text
api-v2-status-system-get
api-v2-status-gateways-get
api-v2-status-services-get
user-config-readonly
```

Do not reuse `fastapi_posture`, `fastapi_security`, an admin key, or the
write-capable observability operator key for this exporter.

Repository lifecycle:

```bash
scripts/pfsense/diagnose-recover.sh --check-identities
scripts/pfsense/diagnose-recover.sh --prepare-key-rotation exporter
scripts/pfsense/diagnose-recover.sh --finalize-key-rotation exporter
```

Runtime validation on TrueNAS:

```bash
sudo bash scripts/truenas/diagnose-pfsense-exporter-auth.sh
```

The runtime preflight sends exactly one request and suppresses the key and
response body. HTTP 401 means the key is rejected. HTTP 403 means the key
authenticated but endpoint privilege, REST API Access List or Allowed
Interfaces policy still denies the request.

### Posture/liveness identity

Use the posture key for the lightweight liveness endpoint:

```csh
curl -fsS \
  -H "X-API-Key: $PFSENSE_POSTURE_API_KEY" \
  -H 'Accept: application/json' \
  "$PFSENSE_API_URL/api/v2/system/version" | jq .
```

Do **not** use `/api/v2/status/system` as the synchronous FastAPI liveness gate. It collects live platform, BIOS, temperature, CPU/load, memory, swap and filesystem information and can exceed a short health timeout. Use it only for on-demand detailed diagnosis.

Validated posture endpoints:

```text
GET /api/v2/system/version
GET /api/v2/status/services
GET /api/v2/services/dns_resolver/settings
GET /api/v2/system/dns
```

Example:

```csh
foreach path ( \
  /api/v2/system/version \
  /api/v2/status/services \
  /api/v2/services/dns_resolver/settings \
  /api/v2/system/dns \
)
  echo "=== $path ==="
  curl -fsS \
    -H "X-API-Key: $PFSENSE_POSTURE_API_KEY" \
    -H 'Accept: application/json' \
    "$PFSENSE_API_URL$path" | jq .
end
```

The posture account should receive `403` for `GET /api/v2/diagnostics/table?id=snort2c`; that negative test proves privilege separation.

### Security/Snort identity

The security identity should have only the GET privilege required for:

```text
GET /api/v2/diagnostics/table?id=snort2c
```

Read-only check:

```csh
curl -fsS \
  -H "X-API-Key: $PFSENSE_SECURITY_API_KEY" \
  -H 'Accept: application/json' \
  "$PFSENSE_API_URL/api/v2/diagnostics/table?id=snort2c" | jq .
```

Do not grant or use DELETE/POST/PATCH/PUT for runtime monitoring. Keep pfSense REST API global read-only mode enabled during normal operation.

If the certificate is expected to be publicly trusted, keep verification enabled. Use `-k` only as a temporary diagnostic to distinguish CA/hostname failures from transport/API failures; never make insecure verification the permanent fix.

For API mutations explicitly requested by the user, first inspect the API's current schema/documentation and read the existing object. Never infer a POST/PATCH/DELETE payload from a GET response alone. Preserve a rollback path and re-read the resource after the change.

## FastAPI Sample observer

The external observer can be checked from any workstation:

```bash
curl -fsS https://fastapi-sample.fastapicloud.dev/healthz | jq '.checks.pfsense'
curl -fsS https://fastapi-sample.fastapicloud.dev/api/homelab/health \
  | jq '.pfsense.dns | {configured, reachable, policy_state, error_stage, ingress_block, security_filters}'
curl -fsS https://fastapi-sample.fastapicloud.dev/api/homelab/status \
  | jq '.providerCredentials | {pfsense, pfsense_security}'
```

Interpret external reachability separately from security policy. The current contract is source-aware:

- FastAPI Cloud production is expected to reach `7000` and `10443`;
- approved administration sources may reach them as documented;
- generic untrusted Internet origins must be denied.

A successful FastAPI Cloud probe proves only the approved positive path. It does not prove that unrelated Internet sources are blocked.
