"""Talks to OpenWorkGraph on this computer, and to nothing else."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


class ServerGone(RuntimeError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class Client:
    def __init__(self, url: str, auth_dir: Path) -> None:
        parts = urlsplit(url)
        if parts.scheme != "http" or parts.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Copied text only goes to OpenWorkGraph on this computer")
        self._url = f"http://{parts.netloc}"
        try:
            self._token = (Path(auth_dir) / ".api_token").read_text(encoding="ascii").strip()
        except OSError:
            raise ServerGone("OpenWorkGraph has not been started here. Start it first, or pass --auth-dir.") from None
        # No system proxy: copied text must not leave this computer.
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect()).open

    def _call(self, path: str, body: Any = None) -> tuple[int, Any]:
        request = urllib.request.Request(
            self._url + path, data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"})
        try:
            with self._open(request, timeout=10) as reply:
                return reply.status, json.loads(reply.read())
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read())
            except (OSError, ValueError):
                return exc.code, {}
        except (OSError, ValueError):
            raise ServerGone("OpenWorkGraph is not running.") from None

    def policy(self) -> dict[str, Any]:
        status, reply = self._call("/v1/captured-content/policy")
        if status != 200 or not isinstance(reply, dict):
            raise ServerGone("OpenWorkGraph refused the sign-in. Check --auth-dir.")
        return reply

    def ask_about_call(self, app: str) -> str:
        """Have the meeting window ask about a call that started. Returns "asked" or a fixed word for why not."""
        status, reply = self._call("/v1/captured-content/meeting/ask", {"app": app})
        return "asked" if status == 200 else str(reply.get("reason") or "failed") if isinstance(reply, dict) else "failed"

    def save(self, item: dict[str, Any]) -> str:
        """Send one copy. Returns "saved" or a fixed word for why it was not."""
        status, reply = self._call("/v1/captured-content", item)
        if status == 201:
            return "saved"
        return str(reply.get("reason") or "invalid") if isinstance(reply, dict) else "invalid"
