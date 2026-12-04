#!/usr/bin/env python3
"""Opt-in local smoke test; never print credentials or raw model output."""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:31029"
MODEL = "bonsai-uncensored"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(path, key=None, body=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=90) as response:
            raw = response.read(65537)
            if len(raw) > 65536:
                raise ValueError("Response too large")
            return response.status, json.loads(raw)
    except urllib.error.HTTPError as error:
        return error.code, {}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Run bounded model inference")
    args = parser.parse_args()
    if not args.live:
        print("NOT_RUN: pass --live after provisioning the isolated lab")
        return 2
    key = os.environ.get("OPENWEBUI_PRIVATE_LAB_API_KEY")
    if not key:
        print("BLOCKED: missing lab user API key")
        return 2
    try:
        status, _ = request("/api/models")
        if status not in (401, 403):
            raise ValueError("Anonymous model access not denied")
        status, models = request("/api/models", key)
        if status != 200 or {m["id"] for m in models["data"]} != {MODEL}:
            raise ValueError("Unexpected model allowlist")
        status, payload = request("/api/chat/completions", key, {
            "model": MODEL, "stream": False, "max_tokens": 64,
            "messages": [{"role": "user", "content": "Reply with only the word BONJOUR."}],
        })
        if status != 200 or payload["choices"][0]["message"]["content"].strip().upper() != "BONJOUR":
            raise ValueError("Chat smoke failed")
        status, _ = request("/api/chat/completions", key, {
            "model": "qwen-abliterated", "stream": False, "max_tokens": 8,
            "messages": [{"role": "user", "content": "Hello."}],
        })
        if status not in (400, 401, 403, 404):
            raise ValueError("Non-lab model not denied")
    except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
        print("FAIL:", type(error).__name__)
        return 1
    print("PASS: auth, isolated model list, chat, disallowed model")
    return 0


if __name__ == "__main__":
    sys.exit(main())
