"""Helpers for leak assertions on redacted text."""
import re

_TOKEN_RE = re.compile(r"\b[A-Z][A-Z_]*_[0-9A-F]{6,10}\b")


def plain(out: str) -> str:
    """Redacted text with tokens replaced, so a short leak check cannot match a token's random hex."""
    return _TOKEN_RE.sub("TOKEN", out)
