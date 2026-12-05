#!/usr/bin/env python3
"""Converge the Open WebUI "Documents juridiques" model (owner decision 05/12).

A workspace model on the LiteLLM group `legal`: gpt-4.1, falling back to
qwen3.5:4b (`legal-local`) only. Both answered 6/6 cited family-law questions
in the fastapi-sample use-case suite, while bonsai, the default chat model,
missed the false-premise cases. Owner-only: empty access grants. The owner
attaches the documents in each chat; the prompt makes the model answer from
them with citations.

--check is read-only. --apply creates or updates the model. Admin access as in
reconcile-site-support.py: OPEN_WEBUI_EMAIL and OPEN_WEBUI_PASSWORD, else
OPEN_WEBUI_API_KEY; OPEN_WEBUI_URL defaults to the LAN port of the TrueNAS App.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location("site_support", Path(__file__).with_name("reconcile-site-support.py"))
site = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(site)

NAME = "legal-documents"
BASE_MODEL = "legal"
# Rules of the fastapi-sample legal suite (evals/use-cases-v1.json), applied to uploaded documents.
SYSTEM_PROMPT = """Role: legal research assistant for the owner, working on documents attached to the chat (statutes, judgments, contracts, court filings).

- Answer only from the attached documents. If they do not contain the answer, say so and name what is missing.
- Cite every legal statement with its source: article or section number and document name, e.g. "§ 1671 BGB" or "Art. 13 Hague Convention 1980".
- If the question rests on a false premise (for example "custody goes to the mother by default"), say so first and correct it from the sources.
- Distinguish the text of the law from case law and from your own reading.
- Answer in the language of the question. Be precise and concise.
- End with: this is not legal advice; check with a lawyer before acting."""


def payload() -> dict:
    return {
        "id": NAME, "name": "Documents juridiques", "base_model_id": BASE_MODEL, "is_active": True,
        "params": {"system": SYSTEM_PROMPT, "temperature": 0, "max_tokens": 1500},
        "meta": {"description": "Legal documents with citations: gpt-4.1, fallback qwen3.5:4b (LiteLLM group legal).",
                 "tags": ["legal", "prompt:legal-documents-v1"],
                 "capabilities": {"citations": True, "file_upload": True}},
        "access_grants": [],  # owner-only
    }


def ensure_model(api, apply: bool) -> str:
    wanted = payload()
    try:
        current = api.call("GET", f"/api/v1/models/model?id={NAME}")
    except RuntimeError:
        current = None
    if not current:
        if apply:
            api.call("POST", "/api/v1/models/create", wanted)
        return "CREATED" if apply else "MISSING"
    if any(current.get(k) != wanted[k] for k in ("base_model_id", "params")) or site.grants(current) != site.grants(wanted):
        if apply:
            api.call("POST", f"/api/v1/models/model/update?id={NAME}", wanted)
        return "UPDATED" if apply else "DRIFT"
    return "OK"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    api = site.Api(os.environ.get("OPEN_WEBUI_URL") or site.DEFAULT_URL, os.environ.get("OPEN_WEBUI_API_KEY", ""))
    email, password = os.environ.get("OPEN_WEBUI_EMAIL", ""), os.environ.get("OPEN_WEBUI_PASSWORD", "")
    if email and password:
        api.token = api.call("POST", "/api/v1/auths/signin", {"email": email, "password": password}, token="")["token"]
    if not api.token:
        raise RuntimeError("set OPEN_WEBUI_EMAIL and OPEN_WEBUI_PASSWORD (admin), or OPEN_WEBUI_API_KEY")
    if BASE_MODEL not in site.base_models(api):
        print(f"BLOCKED: base model {BASE_MODEL} not offered by LiteLLM to Open WebUI (deploy the route, widen the key)")
        return 2
    state = ensure_model(api, args.apply)
    print(f"legal_workspace={state}")
    return 0 if state in ("OK", "CREATED", "UPDATED") else 2


if __name__ == "__main__":
    raise SystemExit(main())
