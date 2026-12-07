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
    assert r7000.main(["check"]) == 2
    assert "UNVERIFIED: no R7000 admin password" in capsys.readouterr().out
