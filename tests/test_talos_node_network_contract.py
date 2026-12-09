"""Talos nodes keep a static LAN address and hostname, never a DHCP lease."""

import importlib.util
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_node_network", ROOT / "scripts/talos/check-node-network.py")
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)
NODES = {
    "taloscp01": ("02:00:00:00:10:01", "172.17.0.50"),
    "taloswk01": ("02:00:00:00:20:01", "172.17.0.51"),
    "taloswk02": ("02:00:00:00:20:02", "172.17.0.52"),
}


def test_each_node_patch_pins_its_mac_address_and_hostname():
    bootstrap = (ROOT / "docs/truenas-talos-bootstrap.md").read_text(encoding="utf-8")
    for name, (mac, address) in NODES.items():
        assert f"{name}  {mac}" in bootstrap
        machine, hostname = yaml.safe_load_all((ROOT / f"config/talos/nodes/{name}.yaml").read_text(encoding="utf-8"))
        [interface] = machine["machine"]["network"]["interfaces"]
        assert interface["deviceSelector"] == {"hardwareAddr": mac}
        assert interface["dhcp"] is False
        assert interface["addresses"] == [f"{address}/24"]
        assert interface["routes"] == [{"network": "0.0.0.0/0", "gateway": "172.17.0.1"}]
        assert hostname == {"apiVersion": "v1alpha1", "kind": "HostnameConfig", "auto": "off", "hostname": name}


def test_check_reads_every_node_read_only_and_apply_targets_workers_first():
    justfile = (ROOT / "justfile").read_text(encoding="utf-8")
    check = justfile.split("talos-node-network-check:\n", 1)[1].split("\n\n", 1)[0]
    apply = justfile.split("\ntalos-node-network-apply ", 1)[1].split("\n\n", 1)[0]
    # No dry-run diff (it prints the cluster CA and join token); the script covers all four nodes.
    assert check.strip() == "python3 scripts/talos/check-node-network.py"
    assert CHECK.NODES == ("taloscp01", "taloswk01", "taloswk02", "taloswkws")
    assert "--dry-run" not in apply
    for name, (_, address) in NODES.items():
        assert f"{name}:{address}" in apply
    assert apply.index("taloscp01") > apply.index("taloswk02") > apply.index("taloswk01")
    assert "for node in {{ nodes }}" in apply  # one drifting node at a time: the patch is not idempotent


def test_check_flags_drift_and_only_warns_on_identical_duplicates():
    want, host = CHECK.expected("taloswkws")
    assert CHECK.problems(want, host, [want], "taloswkws") == ([], [])
    assert CHECK.problems(want, host, [want, dict(want)], "taloswkws") == (
        [], ["2 identical entries for 02:00:00:00:20:03"])
    dhcp = {**want, "dhcp": True, "addresses": []}
    assert CHECK.problems(want, host, [dhcp], "talos-ib5-q5a") == (
        ["dhcp True", "addresses []", "hostname 'talos-ib5-q5a'"], [])
    assert CHECK.problems(want, host, [], host) == (["no interface for 02:00:00:00:20:03"], [])


def test_remaining_talos_dry_run_prints_no_context():
    # The dry-run diff context prints the cluster CA and join token: changed lines and errors only (09/12).
    justfile = (ROOT / "justfile").read_text(encoding="utf-8")
    dry_runs = [line for line in justfile.splitlines() if "talosctl" in line and "--dry-run" in line]
    assert dry_runs and all(line.endswith("2>&1 | grep -E '^(Dry run|Applied|[+-] |([0-9.]+: )?error)'")
                            for line in dry_runs)
    pattern = re.compile(r"^(Dry run|Applied|[+-] |([0-9.]+: )?error)")
    lines = ("Dry run summary:", "+          - 172.17.0.53/24", "      token: kept-out", "    ca:",
             "error: no route", "172.17.0.50: error getting server version")
    assert [line for line in lines if pattern.match(line)] == [
        "Dry run summary:", "+          - 172.17.0.53/24", "error: no route", "172.17.0.50: error getting server version"]


def test_workstation_worker_patch_is_static_and_untainted():
    machine, hostname = yaml.safe_load_all((ROOT / "config/talos/nodes/taloswkws.yaml").read_text(encoding="utf-8"))
    [interface] = machine["machine"]["network"]["interfaces"]
    assert interface["deviceSelector"] == {"hardwareAddr": "02:00:00:00:20:03"}
    assert interface["dhcp"] is False
    assert interface["addresses"] == ["172.17.0.53/24"]
    assert interface["routes"] == [{"network": "0.0.0.0/0", "gateway": "172.17.0.1"}]
    # Regular worker since 07/12: a taint back would starve node agents (Alloy) of this node.
    assert "nodeTaints" not in machine["machine"] and "nodeLabels" not in machine["machine"]
    assert hostname["hostname"] == "taloswkws"
    # The libvirt module must pin the same MAC, or the static address never binds.
    assert '"02:00:00:00:20:03"' in (ROOT / "terraform/workstation/variables.tofu").read_text(encoding="utf-8")


def test_workstation_worker_starts_with_the_workstation():
    # Regular worker since 07/12: a reboot that leaves it off takes down the pods scheduled on it (08/12).
    variables = (ROOT / "terraform/workstation/variables.tofu").read_text(encoding="utf-8")
    assert re.search(r'variable "autostart" \{[^}]*default\s*=\s*true', variables)
    terragrunt = (ROOT / "infrastructure/workstation/terragrunt.hcl").read_text(encoding="utf-8")
    assert 'get_env("WORKSTATION_TALOS_AUTOSTART", "true")' in terragrunt


def test_workstation_worker_boots_nocloud_without_config_in_state():
    module = (ROOT / "terraform/workstation/talos-worker.tofu").read_text(encoding="utf-8")
    # The machine config carries the cluster CA and join token: uploaded as a
    # pool volume, never a cloudinit resource whose user_data lands in the state.
    assert "libvirt_cloudinit_disk" not in module and "user_data" not in module
    assert "source = var.talos_seed_iso_path" in module
    assert "talos_iso_path" not in module  # no installer ISO, no maintenance mode
    assert "macvtap = var.lan_macvtap" in module
    seed = (ROOT / "scripts/talos/build-workstation-worker-seed.sh").read_text(encoding="utf-8")
    assert "umask 077" in seed and "-V cidata" in seed
    assert 'config/talos/nodes/${NODE}.yaml' in seed and 'NODE="taloswkws"' in seed
