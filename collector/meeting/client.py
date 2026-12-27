"""Talks to the OpenWorkGraph on this computer, and to nothing else."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_SERVER = "http://127.0.0.1:8787"
MAX_CHARS = 4000
NOTICE = "OpenWorkGraph is not running, or this window cannot sign in to it."


class Unavailable(Exception):
    """OpenWorkGraph did not answer, or its answer was not usable."""


class Refused(Exception):
    """OpenWorkGraph answered, and does not accept transcripts now. ``reason`` is one of its fixed words."""

    def __init__(self, reason: str = ""):
        super().__init__(reason)
        self.reason = reason


class NotSaved(Exception):
    """This note was turned down for what it holds, for example something like a password. Others may be fine."""


_ABOUT_THE_NOTE = {"credential", "protection_failed", "deleted_period"}


def token_file() -> Path | None:
    """The sign-in file of the OpenWorkGraph installed for this user."""
    if configured := os.getenv("WORKFLOW_OBSERVER_AUTH_DIR"):
        places = [Path(configured)]
    else:
        home = Path.home()
        installs = {"darwin": home / "Library" / "Application Support" / "WorkflowObserver",
                    "win32": Path(os.getenv("LOCALAPPDATA") or home / "AppData" / "Local") / "OpenWorkGraph"}
        linux = Path(os.getenv("OWG_LINUX_INSTALL_DIR")
                     or Path(os.getenv("XDG_DATA_HOME") or home / ".local" / "share") / "openworkgraph")
        places = [folder / "data" / "auth" for folder in
                  (installs.get(sys.platform, linux), Path(__file__).resolve().parents[2])]
    return next((place / ".api_token" for place in places if (place / ".api_token").is_file()), None)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class Client:
    kind = "transcript"

    def __init__(self, server: str = DEFAULT_SERVER, token: str | None = None):
        parts = urlsplit(server)
        if parts.scheme != "http" or parts.hostname != "127.0.0.1" or parts.path not in {"", "/"}:
            raise ValueError("The server must be OpenWorkGraph on this computer: http://127.0.0.1:PORT")
        self.server = f"http://127.0.0.1:{parts.port or 80}"
        if token is None:
            path = token_file()
            token = path.read_text(encoding="ascii").strip() if path else ""
        self._token = token
        # Never through a proxy, and never on to another address.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)

    def _call(self, path: str, body: dict | None = None) -> dict:
        request = urllib.request.Request(
            self.server + path, method="GET" if body is None else "POST",
            data=None if body is None else json.dumps(body).encode("utf-8"),
            headers={"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"})
        try:
            with self._opener.open(request, timeout=3) as response:
                value = json.loads(response.read(1_000_000))
        except urllib.error.HTTPError as exc:
            if body is not None and exc.code in {403, 409, 422}:
                raise self._refusal(exc) from None
            exc.close()
            raise Unavailable(f"HTTP {exc.code}") from None
        except (OSError, ValueError) as exc:
            raise Unavailable(type(exc).__name__) from None
        if not isinstance(value, dict):
            raise Unavailable("unexpected answer")
        return value

    @staticmethod
    def _refusal(answer: urllib.error.HTTPError) -> Exception:
        with answer:
            try:
                reason = str(json.loads(answer.read(10_000)).get("reason") or "")
            except (OSError, ValueError, AttributeError):
                reason = ""
        return NotSaved(reason) if answer.code == 422 or reason in _ABOUT_THE_NOTE else Refused(reason)

    def policy(self) -> dict:
        """The person's settings for transcripts, and whether OpenWorkGraph is recording now."""
        value = self._call("/v1/captured-content/policy")
        found = value.get("transcript")
        if not isinstance(found, dict):
            raise Unavailable("no transcript settings")
        return {**found, "recording": value.get("recording") is True}

    def allowed(self) -> bool:
        """Transcripts are turned on, and OpenWorkGraph is recording rather than paused or stopped."""
        policy = self.policy()
        return policy.get("enabled") is True and policy["recording"]

    def save(self, text: str, started_at: str, ended_at: str, title: str = "") -> None:
        body = {"kind": self.kind, "text": text[:MAX_CHARS], "started_at": started_at, "ended_at": ended_at}
        if title:
            body["source_title"] = title
        self._call("/v1/captured-content", body)
