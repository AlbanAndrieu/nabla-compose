"""AdGuard Home : chiffre le DNS, ne filtre pas, et ne laisse aucun secret dans Git."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps/adguardhome"
TOFU = ROOT / "terraform/adguard"


def test_container_is_hardened_and_lan_only() -> None:
    app = yaml.safe_load((APP / "compose.yml").read_text(encoding="utf-8"))["services"]["adguard"]

    assert app["user"] == "568:568" and app["read_only"] is True
    assert app["cap_drop"] == ["ALL"] and app["cap_add"] == ["NET_BIND_SERVICE"]
    assert {port["host_ip"] for port in app["ports"]} == {"172.17.0.24"}
    assert {(port["published"], port["protocol"]) for port in app["ports"]} == {
        ("553", "udp"),
        ("553", "tcp"),
        ("30004", "tcp"),
    }
    assert re.search(r":v[\d.]+@sha256:[0-9a-f]{64}$", app["image"])


def test_upstreams_are_encrypted_without_plain_fallback() -> None:
    main = re.sub(r"#.*", "", (TOFU / "main.tofu").read_text(encoding="utf-8"))
    variables = (TOFU / "variables.tofu").read_text(encoding="utf-8")
    default = re.search(r'variable "upstream_dns".*?default\s*=\s*\[(.*?)\]', variables, re.DOTALL)

    assert default is not None
    upstreams = re.findall(r'"([^"]+)"', default.group(1))
    assert len(upstreams) >= 2
    assert all(url.startswith(("https://", "tls://", "quic://", "h3://")) for url in upstreams)
    assert "fallback_dns" not in main


def test_password_never_reaches_git() -> None:
    tofu = "".join(path.read_text(encoding="utf-8") for path in TOFU.glob("*.tofu"))

    assert not re.search(r"^\s*(password|username)\s*=", tofu, re.MULTILINE)
    assert not list(APP.glob("*.yaml.bak")) and not (APP / "AdGuardHome.yaml").exists()
