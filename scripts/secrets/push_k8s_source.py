#!/usr/bin/env python3
"""H16 option B : pousse des éléments Vaultwarden vers le namespace Talos `secrets-source`.

Lancer via `bw-session run .venv/bin/python scripts/secrets/push_k8s_source.py --check|--apply`.
Le coffre n'est déverrouillé que sur la workstation ; le cluster ne reçoit que
les Secrets déclarés dans config/secrets/k8s-source.json. Aucune valeur n'est
affichée : --check compare une empreinte SHA-256 posée en annotation.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import secrets
from pathlib import Path
import subprocess
import sys
from typing import Any

from render_from_bitwarden import BitwardenClient, SecretsError, extract_secret, load_manifest

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "secrets" / "k8s-source.json"
MANIFEST = ROOT / "config" / "secrets" / "manifest.json"
ANNOTATION = "nabla.io/source-sha256"
FIELD_MANAGER = "nabla-push-k8s-source"


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schemaVersion") != 1 or not data.get("namespace"):
        raise SecretsError(f"{path}: schemaVersion 1 and namespace required")
    names = [entry["name"] for entry in data["objects"]]
    if len(names) != len(set(names)):
        raise SecretsError(f"{path}: duplicate Secret name")
    for entry in data["objects"]:
        keys = [spec["key"] for spec in entry["keys"]]
        if not keys or len(keys) != len(set(keys)):
            raise SecretsError(f"{entry['name']}: keys must be non-empty and unique")
    return data


def fingerprint(values: dict[str, str]) -> str:
    """Empreinte stable des paires clé/valeur, sans rien révéler des valeurs."""
    digest = hashlib.sha256()
    for key in sorted(values):
        digest.update(key.encode() + b"\0" + values[key].encode() + b"\0")
    return digest.hexdigest()


def secret_manifest(namespace: str, name: str, values: dict[str, str]) -> dict[str, Any]:
    return {
        "apiVersion": "v1",
        "kind": "Secret",
        "type": "Opaque",
        "metadata": {
            "name": name,
            "namespace": namespace,
            "labels": {"app.kubernetes.io/managed-by": FIELD_MANAGER},
            "annotations": {ANNOTATION: fingerprint(values)},
        },
        "data": {k: base64.b64encode(v.encode()).decode() for k, v in sorted(values.items())},
    }


def kubectl(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    # La sortie de kubectl ne contient que des noms d'objets (jamais -o yaml/json sur un Secret).
    return subprocess.run(["kubectl", *args], input=stdin, capture_output=True, text=True, timeout=60, check=False)


def live_fingerprint(namespace: str, name: str) -> str | None:
    result = kubectl("-n", namespace, "get", "secret", name, "-o", r"jsonpath={.metadata.annotations.nabla\.io/source-sha256}")
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def read_values(client: BitwardenClient, folder_id: str, entry: dict[str, Any]) -> dict[str, str]:
    item = client.get_exact_item(entry["item"], folder_id)
    return {spec["key"]: extract_secret(item, {**spec, "env": spec["key"]}) for spec in entry["keys"]}


def rotate_generated(client: BitwardenClient, folder_id: str, entry: dict[str, Any]) -> None:
    """Crée ou remplace la valeur d'un élément `rotate: generated` (jeton de recette).

    Le JSON passe par stdin de `bw` : la valeur n'apparaît ni dans argv ni à l'écran.
    """
    if entry.get("rotate") != "generated" or [s.get("source") for s in entry["keys"]] != ["login.password"]:
        raise SecretsError(f"{entry['name']} : seule une entrée rotate=generated à clé login.password se régénère")
    value = secrets.token_hex(32)
    try:
        item = client.get_exact_item(entry["item"], folder_id)
    except SecretsError:
        item = {"type": 1, "name": entry["item"], "folderId": folder_id, "notes": "H16 ESO option B — recette, régénéré par push_k8s_source.py --rotate"}
    item["login"] = {**(item.get("login") or {}), "password": value}
    encoded = base64.b64encode(json.dumps(item).encode()).decode()
    if item.get("id"):
        client._run("edit", "item", item["id"], with_session=True, input_text=encoded)
    else:
        client._run("create", "item", with_session=True, input_text=encoded)
    client._run("sync", with_session=True)
    print(f"ROTATED {entry['item']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true", help="compare les empreintes, n'écrit rien (exit 1 si écart)")
    action.add_argument("--apply", action="store_true", help="pousse les objets en écart vers le namespace source")
    action.add_argument("--rotate", metavar="NAME", help="régénère un élément rotate=generated puis le pousse")
    parser.add_argument("--name", help="limiter à un objet déclaré")
    args = parser.parse_args()

    config = load_config()
    manifest = load_manifest(MANIFEST)
    namespace = config["namespace"]
    if args.rotate:
        args.name, args.apply = args.rotate, True
    entries = [e for e in config["objects"] if args.name in (None, e["name"])]
    if not entries:
        raise SecretsError(f"objet non déclaré : {args.name}")
    if kubectl("get", "namespace", namespace).returncode != 0:
        raise SecretsError(f"namespace {namespace} absent : appliquer kubernetes/external-secrets/source-namespace.yaml")

    client = BitwardenClient(session=os.environ.get("BW_SESSION", ""), server=manifest["server"])
    client.verify()
    client.verify_folder(manifest["folder"]["id"], manifest["folder"]["name"])

    if args.rotate:
        rotate_generated(client, manifest["folder"]["id"], entries[0])

    drift = 0
    for entry in entries:
        values = read_values(client, manifest["folder"]["id"], entry)
        wanted, live = fingerprint(values), live_fingerprint(namespace, entry["name"])
        if wanted == live:
            print(f"CONVERGED {namespace}/{entry['name']}")
            continue
        if args.check:
            print(f"DRIFT {namespace}/{entry['name']} ({'absent' if live is None else 'empreinte différente'})")
            drift += 1
            continue
        doc = json.dumps(secret_manifest(namespace, entry["name"], values))
        result = kubectl("apply", "--server-side", f"--field-manager={FIELD_MANAGER}", "--force-conflicts", "-f", "-", stdin=doc)
        if result.returncode != 0:
            raise SecretsError(f"kubectl apply {namespace}/{entry['name']} a échoué ; exit={result.returncode}")
        if live_fingerprint(namespace, entry["name"]) != wanted:
            raise SecretsError(f"{namespace}/{entry['name']} : empreinte non relue après apply")
        print(f"APPLIED {namespace}/{entry['name']}")
    return 1 if drift else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SecretsError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        sys.exit(2)
