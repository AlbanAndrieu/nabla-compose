# Entra ID MCP (mcpentra)

Read-only Microsoft Graph MCP over the homelab Entra Free tenant, for an **unattended agent**
(no human in the loop). Lokka runs in stdio behind `mcp-proxy` (bearer `MCP_PROXY_AUTH_TOKEN`),
LAN-only on `172.17.0.24:8018`, never routed by Traefik or Cloudflare.

## Server choice (checked 04/12/2026)

| Option                                                                             | Verdict                                                                                                                                                                                                                                                                |
| ---------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Microsoft MCP Server for Enterprise (`https://mcp.svc.cloud.microsoft/enterprise`) | **Deprecated**: renamed _Microsoft MCP Server for IT Admins_ (`https://mcp.svc.cloud.microsoft/admin`, Microsoft Learn updated 25/11/2026). Hosted by Microsoft and **delegated permissions only**: it needs a signed-in user, so it cannot serve an unattended agent. |
| Azure MCP Server (`@azure/mcp`)                                                    | Azure Resource Manager resources, not the Graph directory; 4.x still beta.                                                                                                                                                                                             |
| **Lokka** (`@merill/lokka`)                                                        | **Chosen**: app-only Graph access (certificate), stdio, self-hostable.                                                                                                                                                                                                 |

### Single-maintainer risk

Lokka is a community package with one main maintainer. Mitigations:

- version **and** tarball digest pinned in the `Dockerfile` (`LOKKA_VERSION`, `LOKKA_SHA256`);
  a new version is adopted only after reading the upstream diff and at least two weeks after
  publication (2.2.0, published 03/12/2026, was not taken);
- the base image is pinned by digest, `mcp-proxy` by version;
- defence in depth does not rely on Lokka: Graph itself refuses writes (application
  permissions below), the Lokka guardrails allow `GET` only, the container is read-only,
  without capabilities, with no telemetry and no token cache.

Residual: Lokka's transitive npm dependencies follow its semver ranges at build time.

## Graph permissions (least privilege)

Application permissions, admin consent, nothing else:

| Permission             | Why                                                                                       |
| ---------------------- | ----------------------------------------------------------------------------------------- |
| `User.Read.All`        | list and read users (UPN, account state)                                                  |
| `Group.Read.All`       | groups and memberships                                                                    |
| `Application.Read.All` | app registrations and service principals (credential expiry, owners, granted permissions) |

`Directory.Read.All` was dropped: no consumer in this repository or in nabla-openclaw documents
a need for roles, devices, domains or other directory objects. Sign-in and audit logs
(`AuditLog.Read.All`) need Entra ID P1 and are out of scope on the Free tenant.

## Credentials: certificate, no client secret

The runtime pipeline materializes only `/mnt/cpool/secrets/runtime/mcpentra/.env.secrets`
(root:root 600); it has no file-secret support. The PEM (certificate + unencrypted private key)
is therefore stored base64-encoded in the Vaultwarden field `MCP_ENTRA_CERTIFICATE_PEM_B64`
(item `nabla/prod/mcpentra`) and rendered as `CERTIFICATE_PEM_B64`. `entrypoint.sh` decodes it
into the tmpfs (`/tmp/cert/client.pem`, mode 600), unsets the variable, then starts `mcp-proxy`:
the key is never written to disk inside the container. As for any `env_file` value, the encoded
key is visible to `docker inspect` on TrueNAS (root only).

### Generate or rotate (every 90 days)

On the operator workstation, outside any repository, with Vaultwarden unlocked:

1. In a private temporary directory (`mktemp -d`, mode 700), create a self-signed RSA 4096
   certificate valid 90 days, CN `nabla-mcpentra`, unencrypted key
   (`openssl req -x509 -newkey rsa:4096 -sha256 -nodes -days 90`).
2. Upload **only the public certificate** to the app registration, keeping the previous one
   (`az ad app credential reset` with `--cert` and `--append`).
3. Export `MCP_ENTRA_CERTIFICATE_PEM_B64` as the base64 of the certificate followed by the key,
   then run `scripts/secrets/import_env_to_bitwarden.py --app mcpentra --apply --update-existing`.
4. Delete the temporary directory and unset the variable.
5. Materialize the runtime file, redeploy the App and check that the MCP answers.
6. Only then delete the previous certificate from the app registration
   (`az ad app credential delete` with its key id).
