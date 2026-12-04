"""Offline HAOS deployment contracts. Every middleware call is simulated."""
from __future__ import annotations

import copy
import importlib.util
import lzma
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/truenas/deploy-homeassistant-os.py"
SPEC = importlib.util.spec_from_file_location("haos_deploy", SCRIPT)
assert SPEC and SPEC.loader
haos = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(haos)

WRITES = {"pool.dataset.create", "vm.device.convert", "vm.create", "vm.device.create",
          "app.stop", "vm.start", "vm.update", "vm.stop"}


class Middleware:
    def __init__(self):
        self.vms = []
        self.volume = None
        self.apps = {"home-assistant": "RUNNING", "homeassistant": "ABSENT"}
        self.calls = []
        self.choices = {}
        self.bridge = "br0"
        self.fail_convert = False
        self.version = "TrueNAS-27.0.0-RC.1"

    def __call__(self, method, *args, **kwargs):
        self.calls.append((method, args, kwargs))
        if method == "system.version":
            return self.version
        if method == "interface.query":
            return [{"name": self.bridge, "type": "BRIDGE"}]
        if method == "pool.dataset.query":
            name = args[0][0][2]
            if name == haos.POOL:
                return [{"id": name, "type": "FILESYSTEM", "locked": False}]
            return [copy.deepcopy(self.volume)] if self.volume else []
        if method == "app.query":
            return [{"id": key, "state": state} for key, state in self.apps.items()
                    if state != "ABSENT"]
        if method == "vm.query":
            return copy.deepcopy(self.vms)
        if method == "vm.device.usb_passthrough_choices":
            return copy.deepcopy(self.choices)
        if method == "vm.device.virtual_size":
            assert Path(args[0]["path"]).read_bytes() == b"qcow fixture"
            return 32 * haos.GIB
        if method == "pool.dataset.create":
            obj = args[0]
            assert obj["name"] == haos.ZVOL and obj["type"] == "VOLUME"
            assert self.volume is None
            self.volume = {"id": obj["name"], "type": "VOLUME",
                           "user_properties": {"comments": {"parsed": obj["comments"]}},
                           "volsize": {"parsed": obj["volsize"]}}
            return self.volume
        if method == "vm.device.convert":
            assert self.volume and kwargs["job"] is True
            assert args[0]["destination"] == haos.DISK
            if self.fail_convert:
                raise RuntimeError("mock import timed out")
            return True
        if method == "vm.create":
            assert args[0]["autostart"] is False
            self.vms.append({**args[0], "id": 20, "status": {"state": "STOPPED"}, "devices": []})
            return copy.deepcopy(self.vms[-1])
        if method == "vm.device.create":
            assert args[0]["vm"] == 20
            self.vms[-1]["devices"].append({**args[0], "id": len(self.vms[-1]["devices"]) + 1})
            return {}
        if method == "app.stop":
            assert kwargs["job"] is True
            self.apps[args[0]] = "STOPPED"
        elif method == "vm.start":
            assert args == (20, {"overcommit": False})
            assert not any(state == "RUNNING" for state in self.apps.values())
            self.vms[-1]["status"]["state"] = "RUNNING"
        elif method == "vm.update":
            self.vms[-1].update(args[1])
        elif method == "vm.stop":
            assert args[1] == {"force": False, "force_after_timeout": False}
            self.vms[-1]["status"]["state"] = "STOPPED"
        else:
            raise AssertionError(f"unmocked method {method}")
        return None

    @property
    def writes(self):
        return [method for method, _, _ in self.calls if method in WRITES]


@pytest.fixture
def env(monkeypatch, tmp_path):
    api = Middleware()
    monkeypatch.setattr(haos, "api", api)
    monkeypatch.setattr(haos.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(haos.shutil, "disk_usage", lambda _: SimpleNamespace(free=200 * haos.GIB))
    monkeypatch.setattr(haos, "available_mib", lambda: 10_000)
    monkeypatch.setattr(haos.time, "sleep", lambda _: None)
    stage = tmp_path / "private-stage"

    def stage_dir(**_):
        stage.mkdir()
        return str(stage)

    monkeypatch.setattr(haos.tempfile, "mkdtemp", stage_dir)
    image = tmp_path / haos.ASSET
    image.write_bytes(lzma.compress(b"qcow fixture"))
    return api, image, haos.sha256(image), stage


def test_preflight_has_no_writes(env):
    api, _, _, _ = env
    vm, states, radios = haos.preflight("br0", [])
    assert vm is None and states["home-assistant"] == "RUNNING" and radios == []
    assert api.writes == []


def test_fresh_no_migration_and_repeat_is_idempotent(env):
    api, image, digest, stage = env
    haos.apply("br0", [], image, digest)
    assert api.writes == ["pool.dataset.create", "vm.device.convert", "vm.create",
                          "vm.device.create", "vm.device.create", "app.stop",
                          "vm.start", "vm.update"]
    assert api.apps["home-assistant"] == "STOPPED"
    assert api.vms[0]["autostart"] is True
    assert api.vms[0]["status"]["state"] == "RUNNING"
    assert not stage.exists()
    before = api.writes.copy()
    haos.apply("br0", [], None, None)
    assert api.writes == before


def test_existing_volume_blocks_even_with_image(env):
    api, image, digest, _ = env
    api.volume = {"id": haos.ZVOL, "type": "VOLUME"}
    with pytest.raises(RuntimeError, match="refuse to overwrite"):
        haos.apply("br0", [], image, digest)
    assert api.writes == []


def test_digest_mismatch_and_missing_image_fail_before_writes(env):
    api, image, _, stage = env
    with pytest.raises(RuntimeError, match="digest mismatch"):
        haos.apply("br0", [], image, "a" * 64)
    assert api.writes == [] and not stage.exists()
    with pytest.raises(RuntimeError, match="verified --sha256"):
        haos.apply("br0", [], None, None)
    assert api.writes == []


def test_failed_import_retains_source_and_does_not_stop_old_app(env):
    api, image, digest, stage = env
    api.fail_convert = True
    with pytest.raises(RuntimeError, match="timed out"):
        haos.apply("br0", [], image, digest)
    assert api.writes == ["pool.dataset.create", "vm.device.convert"]
    assert api.apps["home-assistant"] == "RUNNING"
    assert (stage / image.stem).exists()


def test_memory_reserve_no_overcommit(env, monkeypatch):
    api, image, digest, _ = env
    monkeypatch.setattr(haos, "available_mib", lambda: 5000)
    with pytest.raises(RuntimeError, match="insufficient available RAM"):
        haos.apply("br0", [], image, digest)
    assert "vm.start" not in api.writes
    assert api.vms[0]["autostart"] is False


def usb_choice(key="usb_1_2", available=True):
    return {key: {"capability": {"vendor_id": "0x0403", "product_id": "0x6001"},
                  "available": available}}


def test_explicit_usb_attach_park_and_reapply(env):
    api, image, digest, _ = env
    api.choices = usb_choice()
    haos.apply("br0", [], image, digest)
    with pytest.raises(RuntimeError, match="requires HAOS stopped"):
        haos.apply("br0", ["0403:6001"], None, None)
    haos.park("br0")
    assert api.vms[0]["autostart"] is False
    haos.apply("br0", ["0403:6001"], None, None)
    assert [a for a in haos.device_attrs(api.vms[0]) if a["dtype"] == "USB"] == [
        {"dtype": "USB", "controller_type": "nec-xhci",
         "usb": {"vendor_id": "0x0403", "product_id": "0x6001"}}]
    before = api.writes.copy()
    haos.apply("br0", ["0403:6001"], None, None)
    assert api.writes == before


def test_ambiguous_or_foreign_usb_fails_before_mutation(env):
    api, image, digest, _ = env
    api.choices = {**usb_choice(), **usb_choice("usb_1_3")}
    with pytest.raises(RuntimeError, match="ambiguous"):
        haos.apply("br0", ["0403:6001"], image, digest)
    api.choices = usb_choice()
    api.vms = [{"id": 99, "name": "unrelated",
                "devices": [{"attributes": {"dtype": "USB", "device": "usb_1_2"}}]}]
    with pytest.raises(RuntimeError, match="already assigned"):
        haos.apply("br0", ["0403:6001"], image, digest)
    assert api.writes == []


def test_foreign_vm_or_missing_bridge_block(env):
    api, image, digest, _ = env
    api.bridge = "br1"
    with pytest.raises(RuntimeError, match="existing LAN bridge"):
        haos.apply("br0", [], image, digest)
    api.bridge = "br0"
    api.vms = [{"name": haos.NAME, "id": 123, "description": "Unrelated VM", "devices": []}]
    with pytest.raises(RuntimeError, match="not owned"):
        haos.apply("br0", [], image, digest)
    assert api.writes == []


def test_ambiguous_digest_rejected():
    digest = "f" * 64
    line = f"{digest}  {haos.ASSET}"
    assert haos.checksum_for_asset(f"{line}\n") == digest
    for invalid in ("", f"{line}\n{line}", f"{digest}  other.qcow2.xz"):
        with pytest.raises(RuntimeError, match="exactly one OVA asset"):
            haos.checksum_for_asset(invalid)


def test_prepare_signature_must_precede_digest_acceptance(tmp_path, monkeypatch):
    calls = []
    output = tmp_path / "download"
    image = b"fixture image"
    digest = haos.hashlib.sha256(image).hexdigest()

    def pretend_run(*args, **kwargs):
        calls.append(args)
        if args[0] == "curl":
            target = Path(args[args.index("--output") + 1])
            target.write_bytes(f"{digest}  {haos.ASSET}\n".encode()
                               if target.name == "SHA256SUMS" else image)
        else:
            assert args[0:2] == ("cosign", "verify-blob")
            assert haos.SIGNER in args and haos.ISSUER in args
            raise RuntimeError("invalid signature")

    monkeypatch.setattr(haos, "run", pretend_run)
    monkeypatch.setattr(haos.shutil, "which", lambda x: x)
    with pytest.raises(RuntimeError, match="invalid signature"):
        haos.prepare_image(output)
    assert len(calls) == 4 and calls[-1][:2] == ("cosign", "verify-blob")


def test_mutation_requires_explicit_ack(env, monkeypatch):
    api, _, _, _ = env
    monkeypatch.setattr(haos.os, "geteuid", lambda: 0)
    monkeypatch.setattr(haos.shutil, "which", lambda _: "/usr/bin/midclt")
    monkeypatch.setattr(haos.sys, "argv", [str(SCRIPT), "--apply"])
    monkeypatch.delenv("NABLA_RUNTIME_CHANGE_APPROVED", raising=False)
    assert haos.main() == 1
    assert api.calls == []


@pytest.mark.parametrize("version,ok", [
    ("TrueNAS-SCALE-26.0.0-BETA.3", True),
    ("TrueNAS-27.0.0-RC.1", True),
    ("TrueNAS-25.10.0", False),
    ("TrueNAS-28.0.0", False),
])
def test_version_guard_accepts_26_and_27(env, version, ok):
    api, _, _, _ = env
    api.version = version
    if ok:
        vm, _, _ = haos.preflight("br0", [])
        assert vm is None
    else:
        with pytest.raises(RuntimeError, match="review API on other versions"):
            haos.preflight("br0", [])


def test_api_parses_json_bare_string_repr_and_empty(monkeypatch):
    results = {"system.version": "TrueNAS-27.0.0-RC.1\n",
               "vm.query": '[{"id": 1}]\n', "noop": "  \n",
               "vm.device.convert": "True\n", "app.stop": "None\n"}

    def fake_run(*args, **kwargs):
        method = next(a for a in args if a not in ("midclt", "call", "-j"))
        return results[method]

    monkeypatch.setattr(haos, "run", fake_run)
    # midclt --plain prints a scalar string unquoted; api returns it, never fails to parse.
    assert haos.api("system.version") == "TrueNAS-27.0.0-RC.1"
    assert haos.api("vm.query") == [{"id": 1}]
    assert haos.api("noop") is None
    # job (-j) results print as Python repr True/None on stdout, not JSON true/null.
    assert haos.api("vm.device.convert", {}, job=True) is True
    assert haos.api("app.stop", "x", job=True) is None


def test_api_wraps_subprocess_failure(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("midclt call: TimeoutExpired; inspect before retrying")

    monkeypatch.setattr(haos, "run", boom)
    with pytest.raises(RuntimeError, match="request not confirmed"):
        haos.api("system.version")


def test_zvol_comment_reads_26_and_27_shapes():
    assert haos.zvol_comment({"user_properties": {"comments": {"parsed": haos.MARKER}}}) == haos.MARKER
    assert haos.zvol_comment({"comments": {"parsed": haos.MARKER}}) == haos.MARKER
    assert haos.zvol_comment({}) is None


def test_legacy_migration_is_not_the_current_roadmap():
    study = (ROOT / "docs/roadmap-homeassistant-integrations.md").read_text()
    adr = (ROOT / "docs/adr/0002-home-assistant-installation-type.md").read_text()
    runbook = (ROOT / "docs/runbooks/homeassistant-os-fresh-install.md").read_text()
    assert "sans migration" in study and "HAOS neuf" in adr
    assert "--prepare-image" in runbook and "--park" in runbook
    assert "Aucun import" in study and "/mnt/cpool/ha" in runbook
