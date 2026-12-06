"""Opaque local correlation for a browser lifecycle and its agent projection."""
import hashlib
import re

_PROVIDERS = frozenset({"chatgpt", "claude", "microsoft_copilot", "gemini", "lovable"})
_RUN = re.compile(r"^web-[A-Za-z0-9-]{8,90}$")


def browser_run_ref(provider: str, run_id: str) -> str | None:
    """Produce a domain-separated reference without returning the browser run ID."""
    provider, run_id = str(provider or ""), str(run_id or "")
    if provider not in _PROVIDERS or not _RUN.fullmatch(run_id):
        return None
    raw = ("owg-local-browser-run-v1\0" + provider + "\0" + run_id).encode("utf-8")
    return "browser-run:" + hashlib.sha256(raw).hexdigest()[:32]
