"""Offline contract of the AISEC-02/03 synthetic evaluation key helper."""

import importlib.util
import io
import json
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/secrets/provision-model-eval-keys.py"
spec = importlib.util.spec_from_file_location("provision_model_eval_keys", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
POLICY = json.loads(module.POLICY.read_text(encoding="utf-8"))


def test_only_unpaid_keys_are_provisioned() -> None:
    keys = module.free_keys(POLICY)
    assert set(keys) == {"MODEL_EVAL_BONSAI_KEY", "MODEL_EVAL_QWEN_ABLITERATED_KEY", "MODEL_EVAL_JUDGE_KEY"}
    assert all("max_budget" not in proposal and len(proposal["models"]) == 1 for proposal in keys.values())


def test_existing_fields_are_kept_and_never_rotated() -> None:
    item = {"fields": [{"name": "MODEL_EVAL_BONSAI_KEY", "value": "old", "type": 1}]}
    wanted = module.free_keys(POLICY)
    assert module.missing_fields(item, wanted) == ["MODEL_EVAL_QWEN_ABLITERATED_KEY", "MODEL_EVAL_JUDGE_KEY"]
    assert module.missing_fields(None, wanted) == list(wanted)
    updated = module.with_fields(item, {"MODEL_EVAL_BONSAI_KEY": "new", "MODEL_EVAL_JUDGE_KEY": "sk-1"})
    assert {f["name"]: f["value"] for f in updated["fields"]} == {"MODEL_EVAL_BONSAI_KEY": "old", "MODEL_EVAL_JUDGE_KEY": "sk-1"}
    assert item["fields"] == [{"name": "MODEL_EVAL_BONSAI_KEY", "value": "old", "type": 1}]


def run_keygen(teams: list[dict]) -> tuple[dict, list[tuple[str, dict | None]]]:
    calls = []

    def urlopen(request, timeout):
        body = json.loads(request.data) if request.data else None
        calls.append((request.full_url.removeprefix("http://127.0.0.1:4000"), body))
        path = calls[-1][0]
        reply = teams if path == "/team/list" else {"team_id": "t-new"} if path == "/team/new" else {"key": "sk-" + body["key_alias"]}
        return io.StringIO(json.dumps(reply))

    request = {"team": "model-eval-synthetic", "keys": {"MODEL_EVAL_JUDGE_KEY": module.free_keys(POLICY)["MODEL_EVAL_JUDGE_KEY"]}}
    out = io.StringIO()
    with mock.patch("urllib.request.urlopen", urlopen), mock.patch.dict("os.environ", {"LITELLM_MASTER_KEY": "fixture"}), mock.patch("sys.stdout", out):
        exec(f"SPEC = {json.dumps(request)!r}\n" + module.KEYGEN, {})
    return json.loads(out.getvalue()), calls


def test_keygen_reuses_the_team_and_prints_only_keys() -> None:
    keys, calls = run_keygen([{"team_alias": "model-eval-synthetic", "team_id": "t-1"}, {"team_alias": "other", "team_id": "t-2"}])
    assert keys == {"MODEL_EVAL_JUDGE_KEY": "sk-model-eval-judge"}
    assert [path for path, _ in calls] == ["/team/list", "/key/generate"]
    assert calls[1][1]["team_id"] == "t-1" and calls[1][1]["models"] == ["qwen"]
    assert calls[1][1]["metadata"] == {"disable_fallbacks": True, "purpose": "synthetic-model-evaluation"}


def test_keygen_creates_the_team_when_absent() -> None:
    _, calls = run_keygen([])
    assert calls[1] == ("/team/new", {"team_alias": "model-eval-synthetic"})
    assert calls[2][1]["team_id"] == "t-new"


def test_policy_keys_never_expire() -> None:
    assert all("duration" not in proposal for proposal in module.free_keys(POLICY).values())


def test_unexpire_clears_only_matching_keys_by_hashed_token() -> None:
    calls = []
    listed = [
        {"key_alias": "model-eval-judge", "token": "hash-1", "expires": "2026-12-12T10:00:00Z"},
        {"key_alias": "model-eval-judge", "token": "hash-2", "expires": None},
        {"key_alias": "model-eval-judge-other", "token": "hash-3", "expires": "2026-12-12T10:00:00Z"},
    ]

    def urlopen(request, timeout):
        body = json.loads(request.data) if request.data else None
        calls.append((request.full_url.removeprefix("http://127.0.0.1:4000"), body))
        return io.StringIO(json.dumps({"keys": listed} if body is None else {}))

    out = io.StringIO()
    with mock.patch("urllib.request.urlopen", urlopen), mock.patch.dict("os.environ", {"LITELLM_MASTER_KEY": "fixture"}), mock.patch("sys.stdout", out):
        exec(f"SPEC = {json.dumps(['model-eval-judge'])!r}\n" + module.UNEXPIRE, {})
    assert out.getvalue().strip() == "1"
    assert calls[0][0].startswith("/key/list?key_alias=model-eval-judge&")
    assert calls[1] == ("/key/update", {"key": "hash-1", "duration": None})
    assert len(calls) == 2
