"""Contrat des serveurs DNS amont de Pi-hole : publics, redondants, sans boucle ni chiffrement supposé."""

import ipaddress
from pathlib import Path

import yaml

COMPOSE = Path(__file__).resolve().parents[1] / "apps/pihole/compose.yml"


def test_upstreams_are_redundant_public_addresses() -> None:
    environment = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]["pihole"]["environment"]
    # `ip_address` refuse aussi tls:// et https://, que FTL v6.9 accepte sans pouvoir les utiliser.
    upstreams = [ipaddress.ip_address(value) for value in environment["FTLCONF_dns_upstreams"].split(";")]

    assert len(set(upstreams)) >= 2
    # Une adresse du LAN (R7000, TrueNAS) boucle ou dépend d'une App arrêtée.
    assert all(address.is_global for address in upstreams)
    assert ipaddress.ip_address("9.9.9.9") not in upstreams
