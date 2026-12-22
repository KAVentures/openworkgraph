from __future__ import annotations

import re
import sys
from pathlib import Path

from .local_auth import local_security_note


ROOT = Path(__file__).resolve().parents[1]


# Used when the caller does not say which app the configuration is for.
DEFAULT_CLIENT = "other_mcp"


def stdio_connection_config(client: str | None = None) -> dict:
    """Return the portable local MCP launch contract used by client installers.

    The saved client configuration points at one OpenWorkGraph-owned launcher
    file instead of duplicating module paths, auth directories, or PYTHONPATH
    details in every third-party client. It always names a client, so the
    per-app switch in Connect applies to the server it starts.
    """
    client = client or DEFAULT_CLIENT
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,63}", client):
        raise ValueError("invalid client id")
    launcher = ROOT / "mcp_server" / "launcher.py"
    return {
        "transport": "stdio",
        "command": sys.executable,
        "args": [str(launcher), "--client", client],
        "env": {},
        "security_note": local_security_note(),
    }
