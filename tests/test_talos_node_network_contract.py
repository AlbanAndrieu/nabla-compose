"""Talos nodes keep a static LAN address and hostname, never a DHCP lease."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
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


def test_recipes_dry_run_every_node_and_apply_workers_first():
    justfile = (ROOT / "justfile").read_text(encoding="utf-8")
    check = justfile.split("talos-node-network-check:\n", 1)[1].split("\n\n", 1)[0]
    apply = justfile.split("talos-node-network-apply:\n", 1)[1].split("\n\n", 1)[0]
    assert "--dry-run" in check
    assert "--dry-run" not in apply
    for name, (_, address) in NODES.items():
        assert f"{name}:{address}" in check
        assert f"{name}:{address}" in apply
    assert apply.index("taloscp01") > apply.index("taloswk02") > apply.index("taloswk01")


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
