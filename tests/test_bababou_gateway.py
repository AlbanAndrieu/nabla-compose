"""Passerelle des documents Bababou : 401, 403, 410 et non-cache sur une pièce synthétique."""
from __future__ import annotations

import base64
from datetime import date
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gateway", ROOT / "scripts/access/bababou_gateway.py")
gateway = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gateway)

ISSUER, AUDIENCE, NOW = "https://team.cloudflareaccess.com", "aud-bababou", 1_800_000_000
PIECE, OTHER = "SITE-DOC-0123456789abcdef", "SITE-DOC-fedcba9876543210"
# Clé RSA 2048 synthétique, réservée à ce test (n, d) ; e = 65537.
N = int("cd53788ed11aa9f8106944f76b9a178aed24bf953d0a2e44340c2dd924a2ed1d5ced9bdef02511be26e5cae3a669b318392898f032e67dc646abf207acd5c54ea965a250793f93b19d6c9fc575cd7d276ce3cecdb31b062204308163e070bf99aa7e046ed141ef3faafff17ce9c105dfe863625cb9727eaaa940d9a4113a0e178c3d95fce6b967e71246681c0f086401e276e19cb6dc5023d8151f182b3eae2702b9dd93303d12fc3dfd629b40568197362753e4fb4ed0a508d70a63a6dc12a221458b18e03eda1032640e25efe415e9cd38232371ee8ae608fa8b948d1a92678954449420eaa410665d100657f13560db34f47fe750ac09e01eb48ccfcdd00f", 16)
D = int("17f53868f9af31cbf726415cd95a568ae856d45ff68a5c91aabd0d107c3ce28bfd8ee01428533af9c412261560128f4a314932673c99366dcf4b3ae7785c4d347b819769ea6be7b0dedc90dbfa7deaaf91fe16e05b98b8a37977ab715afbecef623c680a0232be56e07e12d06f7a0d546e0a42aced1a95fb15dab24a79941b96a04e57624dcb322ff756883a6c1d4901cc5501415a43650ca496900d2bb0f8bbcd2794b9f08b55f4caf86e25caf6894336e5b69b49ebfd7e9092ec809094af4bbdc47f7bd17d7ff20f5ab24f8fcfb147bcdd34c795064d88185366d73de9f7a87b42e420e014f37cbca5f8ab20142f1837d507ffbb670acd1d62c654f1b5a9f1", 16)
E = 65537


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


JWKS = {"keys": [{"kid": "k1", "kty": "RSA", "e": b64(E.to_bytes(3, "big")), "n": b64(N.to_bytes(256, "big"))}]}


def sign(data: bytes, d: int = D) -> bytes:
    padded = (b"\x00\x01" + b"\xff" * (256 - 3 - len(gateway.SHA256_INFO) - 32) + b"\x00"
              + gateway.SHA256_INFO + hashlib.sha256(data).digest())
    return pow(int.from_bytes(padded, "big"), d, N).to_bytes(256, "big")


def token(d: int = D, alg: str = "RS256", **claims) -> str:
    body = {"iss": ISSUER, "aud": [AUDIENCE], "exp": NOW + 600, "email": "Guest@Example.invalid", **claims}
    signing = f"{b64(json.dumps({'alg': alg, 'kid': 'k1'}).encode())}.{b64(json.dumps(body).encode())}"
    return f"{signing}.{b64(sign(signing.encode(), d))}"


def registry(ready: bool = True, **guest) -> dict:
    entry = {"id": "guest-lawyer-01", "role": "lawyer", "startsOn": "2027-01-01", "expiresOn": "2027-01-31",
             "apps": ["bababou-documents"], "documents": [PIECE], **guest}
    return {"apps": {"bababou-documents": {"ready": ready}}, "guests": [entry]}


def decide(tok, document=PIECE, reg=None, on=date(2027, 1, 15)):
    ids = {"guest-lawyer-01": "guest@example.invalid"}
    return gateway.decide(tok, document, reg or registry(), ids, JWKS, ISSUER, AUDIENCE, on, NOW)


def test_guest_reads_an_attributed_piece_without_cache():
    assert decide(token()) == 200
    assert gateway.response(200)[1]["Cache-Control"] == "no-store"
    assert all(gateway.response(code)[1]["Cache-Control"] == "no-store" for code in (401, 403, 410))


@pytest.mark.parametrize("tok", [
    None, "", "not-a-jwt", token(alg="none"), token(alg="HS256"),
    token(d=D + 2),  # signature d'une autre clé
    token(iss="https://other.cloudflareaccess.com"), token(aud=["other-app"]),
    token(exp=NOW - 3600), token(nbf=NOW + 3600), token(email=None),
])
def test_missing_or_invalid_access_token_is_401(tok):
    assert decide(tok) == 401


def test_short_key_and_bad_signature_length_are_refused():
    data = b"x"
    assert gateway.rsa_pkcs1_sha256(N, E, data, sign(data))
    assert not gateway.rsa_pkcs1_sha256(N, E, data, sign(data)[1:])
    assert not gateway.rsa_pkcs1_sha256(N >> 1100, E, data, sign(data))


def test_tampered_claims_are_401():
    head, _, sig = token().split(".")
    forged = b64(json.dumps({"iss": ISSUER, "aud": [AUDIENCE], "exp": NOW + 600, "email": "guest@example.invalid",
                             "admin": True}).encode())
    assert decide(f"{head}.{forged}.{sig}") == 401


@pytest.mark.parametrize("case", [
    {"tok": token(email="stranger@example.invalid")},     # inconnu du fichier privé
    {"document": OTHER},                                   # pièce non attribuée
    {"reg": registry(apps=["openwebui"])},                 # application non accordée
    {"reg": registry(ready=False)},                        # porte fermée
    {"on": date(2026, 12, 31)},                            # accès pas encore ouvert
])
def test_valid_identity_without_right_is_403(case):
    assert decide(case.get("tok", token()), case.get("document", PIECE), case.get("reg"), case.get("on", date(2027, 1, 15))) == 403


def test_expired_guest_is_410_from_the_day_after_expiry():
    assert decide(token(), on=date(2027, 1, 31)) == 200
    assert decide(token(), on=date(2027, 2, 1)) == 410
