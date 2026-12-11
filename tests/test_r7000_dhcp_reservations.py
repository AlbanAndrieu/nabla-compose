"""r7000-dhcp-reservations.py: expected nodes from the repository, reservation matching, refusals."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("r7000", ROOT / "scripts/talos/r7000-dhcp-reservations.py")
r7000 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(r7000)


def test_expected_nodes_cover_the_four_talos_nodes():
    assert r7000.expected_nodes() == {
        "taloscp01": ("172.17.0.50", "02:00:00:00:10:01"),
        "taloswk01": ("172.17.0.51", "02:00:00:00:20:01"),
        "taloswk02": ("172.17.0.52", "02:00:00:00:20:02"),
        "taloswkws": ("172.17.0.53", "02:00:00:00:20:03"),
    }


NODES = {"a": ("172.17.0.50", "02:00:00:00:10:01"), "b": ("172.17.0.5", "02:00:00:00:20:01"),
         "c": ("172.17.0.53", "02:00:00:00:20:03")}


def test_matches_rows_case_and_separator_insensitively_and_not_address_prefixes():
    page = """<h1>Address Reservation</h1><table>
    <tr><td>1</td><td>172.17.0.50</td><td>taloscp01</td><td>02-00-00-00-10-01</td></tr>
    <tr><td>2</td><td>172.17.0.53</td><td>other</td><td>02:00:00:00:20:01</td></tr>
    </table>"""
    # b's MAC sits next to .53, not .5: a prefix of another address is not a match.
    assert r7000.missing(page, NODES) == ["b", "c"]


def test_page_without_rows_matches_a_short_window_around_the_mac():
    page = 'var reservation = ["172.17.0.53 taloswkws 02:00:00:00:20:03"];'
    assert r7000.missing(page, NODES) == ["a", "b"]


def test_unexpected_page_is_unverified_not_missing():
    with pytest.raises(r7000.Unverified):
        r7000.missing("<html>Another administrator is logged in</html>", NODES)


def test_without_a_credential_the_check_is_unverified(monkeypatch, capsys):
    monkeypatch.delenv("R7000_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("BW_SESSION", raising=False)
    assert r7000.main(["check", "--talos-only"]) == 2
    assert "UNVERIFIED: no R7000 admin password" in capsys.readouterr().out


def _inventory(tmp_path, rows):
    path = tmp_path / "reservations.tsv"
    path.write_text("name\tip\tmac\n" + "\n".join(rows) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def test_twenty_private_devices_extend_the_four_talos_nodes(tmp_path):
    path = _inventory(tmp_path, [
        f"fixture-{i}\t172.17.0.{100 + i}\t02:aa:00:00:00:{i:02x}" for i in range(20)
    ])
    nodes = r7000.expected_reservations(path)
    assert len(nodes) == 24
    assert nodes["fixture-0"] == ("172.17.0.100", "02:aa:00:00:00:00")
    page = "<h1>Address Reservation</h1><table>" + "".join(
        f"<tr><td>{address}</td><td>{mac}</td></tr>" for address, mac in nodes.values()
    ) + "</table>"
    assert r7000.missing(page, nodes) == []
    assert r7000.missing(page.replace("02:aa:00:00:00:00", "02:bb:00:00:00:00"), nodes) == ["fixture-0"]


@pytest.mark.parametrize("rows", [
    ["fixture\t172.17.0.50\t02:aa:00:00:00:01"],
    ["fixture\t172.17.0.100\t02:00:00:00:10:01"],
    ["TALOSCP01\t172.17.0.100\t02:aa:00:00:00:01"],
    ["fixture\t192.168.1.10\t02:aa:00:00:00:01"],
    ["fixture\t172.17.0.1\t02:aa:00:00:00:01"],
    ["fixture\t172.17.0.255\t02:aa:00:00:00:01"],
    ["fixture\t172.17.0.100\tbad"],
    ["fixture\t172.17.0.100\t02:aa:00:00:00:01", "FIXTURE\t172.17.0.101\t02:aa:00:00:00:02"],
    ["fixture-a\t172.17.0.100\t02:aa:00:00:00:01", "fixture-b\t172.17.0.100\t02:aa:00:00:00:02"],
    ["fixture-a\t172.17.0.100\t02:aa:00:00:00:01", "fixture-b\t172.17.0.101\t02-AA-00-00-00-01"],
])
def test_inventory_rejects_conflicting_or_invalid_rows(tmp_path, rows):
    with pytest.raises(r7000.Unverified):
        r7000.expected_reservations(_inventory(tmp_path, rows))


def test_inventory_private_and_required_before_network(tmp_path, monkeypatch, capsys):
    path = _inventory(tmp_path, ["fixture\t172.17.0.100\t02:AA:00:00:00:01"])
    assert r7000.private_inventory(path)["fixture"][1] == "02:aa:00:00:00:01"
    path.chmod(0o660)  # umask 002 : lisible par le groupe, refusé avec la correction indiquée
    with pytest.raises(r7000.Unverified, match=r"chmod 600 .*reservations\.tsv"):
        r7000.private_inventory(path)
    path.chmod(0o600)
    link = tmp_path / "link.tsv"
    link.symlink_to(path)
    with pytest.raises(r7000.Unverified):
        r7000.private_inventory(link)
    monkeypatch.setattr(r7000, "fetch", lambda *_: pytest.fail("unexpected network"))
    assert r7000.main(["check", "--inventory", str(tmp_path / "missing.tsv")]) == 2
    assert "UNVERIFIED" in capsys.readouterr().out


def test_shared_ip_is_quarantined_without_hiding_other_reservations(tmp_path, monkeypatch, capsys):
    path = _inventory(tmp_path, [
        "fixture-a\t172.17.0.100\t02:aa:00:00:00:01",
        "fixture-b\t172.17.0.100\t02:aa:00:00:00:02",
        "fixture-c\t172.17.0.101\t02:aa:00:00:00:03",
    ])
    nodes = r7000.expected_reservations(path, allow_ip_conflicts=True)
    assert r7000.ip_conflicts(nodes) == {"fixture-a", "fixture-b"}
    page = "<h1>Address Reservation</h1><table>" + "".join(
        f"<tr><td>{address}</td><td>{mac}</td></tr>" for address, mac in nodes.values()
    ) + "</table>"
    monkeypatch.setattr(r7000, "fetch", lambda *_: page)
    monkeypatch.setattr(r7000, "password", lambda: "fixture")
    assert r7000.main(["check", "--inventory", str(path)]) == 1
    out = capsys.readouterr().out
    assert "CONFLICT: fixture-a" in out and "CONFLICT: fixture-b" in out
    assert "OK: fixture-c" in out
    assert "5/7 reserved; 2 conflicting rows" in out


def test_reconcile_sources_never_confirms_identity_or_writes(tmp_path, monkeypatch):
    nodes = {"a": ("172.17.0.100", "02:aa:00:00:00:01"),
             "b": ("172.17.0.101", "02:aa:00:00:00:02"),
             "c": ("172.17.0.101", "02:aa:00:00:00:03")}
    report = r7000.reconcile(nodes, {"netbox": {"other": nodes["a"]},
                                    "scanopy": {"other": ("172.17.0.100", "02:aa:00:00:00:04")}})
    assert report["rows"][0]["sources"] == {"netbox": "PAIR_MATCH", "scanopy": "REVIEW_REQUIRED", "ntopng": "NOT_RUN"}
    assert report["rows"][1]["reservation_conflict"]
    assert report["rows"][2]["sources"]["netbox"] == "REVIEW_REQUIRED"
    assert not report["identity_verified"] and not report["write_authorized"]
    path = _inventory(tmp_path, ["fixture-a\t172.17.0.100\t02:aa:00:00:00:01"])
    output = tmp_path / "report.json"
    monkeypatch.setattr(r7000, "fetch", lambda *_: pytest.fail("unexpected network"))
    assert r7000.main(["reconcile", "--inventory", str(path), "--output", str(output)]) == 0
    assert output.stat().st_mode & 0o777 == 0o600
    assert r7000.main(["reconcile", "--inventory", str(path), "--output", str(output)]) == 2
