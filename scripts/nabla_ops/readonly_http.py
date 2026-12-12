"""Read-only authenticated HTTP transport using Python's standard handlers."""
from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirect refused", headers, fp)


def read_authenticated(url: str, user: str, secret: str, timeout: float, limit: int, *, allowed_url: str) -> bytes:
    """GET one explicitly approved URL. No proxy, redirects or custom auth algorithm."""
    parsed = urllib.parse.urlsplit(url)
    if url != allowed_url or parsed.scheme not in {"http", "https"} or parsed.username or parsed.password or parsed.fragment:
        raise ValueError("HTTP destination not approved")
    if not 0 < timeout <= 60 or not 0 < limit <= 16 * 1024 * 1024:
        raise ValueError("HTTP timeout or limit invalid")
    passwords = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    passwords.add_password(None, url, user, secret)
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        NoRedirect(),
        urllib.request.HTTPDigestAuthHandler(passwords),
        urllib.request.HTTPBasicAuthHandler(passwords),
    )
    with opener.open(urllib.request.Request(url, method="GET"), timeout=timeout) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("HTTP response exceeds limit")
    return data
