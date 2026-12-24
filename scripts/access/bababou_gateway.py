"""Passerelle des documents Bababou pour les invités (BB-07, tâche 3.5).

Contrôle de type Traefik forwardAuth, placé derrière Cloudflare Access :
1. le JWT Access (`Cf-Access-Jwt-Assertion`, RS256) est vérifié : signature par la
   clé JWKS de l'équipe, émetteur, audience de l'application, `exp`/`nbf` ;
2. son adresse désigne un invité du registre public par le fichier privé `0600` ;
3. l'invité doit avoir `bababou-documents`, la pièce dans sa liste, et être dans
   sa période d'accès.

Réponses : 200 autorisé, 401 jeton absent ou invalide, 403 sans droit (inconnu,
application fermée, pièce non attribuée, accès pas encore ouvert), 410 accès échu.
Toutes portent `Cache-Control: no-store` : une pièce ne doit rester dans aucun cache.
Aucune réponse ne cite l'adresse, l'invité ni le motif détaillé.
"""
from __future__ import annotations

import base64
from datetime import date
import hashlib
import hmac
import json
import time

NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}
APP = "bababou-documents"
LEEWAY = 60  # secondes de dérive d'horloge tolérées sur exp/nbf
# Préfixe DigestInfo SHA-256 (RFC 8017, 9.2) ; la bibliothèque standard suffit pour vérifier :
# la porte, la CI et le venv TrueNAS n'ont pas `cryptography`.
SHA256_INFO = bytes.fromhex("3031300d060960864801650304020105000420")
MIN_BITS = 2048


def _b64(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def _int(value: str) -> int:
    return int.from_bytes(_b64(value), "big")


def rsa_pkcs1_sha256(n: int, e: int, data: bytes, signature: bytes) -> bool:
    """RSASSA-PKCS1-v1_5 : encodage attendu comparé en entier, jamais analysé (pas de signature forgée)."""
    size = (n.bit_length() + 7) // 8
    if n.bit_length() < MIN_BITS or len(signature) != size or int.from_bytes(signature, "big") >= n:
        return False
    padded = b"\x00\x01" + b"\xff" * (size - 3 - len(SHA256_INFO) - 32) + b"\x00" + SHA256_INFO + hashlib.sha256(data).digest()
    return hmac.compare_digest(pow(int.from_bytes(signature, "big"), e, n).to_bytes(size, "big"), padded)


def verify(token: str, jwks: dict, issuer: str, audience: str, now: float | None = None) -> dict:
    """Claims du JWT Access, ou ValueError. Seul RS256 est accepté (pas de `none` ni HS256)."""
    try:
        head_b64, body_b64, sig_b64 = token.split(".")
        header, claims = json.loads(_b64(head_b64)), json.loads(_b64(body_b64))
        signature = _b64(sig_b64)
    except (ValueError, AttributeError) as exc:
        raise ValueError("malformed token") from exc
    if not isinstance(header, dict) or not isinstance(claims, dict) or header.get("alg") != "RS256":
        raise ValueError("unsupported token")
    key = next((k for k in jwks.get("keys", []) if k.get("kid") == header.get("kid") and k.get("kty") == "RSA"), None)
    if key is None:
        raise ValueError("unknown key")
    if not rsa_pkcs1_sha256(_int(key["n"]), _int(key["e"]), f"{head_b64}.{body_b64}".encode(), signature):
        raise ValueError("bad signature")
    now = time.time() if now is None else now
    audiences = claims.get("aud") if isinstance(claims.get("aud"), list) else [claims.get("aud")]
    if claims.get("iss") != issuer or audience not in audiences:
        raise ValueError("wrong issuer or audience")
    if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] + LEEWAY < now:
        raise ValueError("expired token")
    if isinstance(claims.get("nbf"), (int, float)) and claims["nbf"] - LEEWAY > now:
        raise ValueError("token not yet valid")
    if not isinstance(claims.get("email"), str):
        raise ValueError("no email")
    return claims


def decide(token: str | None, document: str, registry: dict, identities: dict[str, str], jwks: dict,
           issuer: str, audience: str, today: date, now: float | None = None) -> int:
    """Code HTTP de la décision ; `identities` vient de guest_access.identities (id -> adresse)."""
    if not token:
        return 401
    try:
        email = verify(token, jwks, issuer, audience, now)["email"].strip().lower()
    except (ValueError, KeyError, TypeError):
        return 401
    guest_id = next((gid for gid, address in identities.items() if address == email), None)
    guest = next((g for g in registry["guests"] if g["id"] == guest_id), None)
    if guest is None or APP not in guest["apps"] or registry["apps"][APP]["ready"] is not True:
        return 403
    if document not in guest["documents"]:
        return 403
    if today > date.fromisoformat(guest["expiresOn"]):
        return 410
    return 200 if today >= date.fromisoformat(guest["startsOn"]) else 403


def response(status: int) -> tuple[int, dict[str, str]]:
    """Statut et en-têtes renvoyés à Traefik ; le corps reste vide."""
    return status, dict(NO_STORE)
