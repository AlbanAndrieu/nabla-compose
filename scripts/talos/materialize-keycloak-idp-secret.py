#!/usr/bin/env python3
"""Fill the Secret secrets-source/keycloak-idp, copied by ESO to keycloak/keycloak-idp (H16).

Sources (Vaultwarden, through `bw-session run`):
  nabla/prod/keycloak-entra-broker  KEYCLOAK_ENTRA_{TENANT_ID,CLIENT_ID,CLIENT_SECRET}
                                    (scripts/entra/mint-keycloak-broker-secret.py)
  nabla/prod/keycloak-github-idp    KEYCLOAK_GITHUB_{CLIENT_ID,CLIENT_SECRET}
                                    (GitHub OAuth App, created by the owner)
and the owner's GitHub e-mail (public profile, else verified primary), which the
realm user albanandrieu needs so a brokered login links to it.

An IdP whose item is missing stays disabled. Values go to `kubectl apply
--server-side` on stdin: never argv, output or a last-applied annotation.

  bw-session run python3 scripts/talos/materialize-keycloak-idp-secret.py          # check
  bw-session run python3 scripts/talos/materialize-keycloak-idp-secret.py --apply
Then re-import the realm: scripts/talos/apply-keycloak-config.sh --apply
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

GUID = re.compile(r"^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")
IDPS = {
    "ENTRA": ("nabla/prod/keycloak-entra-broker", ("TENANT_ID", "CLIENT_ID", "CLIENT_SECRET")),
    "GITHUB": ("nabla/prod/keycloak-github-idp", ("CLIENT_ID", "CLIENT_SECRET")),
}


def run(*args: str, stdin: str | None = None) -> str:
    # Fixed bw/gh/kubectl argv built here, no shell; secrets only travel on stdin/stdout.
    result = subprocess.run(args, input=stdin,  # noqa: S603
                            check=False, capture_output=True, text=True)
    if result.returncode:
        # 05/12: a bare CalledProcessError hid why kubectl failed. stderr names the
        # error (context, TLS, RBAC), never the stdin payload.
        tail = "\n".join(result.stderr.strip().splitlines()[-5:])
        sys.exit(f"{' '.join(args[:2])} failed (exit {result.returncode}): {tail}")
    return result.stdout.strip()


def item_fields(name: str) -> dict[str, str]:
    items = [i for i in json.loads(run("bw", "list", "items", "--search", name)) if i["name"] == name]
    if not items:
        return {}
    return {f["name"]: f["value"] for f in items[0].get("fields") or [] if f.get("value")}


def check_entra(values: dict[str, str]) -> None:
    """H16 (19/12) : refuser, avant toute écriture, un tenant ou client ID non explicite.

    Un GUID est exigé (jamais organizations/common/consumers) et, si
    ENTRA_NABLA_TENANT_ID est exporté, il doit être celui de l'item Vaultwarden.
    """
    tenant, client_id = values["KEYCLOAK_ENTRA_TENANT_ID"], values["KEYCLOAK_ENTRA_CLIENT_ID"]
    if not GUID.match(tenant) or not GUID.match(client_id):
        sys.exit("refusé : KEYCLOAK_ENTRA_TENANT_ID et KEYCLOAK_ENTRA_CLIENT_ID doivent être des GUID explicites")
    expected = os.environ.get("ENTRA_NABLA_TENANT_ID", "")
    if expected and expected.lower() != tenant.lower():
        sys.exit(f"refusé : l'item Entra vise le tenant {tenant}, attendu {expected}")


def collect() -> tuple[dict[str, str], list[str]]:
    data: dict[str, str] = {}
    report = []
    # Keycloak's GitHub provider uses the public profile e-mail first, and only
    # calls /user/emails (verified primary) when it is empty: mirror that order.
    email = json.loads(run("gh", "api", "user")).get("email")
    if not email:
        primary = [e["email"] for e in json.loads(run("gh", "api", "user/emails"))
                   if e.get("primary") and e.get("verified")]
        email = primary[0] if len(primary) == 1 else ""
    if not email:
        sys.exit("no GitHub e-mail: cannot bind the owner user")
    data["KEYCLOAK_OWNER_EMAIL"] = email
    for idp, (item, keys) in IDPS.items():
        fields = item_fields(item)
        values = {f"KEYCLOAK_{idp}_{k}": fields.get(f"KEYCLOAK_{idp}_{k}", "") for k in keys}
        ready = all(values.values())
        if idp == "ENTRA" and ready:
            check_entra(values)
        data[f"KEYCLOAK_{idp}_ENABLED"] = "true" if ready else "false"
        if ready:
            data.update(values)
        report.append(f"{idp.lower()}: {'enabled' if ready else 'disabled (item ' + item + ' missing or incomplete)'}")
    return data, report


def main() -> int:
    # Same precedence as scripts/talos/lib/client-config.sh: never the ambient
    # KUBECONFIG (05/12: ~/.kube/config without context -> localhost:8080).
    operator = Path(os.environ.get("NABLA_TALOS_CONFIG_DIR", Path.home() / ".config/nabla/talos")) / "kubeconfig"
    os.environ["KUBECONFIG"] = os.environ.get("NABLA_TALOS_KUBECONFIG") or (
        str(operator) if operator.is_file() and operator.stat().st_size else os.environ.get("KUBECONFIG", ""))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write the Secret")
    args = parser.parse_args()
    data, report = collect()
    print("\n".join(report))
    if not args.apply:
        print("CHECK ONLY: Secret keycloak-idp not written. Re-run with --apply.")
        return 0
    secret = {
        "apiVersion": "v1",
        "kind": "Secret",
        "type": "Opaque",
        "metadata": {"name": "keycloak-idp", "namespace": "secrets-source",
                     "labels": {"app.kubernetes.io/part-of": "keycloak"}},
        "stringData": data,
    }
    print(f"kubeconfig: {os.environ['KUBECONFIG']}")
    run("kubectl", "apply", "--server-side", "--force-conflicts",
        "--field-manager=materialize-keycloak-idp", "-f", "-", stdin=json.dumps(secret))
    print(f"Secret secrets-source/keycloak-idp written ({len(data)} keys, values not shown)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
