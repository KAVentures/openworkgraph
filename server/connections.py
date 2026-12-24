from __future__ import annotations

"""One place to connect AI clients to OpenWorkGraph and switch them on/off.

Every supported client can have up to two connections:

* ``mcp``: the client can read the work context you allow (MCP tools).
* ``observe``: OpenWorkGraph records the client's structural execution
  (hooks / OTel traces; never prompts, responses, tool arguments or results).

Turning a connection **on** installs the client's configuration the first time
(see server.agent_config_writer for the backup / preserve / refuse rules) and
sets a runtime switch. Turning it **off** only flips the runtime switch, which
the MCP gate and agent-ingest routes check on every call, so it takes effect
immediately without restarting the client. **remove** uninstalls the
configuration entirely.

The same functions back the dashboard (``/v1/connections``) and the CLI::

    <python> <root>/owg_connect.py list
    <python> <root>/owg_connect.py setup --self              # safe environment routing for any agent
    <python> <root>/owg_connect.py setup --client claude_code # native setup for a known local client
    <python> <root>/owg_connect.py on claude_code            # mcp + observe
    <python> <root>/owg_connect.py off cursor --mcp
    <python> <root>/owg_connect.py remove codex --observe
    <python> <root>/owg_connect.py repair-runtime            # after an upgrade replaced the interpreter

The CLI prints JSON so agents can drive it as easily as people.
"""

import argparse
import json
import os
import re
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from server import agent_config_writer as writer

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "mcp_server" / "launcher.py"
SERVER_NAME = "openworkgraph"
KINDS = ("mcp", "observe")

CODEX_MCP_START = "# >>> OpenWorkGraph MCP context (managed; remove via dashboard) >>>"
CODEX_MCP_END = "# <<< OpenWorkGraph MCP context <<<"


# --- paths -----------------------------------------------------------------------

_home = writer._home


def _app_support(*parts: str) -> Path:
    """Per-user application config directory for desktop apps."""
    home = _home()
    if sys.platform == "darwin":
        return home.joinpath("Library", "Application Support", *parts)
    if sys.platform == "win32" and not os.getenv("OWG_CONNECTIONS_HOME"):
        return Path(os.getenv("APPDATA", str(home / "AppData" / "Roaming"))).joinpath(*parts)
    return home.joinpath(".config", *parts)


def _codex_home() -> Path:
    return writer.codex_config_path().parent


def _data_dir() -> Path:
    return Path(os.getenv("WORKFLOW_OBSERVER_DATA", ROOT / "data"))


# --- agent bootstrap / stable installed runtime --------------------------------

def _same_path(left: Path, right: Path) -> bool:
    try:
        return left.expanduser().resolve() == right.expanduser().resolve()
    except Exception:
        return os.path.normcase(os.path.abspath(str(left))) == os.path.normcase(os.path.abspath(str(right)))


def _installed_root_candidates() -> list[Path]:
    """Stable per-user OpenWorkGraph source roots, never arbitrary checkouts."""
    candidates: list[Path] = []
    override = str(os.getenv("OWG_INSTALLED_ROOT") or "").strip()
    if override:
        candidates.append(Path(override).expanduser())

    home = _home()
    if sys.platform == "darwin":
        candidates.append(home / "Library" / "Application Support" / "WorkflowObserver")
    elif sys.platform == "win32":
        local = Path(os.getenv("LOCALAPPDATA", str(home / "AppData" / "Local"))) / "OpenWorkGraph"
        # The offline/clickable installer keeps mutable source in this payload
        # subdirectory. The older ZIP bootstrap installs source at the root.
        candidates.extend([local / ".openworkgraph-src", local])
    elif sys.platform.startswith("linux"):
        # The same location START_ON_LINUX.sh and install_linux.sh use.
        configured = str(os.getenv("OWG_LINUX_INSTALL_DIR") or "").strip()
        data_home = str(os.getenv("XDG_DATA_HOME") or "").strip()
        candidates.append(Path(configured) if configured else
                          (Path(data_home) if data_home else home / ".local" / "share") / "openworkgraph")

    unique: list[Path] = []
    for candidate in candidates:
        if not any(_same_path(candidate, seen) for seen in unique):
            unique.append(candidate)
    return unique


def _installed_python(root: Path) -> Path | None:
    """Return a durable interpreter shipped/created by an installed OWG runtime."""
    override = str(os.getenv("OWG_INSTALLED_PYTHON") or "").strip()
    if override:
        candidate = Path(override).expanduser()
        if candidate.is_file():
            return candidate

    for candidate in (
        root / ".venv" / "bin" / "python",
        root / ".venv" / "Scripts" / "python.exe",
    ):
        if candidate.is_file():
            return candidate

    marker = root / "EMBEDDED_PYTHONW.txt"
    if marker.is_file():
        try:
            pythonw = root / marker.read_text(encoding="utf-8").strip()
            python = pythonw.with_name("python.exe")
            if python.is_file():
                return python
        except Exception:
            pass

    if sys.platform == "darwin":
        for app in (
            Path("/Applications/OpenWorkGraph.app"),
            _home() / "Applications" / "OpenWorkGraph.app",
        ):
            payload = app / "Contents" / "Resources" / "openworkgraph"
            embedded = payload / "EMBEDDED_PYTHON.txt"
            if not embedded.is_file():
                continue
            try:
                candidate = payload / embedded.read_text(encoding="utf-8").strip()
            except Exception:
                continue
            if candidate.is_file():
                return candidate
    return None


def _find_installed_runtime() -> tuple[Path, Path | None] | None:
    for root in _installed_root_candidates():
        if (root / "owg_connect.py").is_file() and (root / "mcp_server" / "launcher.py").is_file():
            return root, _installed_python(root)
    return None


def _install_instruction() -> dict[str, Any]:
    if sys.platform == "darwin":
        return {
            "platform": "macos",
            "command": [
                "/bin/bash",
                "-lc",
                "curl -fsSL https://github.com/KAVentures/openworkgraph/releases/latest/download/install.sh | bash",
            ],
            "human_action": "Approve macOS Accessibility/Input Monitoring when OpenWorkGraph asks.",
        }
    if sys.platform == "win32":
        return {
            "platform": "windows",
            "command": [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                "irm https://github.com/KAVentures/openworkgraph/releases/latest/download/install.ps1 | iex",
            ],
            "human_action": "Approve any Windows security/permission prompts shown by the installer.",
        }
    if sys.platform.startswith("linux"):
        # Published releases have no Linux package yet, so install the committed
        # code of this checkout with the repository's own Linux installer.
        source = Path(__file__).resolve().parents[1]
        installer = source / "platform" / "distribution" / "installers" / "install_linux.sh"
        if installer.is_file() and (source / ".git").exists():
            return {
                "platform": "linux",
                "command": ["/bin/bash", str(installer), "--from-checkout"],
                "human_action": "Install xdotool with the system package manager to record window titles on X11.",
            }
    return {
        "platform": sys.platform,
        "command": [],
        "human_action": "Install OpenWorkGraph using the repository's supported local-install instructions, then rerun setup.",
    }


def _setup_access_status() -> dict[str, Any]:
    try:
        from .ai_access import ai_access_enabled
        enabled: bool | None = ai_access_enabled()
    except Exception:
        enabled = None
    return {
        "changed": False,
        "currently_enabled": enabled,
        "required": True,
        "instruction": "OpenWorkGraph AI access remains a human-controlled setting. If access is off, ask the person to enable it in the local dashboard.",
    }


def _external_client_id(name: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "_", str(name or "").strip().lower()).strip("_")
    clean = clean[:48] or "agent"
    return f"external_{clean}"


def _remote_gateway_result(name: str = "") -> dict[str, Any]:
    """Describe the only supported remote path without pretending this checkout is the user's machine."""
    return {
        "status": "needs_gateway",
        "environment": "remote",
        "agent_name": str(name or "").strip(),
        "writes_performed": False,
        "do_not_install_here": True,
        "reason": (
            "This agent runs outside the user's OpenWorkGraph computer. Installing the desktop companion "
            "in this environment would observe the wrong machine."
        ),
        "remote_mcp": {
            "transport": "streamable_http",
            "endpoint": "https://owg.your-company.example/mcp",
            "authentication": "delegated OIDC",
            "prerequisites": [
                "the user's computer is enrolled in a customer-controlled OpenWorkGraph Gateway",
                "the Gateway has per-person remote MCP and delegated OIDC configured",
                "the user's permitted evidence has synchronized to that Gateway",
            ],
        },
        "repo_alone_is_enough": False,
        "instruction": (
            "Do not ask for a local client id and do not install OpenWorkGraph in this sandbox. "
            "If the user has a configured organization Gateway, ask for or use its public HTTPS /mcp "
            "resource through this AI's normal remote-MCP connection flow. Otherwise remote access is "
            "not available from the GitHub repository alone."
        ),
    }


def _generic_local_descriptor(name: str, installed_root: Path, python: Path) -> dict[str, Any]:
    client_id = _external_client_id(name)
    return {
        "status": "descriptor",
        "environment": "local",
        "integration": "generic_local_mcp",
        "client_name": str(name or "").strip() or "Unknown local MCP client",
        "client_id": client_id,
        "writes_performed": False,
        "installed_root": str(installed_root),
        "connection": {
            "name": SERVER_NAME,
            "transport": "stdio",
            "command": str(python),
            "args": [str(installed_root / "mcp_server" / "launcher.py"), "--client", client_id],
        },
        "observe_changed": False,
        "ai_access": _setup_access_status(),
        "instruction": (
            "Register this stdio MCP descriptor using your own native MCP registration mechanism. "
            "OpenWorkGraph does not know this client's config format and therefore will not guess or "
            "edit another product's files. Do not enable Observe unless the person separately asks."
        ),
    }


def setup_self(*, local: bool = False, remote: bool = False, name: str = "") -> dict[str, Any]:
    """Route an arbitrary agent without guessing whether its shell is the user's computer."""
    if local and remote:
        raise ValueError("--local and --remote are mutually exclusive")
    if remote:
        return _remote_gateway_result(name)
    if not local:
        installed = _find_installed_runtime()
        detected = [cid for cid, client in CLIENTS.items() if client.detect().exists()]
        return {
            "status": "environment_required",
            "writes_performed": False,
            "installed_runtime_found": installed is not None,
            "detected_known_clients": detected,
            "instruction": (
                "Decide whether this shell is running on the user's actual OpenWorkGraph computer. "
                "If yes, rerun setup --self --local --name <your-agent-name> (or use --client <id> "
                "for a supported client). If this is a cloud/remote/sandbox environment, rerun "
                "setup --self --remote --name <your-agent-name>. Do not infer local merely from OS."
            ),
        }

    installed = _find_installed_runtime()
    if installed is None:
        install = _install_instruction()
        if not install["command"]:
            return {
                "status": "unsupported_local_platform",
                "environment": "local",
                "writes_performed": False,
                "platform": install["platform"],
                "reason": "No OpenWorkGraph installer is available for this platform from this copy of the code.",
                "instruction": (
                    "Do not install the companion into a different remote machine. If this is truly the user's "
                    "Linux workstation, clone the repository with Git and rerun from that clone; a downloaded "
                    "archive cannot identify which commit would be installed."
                ),
            }
        return {
            "status": "needs_install",
            "environment": "local",
            "writes_performed": False,
            "install": install,
            "then": "Rerun setup --self --local --name <your-agent-name> after installation.",
            "ai_access": {"changed": False},
        }

    installed_root, python = installed
    if python is None:
        return {
            "status": "needs_runtime",
            "environment": "local",
            "writes_performed": False,
            "installed_root": str(installed_root),
            "instruction": "Open OpenWorkGraph once so its private runtime is available, then rerun setup.",
            "ai_access": {"changed": False},
        }
    return _generic_local_descriptor(name, installed_root, python)


def setup_connection(client_id: str, *, allow_source: bool = False) -> dict[str, Any]:
    """Safely bootstrap one local AI's MCP context connection.

    A GitHub checkout is an installation contract, not the durable runtime.
    By default this refuses to save an MCP command pointing into an arbitrary
    clone. allow_source is an explicit developer escape hatch.
    """
    if client_id not in CLIENTS:
        raise KeyError(client_id)

    if allow_source:
        connected = change(client_id, "on", ("mcp",))
        return {
            "status": "configured",
            "runtime": "source_override",
            "source_root": str(ROOT),
            "connection": connected,
            "observe_changed": False,
            "ai_access": _setup_access_status(),
            "warning": "Development override: MCP points at this source checkout.",
        }

    installed = _find_installed_runtime()
    if installed is None:
        return {
            "status": "needs_install",
            "writes_performed": False,
            "client": client_id,
            "install": _install_instruction(),
            "then": f"Rerun owg_connect.py setup --client {client_id}.",
            "ai_access": {"changed": False},
        }

    installed_root, python = installed
    if python is None:
        return {
            "status": "needs_runtime",
            "writes_performed": False,
            "client": client_id,
            "installed_root": str(installed_root),
            "instruction": "Open OpenWorkGraph once so its private runtime is available, then rerun setup.",
            "ai_access": {"changed": False},
        }

    if not _same_path(ROOT, installed_root) or not _same_path(Path(sys.executable), python):
        return {
            "status": "delegate",
            "writes_performed": False,
            "client": client_id,
            "installed_root": str(installed_root),
            "command": [str(python), str(installed_root / "owg_connect.py"), "on", client_id, "--mcp"],
            "instruction": "Execute this command exactly. It uses the installed runtime's backward-compatible MCP-only connection command.",
            "ai_access": {"changed": False},
        }

    connected = change(client_id, "on", ("mcp",))
    return {
        "status": "configured",
        "runtime": "installed",
        "installed_root": str(installed_root),
        "connection": connected,
        "observe_changed": False,
        "ai_access": _setup_access_status(),
    }


# --- MCP launch entry ---------------------------------------------------------

def mcp_command(client: str) -> tuple[str, list[str]]:
    return sys.executable, [str(LAUNCHER), "--client", client]


def _json_entry(client: str, style: str) -> dict[str, Any]:
    command, args = mcp_command(client)
    if style == "claude_code":
        return {"type": "stdio", "command": command, "args": args, "env": {}}
    if style == "vscode":
        return {"type": "stdio", "command": command, "args": args}
    if style == "copilot_cli":
        return {"type": "local", "command": command, "args": args, "env": {}, "tools": ["*"]}
    return {"command": command, "args": args}


# --- JSON mcpServers-style files ----------------------------------------------

def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise writer.ConfigConflict(f"{path} is not valid JSON; fix it or use manual setup") from exc
    if not isinstance(data, dict):
        raise writer.ConfigConflict(f"{path} is not a JSON object; use manual setup")
    return data


def _json_mcp_installed(path: Path, key: str) -> bool:
    try:
        servers = _load_json(path).get(key)
    except writer.ConfigConflict:
        return False
    return isinstance(servers, dict) and SERVER_NAME in servers


def _json_mcp_install(path: Path, key: str, entry: dict[str, Any]) -> dict[str, Any]:
    data = _load_json(path)
    servers = data.setdefault(key, {})
    if not isinstance(servers, dict):
        raise writer.ConfigConflict(f"'{key}' in {path} has an unexpected shape; use manual setup")
    if servers.get(SERVER_NAME) == entry:
        return {"path": str(path), "backup": None}
    servers[SERVER_NAME] = entry
    backup = writer._backup(path)
    writer._atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    # Some clients (notably Claude Code with ~/.claude.json) rewrite their file
    # while running; confirm the entry actually landed.
    if not _json_mcp_installed(path, key):
        raise writer.ConfigConflict(f"{path} was changed by another program during the write; try again")
    return {"path": str(path), "backup": backup}


def _json_mcp_remove(path: Path, key: str) -> dict[str, Any]:
    if not path.exists():
        return {"path": str(path), "backup": None}
    data = _load_json(path)
    servers = data.get(key)
    if not isinstance(servers, dict) or SERVER_NAME not in servers:
        return {"path": str(path), "backup": None}
    del servers[SERVER_NAME]
    backup = writer._backup(path)
    writer._atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return {"path": str(path), "backup": backup}


# --- Codex TOML [mcp_servers.openworkgraph] -----------------------------------

def _codex_mcp_path() -> Path:
    # Same file as Codex observation, so both managed blocks live together.
    return writer.codex_config_path()


def _codex_mcp_installed() -> bool:
    path = _codex_mcp_path()
    return path.exists() and CODEX_MCP_START in path.read_text(encoding="utf-8")


def _codex_mcp_install(command: str | None = None) -> dict[str, Any]:
    path = _codex_mcp_path()
    original = path.read_text(encoding="utf-8") if path.exists() else ""
    remainder, _ = writer._strip_codex_block(original, CODEX_MCP_START, CODEX_MCP_END)
    parsed = writer._parse_toml(remainder, path)
    if SERVER_NAME in (parsed.get("mcp_servers") or {}):
        raise writer.ConfigConflict(
            f"{path} already defines [mcp_servers.{SERVER_NAME}] by hand; remove it or keep using it"
        )
    default_command, args = mcp_command("codex")
    command = command or default_command
    block = "\n".join([
        CODEX_MCP_START,
        f"[mcp_servers.{SERVER_NAME}]",
        f"command = {json.dumps(command)}",
        "args = [" + ", ".join(json.dumps(a) for a in args) + "]",
        CODEX_MCP_END,
        "",
    ])
    body = remainder.rstrip("\n")
    updated = (body + "\n\n" if body else "") + block
    generated = writer._parse_generated_toml(updated, path, f"the [mcp_servers.{SERVER_NAME}] entry")
    if SERVER_NAME not in (generated.get("mcp_servers") or {}):
        raise writer.ConfigConflict("Generated Codex MCP configuration did not validate; use manual setup")
    if updated == original:
        return {"path": str(path), "backup": None}
    backup = writer._backup(path)
    writer._atomic_write(path, updated)
    return {"path": str(path), "backup": backup}


def _codex_mcp_remove() -> dict[str, Any]:
    path = _codex_mcp_path()
    if not path.exists():
        return {"path": str(path), "backup": None}
    original = path.read_text(encoding="utf-8")
    remainder, removed = writer._strip_codex_block(original, CODEX_MCP_START, CODEX_MCP_END)
    if not removed:
        result: dict[str, Any] = {"path": str(path), "backup": None}
        if _codex_named_by_hand():
            result["message"] = (f"Codex is switched off. Your own [mcp_servers.{SERVER_NAME}] entry is still in "
                                 f"{path}; delete it there if you no longer want it.")
        return result
    writer._parse_toml(remainder, path)
    backup = writer._backup(path)
    writer._atomic_write(path, remainder)
    return {"path": str(path), "backup": backup}


# --- entries that do not say which app they belong to ---------------------------
#
# The per-app switch is looked up by the client id the launcher receives. An
# entry saved without one (the v0.88 copy-paste config, a hand registration)
# starts a server the switch cannot recognize, so it needs its own handling.

_OWG_LAUNCH = re.compile(r"(?<![\w.-])mcp_server[./\\]+(compact_stdio|secure_stdio|launcher|main)(?:\.py)?(?![\w.-])")
_LAUNCH_CLIENT = re.compile(r"\s--client\s+[\"']?([\w.-]+)")
_ENV_CLIENT = re.compile(r"\bOWG_MCP_CLIENT=[\"']?([\w.-]+)")
_OWG_EVIDENCE = re.compile(r"openworkgraph|workflow_?observer|OWG_", re.I)


@dataclass(frozen=True)
class Unscoped:
    """An OpenWorkGraph entry in one app's config that does not name that app."""
    name: str
    client: str  # the other client id it sends, or "" when it sends none
    problem: str | None  # why it cannot start at all, if so


def _unscoped_entry(name: str, entry: Any, client: str) -> Unscoped | None:
    """The entry when it starts OpenWorkGraph without naming ``client``, else None."""
    if not isinstance(entry, dict):
        return None
    args = entry.get("args")
    args = [a for a in args if isinstance(a, str)] if isinstance(args, list) else []
    env = entry.get("env")
    env = env if isinstance(env, dict) else {}
    text = " ".join([str(entry.get("command") or ""), *args])
    launch = _OWG_LAUNCH.search(text)
    if launch is None:
        return None
    if launch[1] in {"launcher", "main"}:
        # "mcp_server" is a common package name: ask for a sign that it is ours.
        evidence = " ".join([str(name), text, str(entry.get("cwd") or ""), *map(str, env), *map(str, env.values())])
        if str(ROOT) not in evidence and not _OWG_EVIDENCE.search(evidence):
            return None
    # Only launcher.py reads --client; the module entry points ignore it.
    found = _LAUNCH_CLIENT.search(text, launch.end()) if launch[1] == "launcher" else None
    found = found or _ENV_CLIENT.search(text)
    sent = found[1] if found else str(env.get("OWG_MCP_CLIENT") or "").strip()
    if sent == client:
        return None
    return Unscoped(str(name), sent, _mcp_entry_problem(entry.get("command"), entry.get("args")))


def _json_server_maps(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    """The app-wide server list first, then Claude Code's per-project lists."""
    projects = data.get("projects") if key == "mcpServers" else None
    holders = [data, *(projects.values() if isinstance(projects, dict) else [])]
    return [h[key] for h in holders if isinstance(h, dict) and isinstance(h.get(key), dict)]


def _json_unscoped(path: Path, key: str, client: str) -> list[Unscoped]:
    found = [_unscoped_entry(name, entry, client)
             for servers in _json_server_maps(_load_json(path), key) for name, entry in servers.items()]
    return [item for item in found if item]


def _scoped_entry(old: dict[str, Any], client: str, style: str) -> dict[str, Any]:
    """The managed entry, keeping the person's other settings (timeouts, env, ...)."""
    managed = _json_entry(client, style)
    kept = {k: v for k, v in old.items() if k not in {"command", "args", "env", "cwd", "type"}}
    env = old.get("env") if isinstance(old.get("env"), dict) else {}
    # The launcher sets its own import path and client id.
    env = {k: v for k, v in env.items() if k not in {"PYTHONPATH", "OWG_MCP_CLIENT"}}
    if env or "env" in managed:
        managed["env"] = env
    return {**managed, **kept}


def _json_rescope(path: Path, key: str, client: str, style: str, remove: bool = False) -> dict[str, Any]:
    """Make this app's unnamed entries name it, or delete them when removing."""
    data = _load_json(path)
    app_wide = data.get(key)
    replaced: list[str] = []
    for servers in _json_server_maps(data, key):
        names = [name for name, entry in servers.items() if _unscoped_entry(name, entry, client)]
        if not names:
            continue
        replaced += names
        source = SERVER_NAME if SERVER_NAME in names else names[0]
        entry = _scoped_entry(servers[source], client, style)
        if remove:
            keep = None
        elif servers is not app_wide or (SERVER_NAME in servers and SERVER_NAME not in names
                                         and not _names_client(servers[SERVER_NAME], client)):
            keep = source  # a project entry, or our name is taken by something unrecognized
        elif SERVER_NAME in servers and SERVER_NAME not in names:
            keep = None  # a correct entry already exists; the others are duplicates
        else:
            keep = SERVER_NAME
        for name in names:
            if name != keep:
                del servers[name]
        if keep:
            servers[keep] = entry
    if not replaced:
        return {"path": str(path), "backup": None}
    backup = writer._backup(path)
    writer._atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    if _json_unscoped(path, key, client):
        raise writer.ConfigConflict(f"{path} was changed by another program during the write; try again")
    return {"path": str(path), "backup": backup, "replaced_entries": replaced}


def _names_client(entry: Any, client: str) -> bool:
    """True for an OpenWorkGraph entry that already names this app."""
    if not isinstance(entry, dict):
        return False
    # Ask the same check as if the entry were expected to name nobody.
    other = _unscoped_entry(SERVER_NAME, entry, "")
    return other is not None and other.client == client


def _codex_unscoped() -> list[Unscoped]:
    path = _codex_mcp_path()
    if not path.exists():
        return []
    servers = writer._parse_toml(path.read_text(encoding="utf-8"), path).get("mcp_servers")
    found = [_unscoped_entry(name, entry, "codex") for name, entry in (servers if isinstance(servers, dict) else {}).items()]
    return [item for item in found if item]


def _codex_named_by_hand() -> bool:
    """A hand-written [mcp_servers.openworkgraph] that already names Codex."""
    try:
        return _codex_mcp_path().exists() and _names_client(_codex_mcp_server(), "codex")
    except writer.ConfigConflict:
        return False


def _update_by_hand(target: "Target", entries: list[Unscoped]) -> str:
    names = ", ".join(entry.name for entry in entries)
    return (f"In {target.path()}, change the args of {names} to {json.dumps(target.named_args)} "
            "or delete the entry, then restart the app. OpenWorkGraph does not rewrite entries added there by hand.")


# --- re-point entries after an upgrade replaced the interpreter -----------------
#
# The Windows setup program removes the previous bundled Python runtime on
# upgrade. Releases before the version-independent runtime folder named it
# after the exact CPython version, so MCP entries and hooks written by an older
# release can point at an interpreter that no longer exists. Re-point only this
# installation's own entries whose interpreter file is gone; leave everything
# else (other servers, other checkouts, working interpreters, on/off switches)
# exactly as it is.

def _missing_interpreter(command: Any) -> bool:
    if not isinstance(command, str) or not command.strip():
        return False
    path = Path(command)
    return path.is_absolute() and not path.is_file()


def _replacement_interpreter(old: str) -> str:
    """The running interpreter, keeping python.exe vs pythonw.exe when both exist."""
    current = Path(sys.executable)
    name = old.replace("\\", "/").rsplit("/", 1)[-1]
    sibling = current.with_name(name) if name else current
    return str(sibling if name and sibling.is_file() else current)


def _hook_parts(command: Any, marker: str) -> tuple[str, str] | None:
    """(root folder, interpreter) of an OpenWorkGraph hook command, else None.

    Hook commands are ``cd [/d] <root> && <python> -m <marker>`` (see
    adapters.claude_code_hook.hook_command), quoted for the platform's shell.
    """
    import shlex

    if not isinstance(command, str):
        return None
    windows = os.name == "nt"
    try:
        parts = shlex.split(command, posix=not windows)
    except ValueError:
        return None
    if windows:
        parts = [p[1:-1] if len(p) >= 2 and p[0] == p[-1] == '"' else p for p in parts]
    head = ["cd", "/d"] if windows else ["cd"]
    n = len(head)
    if parts[:n] != head or len(parts) != n + 5 or parts[n + 1] != "&&" or parts[n + 3:] != ["-m", marker]:
        return None
    return parts[n], parts[n + 2]


def _hook_interpreter(command: Any, marker: str) -> str | None:
    """Interpreter of an OpenWorkGraph hook command for this installation, else None."""
    from adapters.claude_code_hook import PROJECT_ROOT

    parsed = _hook_parts(command, marker)
    if parsed is None or not _same_path(Path(parsed[0]), Path(PROJECT_ROOT)):
        return None
    return parsed[1]


def _stale_hook_interpreter(commands: list[Any], marker: str) -> str | None:
    for command in commands:
        python = _hook_interpreter(command, marker)
        if python is not None and _missing_interpreter(python):
            return python
    return None


def _hook_problem(commands: list[Any], marker: str) -> str | None:
    """Why an OpenWorkGraph hook can no longer start, else None."""
    for command in commands:
        parsed = _hook_parts(command, marker)
        if parsed is None:
            continue
        root, python = parsed
        if Path(root).is_absolute() and not Path(root).is_dir():
            return f"The OpenWorkGraph folder it starts from ({root}) no longer exists."
        if _missing_interpreter(python):
            return f"The Python it starts ({python}) no longer exists."
    return None


def _mcp_entry_problem(command: Any, args: Any) -> str | None:
    """Why an OpenWorkGraph MCP entry can no longer start, else None."""
    if isinstance(args, list) and args and isinstance(args[0], str):
        launcher = Path(args[0])
        if (launcher.name == "launcher.py" and launcher.parent.name == "mcp_server"
                and launcher.is_absolute() and not launcher.is_file()):
            return f"The OpenWorkGraph launcher it starts ({launcher}) no longer exists."
    if _missing_interpreter(command):
        return f"The Python it starts ({command}) no longer exists."
    return None


def _json_mcp_problem(path: Path, key: str) -> str | None:
    servers = _load_json(path).get(key)
    entry = servers.get(SERVER_NAME) if isinstance(servers, dict) else None
    return _mcp_entry_problem(entry.get("command"), entry.get("args")) if isinstance(entry, dict) else None


def _codex_mcp_server() -> dict[str, Any]:
    path = _codex_mcp_path()
    server = (writer._parse_toml(path.read_text(encoding="utf-8"), path).get("mcp_servers") or {}).get(SERVER_NAME)
    return server if isinstance(server, dict) else {}


def _codex_mcp_problem() -> str | None:
    if not (_codex_mcp_installed() or _codex_named_by_hand()):
        return None
    server = _codex_mcp_server()
    return _mcp_entry_problem(server.get("command"), server.get("args"))


def _cursor_hook_commands() -> list[Any]:
    from server import agent_observe_presets as presets

    path = _home() / ".cursor" / "hooks.json"
    if not path.exists():
        return []
    hooks = presets._load_cursor(path).get("hooks") or {}
    return [h.get("command") for handlers in hooks.values() for h in handlers if isinstance(h, dict)]


def _cursor_observe_problem() -> str | None:
    from adapters.cursor_hook import OWG_MARKER

    return _hook_problem(_cursor_hook_commands(), OWG_MARKER)


def _claude_observe_problem() -> str | None:
    commands = _claude_handler_commands(writer._load_claude(writer.claude_settings_path()))
    return _hook_problem(commands, writer.CLAUDE_HOOK_MARKER)


def _claude_observe_repair() -> dict[str, Any]:
    """Rewrite Claude Code's OpenWorkGraph hooks for this installation.

    Unlike a first install, this never switches the session brief on; it only
    re-points the brief hook when one is already installed and broken.
    """
    from adapters import claude_code_brief, claude_code_hook

    result = writer.claude_connect(claude_code_hook.settings_fragment)
    commands = _claude_handler_commands(writer._load_claude(writer.claude_settings_path()))
    if _hook_problem(commands, writer.CLAUDE_BRIEF_MARKER):
        result["session_start_brief"] = writer.claude_brief_connect(claude_code_brief.hook_handler)
    return result


def _claude_handler_commands(data: dict[str, Any]) -> list[Any]:
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return []
    return [
        handler.get("command")
        for groups in hooks.values() if isinstance(groups, list)
        for group in groups if isinstance(group, dict) and isinstance(group.get("hooks"), list)
        for handler in group["hooks"] if isinstance(handler, dict)
    ]


Repaired = list[tuple[str, str, dict[str, Any]]]  # (kind, old interpreter, write result)


def _repair_json_mcp(path: Path, key: str) -> Repaired:
    servers = _load_json(path).get(key)
    entry = servers.get(SERVER_NAME) if isinstance(servers, dict) else None
    if not isinstance(entry, dict):
        return []
    args = entry.get("args")
    if not (isinstance(args, list) and args and isinstance(args[0], str) and _same_path(Path(args[0]), LAUNCHER)):
        return []  # another checkout's entry: never take it over
    old = entry.get("command")
    if not _missing_interpreter(old):
        return []
    return [("mcp", old, _json_mcp_install(path, key, {**entry, "command": _replacement_interpreter(old)}))]


def _codex_mcp_repoint(old: str) -> dict[str, Any]:
    """Change only the stale, generated command; preserve all other TOML."""
    path = _codex_mcp_path()
    original = path.read_text(encoding="utf-8")
    conflict = writer.ConfigConflict(
        f"{path}: cannot safely re-point the managed MCP command; nothing was changed. Repair manually."
    )
    if original.count(CODEX_MCP_START) != 1 or original.count(CODEX_MCP_END) != 1:
        raise conflict
    start = original.index(CODEX_MCP_START)
    end = original.find(CODEX_MCP_END, start)
    if end < 0:
        raise conflict
    expected = writer._parse_toml(original, path)
    server = (expected.get("mcp_servers") or {}).get(SERVER_NAME)
    if not isinstance(server, dict) or server.get("command") != old:
        raise conflict
    args = server.get("args")
    if not (isinstance(args, list) and args and isinstance(args[0], str) and _same_path(Path(args[0]), LAUNCHER)):
        raise conflict

    command = _replacement_interpreter(old)
    # Only a single matching generated literal inside the managed block is
    # supported. Refuse ambiguous or hand-altered representations rather than
    # regenerate the block and discard timeout, env, args, or comments.
    pattern = r"(?m)^([ \t]*command[ \t]*=[ \t]*)" + re.escape(json.dumps(old)) + r"(?=[ \t]*(?:#.*)?$)"
    block, matches = re.subn(pattern, lambda m: m.group(1) + json.dumps(command), original[start:end])
    updated = original[:start] + block + original[end:]
    server["command"] = command
    if matches != 1 or writer._parse_toml(updated, path) != expected:
        raise conflict
    if path.read_text(encoding="utf-8") != original:
        raise conflict
    backup = writer._backup(path)
    writer._atomic_write(path, updated)
    return {"path": str(path), "backup": backup}


def _codex_mcp_repair() -> dict[str, Any]:
    server = _codex_mcp_server()
    args = server.get("args")
    old = server.get("command")
    if (isinstance(args, list) and args and isinstance(args[0], str)
            and _same_path(Path(args[0]), LAUNCHER) and _missing_interpreter(old)):
        return _codex_mcp_repoint(old)
    return _codex_mcp_install()


def _repair_codex_mcp() -> Repaired:
    if not _codex_mcp_installed():
        return []
    server = _codex_mcp_server()
    args = server.get("args")
    if not (isinstance(args, list) and args and isinstance(args[0], str) and _same_path(Path(args[0]), LAUNCHER)):
        return []
    old = server.get("command")
    if not _missing_interpreter(old):
        return []
    return [("mcp", old, _codex_mcp_repoint(old))]


def _repair_claude_hooks() -> Repaired:
    from adapters import claude_code_brief, claude_code_hook

    path = writer.claude_settings_path()
    commands = _claude_handler_commands(writer._load_claude(path))
    repaired: Repaired = []
    old = _stale_hook_interpreter(commands, writer.CLAUDE_HOOK_MARKER)
    if old:
        new = _replacement_interpreter(old)
        repaired.append(("observe", old, writer.claude_connect(lambda: claude_code_hook.settings_fragment(new))))
    old = _stale_hook_interpreter(commands, writer.CLAUDE_BRIEF_MARKER)
    if old:
        new = _replacement_interpreter(old)
        repaired.append(("brief", old, writer.claude_brief_connect(lambda: claude_code_brief.hook_handler(new))))
    return repaired


def _repair_cursor_hooks() -> Repaired:
    from adapters.cursor_hook import OWG_MARKER
    from server import agent_observe_presets as presets

    old = _stale_hook_interpreter(_cursor_hook_commands(), OWG_MARKER)
    if not old:
        return []
    path = _home() / ".cursor" / "hooks.json"
    return [("observe", old, presets.cursor_connect(path, command=_replacement_interpreter(old)))]


def repair_runtime_paths() -> dict[str, Any]:
    """Re-point this installation's AI app entries whose interpreter was removed.

    Run by the Windows setup program after an upgrade and by the tray at start.
    It never installs anything new and never changes an on/off switch.
    """
    repaired: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    def attempt(client_id: str, kind: str, step: Callable[[], Repaired]) -> None:
        # One unreadable or hand-edited file must not stop the others.
        try:
            outcome = step()
        except (writer.ConfigConflict, OSError, ValueError) as exc:
            errors.append({"client": client_id, "kind": kind, "error": str(exc)})
            return
        for item_kind, old, result in outcome:
            repaired.append({"client": client_id, "kind": item_kind, "from": old,
                             "path": result.get("path"), "backup": result.get("backup")})

    for client in CLIENTS.values():
        if client.id == "codex":
            attempt("codex", "mcp", _repair_codex_mcp)
        elif client.mcp is not None:
            target_path = client.mcp.path
            key = "servers" if client.id == "vscode" else "mcpServers"
            attempt(client.id, "mcp", lambda p=target_path, k=key: _repair_json_mcp(p(), k))
    attempt("claude_code", "observe", _repair_claude_hooks)
    attempt("cursor", "observe", _repair_cursor_hooks)
    return {"repaired": repaired, "errors": errors, "interpreter": sys.executable}


# --- registry -------------------------------------------------------------------

@dataclass(frozen=True)
class Target:
    path: Callable[[], Path]
    installed: Callable[[], bool]
    install: Callable[[], dict[str, Any]]
    remove: Callable[[], dict[str, Any]]
    applies: str  # when a fresh install takes effect
    # Long-running apps load MCP/telemetry config only at startup. When set,
    # a matching process that started before the install is reported as
    # "restart needed" instead of silently waiting.
    process: Callable[[str, list[str]], str] | None = None
    # Why an installed entry can no longer start (e.g. its Python or launcher
    # was removed by an upgrade), else None. Status then reports needs_repair.
    problem: Callable[[], str | None] | None = None
    # How "on" fixes such an entry; defaults to install(), which rewrites it.
    repair: Callable[[], dict[str, Any]] | None = None
    # MCP only: entries that start OpenWorkGraph without naming this app, how to
    # rewrite them (True deletes them instead), and the args a correct one has.
    # rescope is None where OpenWorkGraph never edits hand-written entries.
    unscoped: Callable[[], list[Unscoped]] | None = None
    rescope: Callable[[bool], dict[str, Any]] | None = None
    named_args: tuple[str, ...] = ()


def _json_target(path_fn: Callable[[], Path], key: str, client: str, style: str, applies: str,
                 process: Callable[[str, list[str]], str] | None = None) -> Target:
    return Target(
        path=path_fn,
        installed=lambda: _json_mcp_installed(path_fn(), key),
        install=lambda: _json_mcp_install(path_fn(), key, _json_entry(client, style)),
        remove=lambda: _json_mcp_remove(path_fn(), key),
        applies=applies,
        process=process,
        problem=lambda: _json_mcp_problem(path_fn(), key),
        unscoped=lambda: _json_unscoped(path_fn(), key, client),
        rescope=lambda remove: _json_rescope(path_fn(), key, client, style, remove),
        named_args=tuple(mcp_command(client)[1]),
    )


# --- restart detection ----------------------------------------------------------

def _codex_process(exe: str, cmdline: list[str]) -> str:
    """Return a human app name if this is a Codex engine process, else ''."""
    first = cmdline[0] if cmdline else exe
    if Path(first).name.lower() not in {"codex", "codex.exe"}:
        return ""
    return "the ChatGPT app" if "ChatGPT.app" in first else "Codex"


def _claude_desktop_process(exe: str, cmdline: list[str]) -> str:
    first = cmdline[0] if cmdline else exe
    if first.endswith("Claude.app/Contents/MacOS/Claude") or (
        "AnthropicClaude" in first and Path(first).name.lower() == "claude.exe"
    ):
        return "Claude Desktop"
    return ""


_PROCESS_CACHE: dict[str, Any] = {"at": 0.0, "procs": []}


def _processes() -> list[tuple[str, list[str], float]]:
    """(exe, cmdline, start time) for running processes, cached briefly."""
    import time
    now = time.monotonic()
    if now - _PROCESS_CACHE["at"] < 4.0:
        return _PROCESS_CACHE["procs"]
    procs: list[tuple[str, list[str], float]] = []
    try:
        import psutil
        for proc in psutil.process_iter(["exe", "cmdline", "create_time"]):
            try:
                info = proc.info
                procs.append((str(info.get("exe") or ""), [str(x) for x in (info.get("cmdline") or [])],
                              float(info.get("create_time") or 0)))
            except Exception:
                continue
    except Exception:
        procs = []
    _PROCESS_CACHE.update(at=now, procs=procs)
    return procs


def _running_since(match: Callable[[str, list[str]], str]) -> tuple[float, str] | None:
    """Earliest start time of a running process the matcher recognizes."""
    found: tuple[float, str] | None = None
    for exe, cmdline, started in _processes():
        try:
            name = match(exe, cmdline)
        except Exception:
            continue
        if name and started and (found is None or started < found[0]):
            found = (started, name)
    return found


def _installed_at(client_id: str, kind: str, path: Path) -> float | None:
    recorded = ((_read_switches().get("installed_at") or {}).get(kind) or {}).get(client_id)
    backups = [p.stat().st_mtime for p in path.parent.glob(f"{path.name}.owg-backup-*") if p.exists()]
    candidates = [float(recorded)] if recorded else []
    candidates += [max(backups)] if backups else []
    return max(candidates) if candidates else None


def _restart_needed(client_id: str, kind: str, target: Target) -> dict[str, Any] | None:
    if target.process is None:
        return None
    installed_at = _installed_at(client_id, kind, target.path())
    running = _running_since(target.process)
    if installed_at is None or running is None or running[0] >= installed_at:
        return None
    from datetime import datetime, timezone
    return {
        "app": running[1],
        "running_since": datetime.fromtimestamp(running[0], timezone.utc).isoformat(),
    }


def _claude_observe() -> Target:
    from adapters.claude_code_hook import settings_fragment

    def install() -> dict[str, Any]:
        result = writer.claude_connect(settings_fragment)
        # A connected Claude Code client should receive the structural session
        # brief by default. This remains an explicit, reversible local setting.
        from . import agent_brief
        result["session_start_brief"] = agent_brief.set_enabled("claude-code", True)
        return result

    def remove() -> dict[str, Any]:
        result = writer.claude_disconnect()
        from . import agent_brief
        result["session_start_brief"] = agent_brief.set_enabled("claude-code", False)
        return result

    return Target(
        path=writer.claude_settings_path,
        installed=lambda: bool(writer.claude_status().get("configured")),
        install=install,
        remove=remove,
        applies="in new Claude Code sessions",
        problem=_claude_observe_problem,
        repair=_claude_observe_repair,
    )


def _preset_target(path_fn: Callable[[], Path], name: str, applies: str,
                   problem: Callable[[], str | None] | None = None) -> Target:
    from server import agent_observe_presets as presets

    status = getattr(presets, f"{name}_status")
    connect = getattr(presets, f"{name}_connect")
    disconnect = getattr(presets, f"{name}_disconnect")
    return Target(
        path=path_fn,
        installed=lambda: bool(status(path_fn()).get("configured")),
        install=lambda: connect(path_fn()),
        remove=lambda: disconnect(path_fn()),
        applies=applies,
        problem=problem,
    )


def _copilot_observe() -> Target:
    return _preset_target(lambda: _app_support("Code", "User", "settings.json"), "copilot", "after VS Code reloads its window")


def _gemini_observe() -> Target:
    return _preset_target(lambda: _home() / ".gemini" / "settings.json", "gemini", "in new Gemini CLI sessions")


def _cursor_observe() -> Target:
    return _preset_target(lambda: _home() / ".cursor" / "hooks.json", "cursor", "after Cursor restarts",
                          _cursor_observe_problem)


def _codex_observe() -> Target:
    def install() -> dict[str, Any]:
        from adapters._agent_client import _base_url
        from adapters.codex_config import config_snippet
        from server.agent_auth import ensure_agent_ingest_token
        return writer.codex_connect(config_snippet(token=ensure_agent_ingest_token(), base_url=_base_url()))
    return Target(
        path=writer.codex_config_path,
        installed=lambda: bool(writer.codex_status().get("configured")),
        install=install,
        remove=writer.codex_disconnect,
        applies="the next time Codex starts",
        process=_codex_process,
    )


@dataclass(frozen=True)
class Client:
    id: str
    label: str
    detect: Callable[[], Path]
    mcp: Target | None
    observe: Callable[[], Target] | None
    observe_unavailable: str = ""


def _copilot_home() -> Path:
    override = os.getenv("COPILOT_HOME", "").strip()
    return Path(override) if override and not os.getenv("OWG_CONNECTIONS_HOME") else _home() / ".copilot"


def _claude_code_json() -> Path:
    override = os.getenv("OWG_CLAUDE_CODE_MCP_PATH", "").strip()
    return Path(override) if override else _home() / ".claude.json"


CLIENTS: dict[str, Client] = {
    c.id: c for c in [
        Client("claude_code", "Claude Code", lambda: _home() / ".claude",
               _json_target(_claude_code_json, "mcpServers", "claude_code", "claude_code", "in new Claude Code sessions"),
               _claude_observe),
        Client("claude_desktop", "Claude Desktop", lambda: _app_support("Claude"),
               _json_target(lambda: _app_support("Claude", "claude_desktop_config.json"), "mcpServers",
                            "claude_desktop", "plain", "after you quit and reopen Claude Desktop",
                            _claude_desktop_process),
               None, "Claude Desktop has no execution hooks to observe."),
        Client("codex", "Codex", _codex_home,
               Target(_codex_mcp_path, lambda: _codex_mcp_installed() or _codex_named_by_hand(),
                      _codex_mcp_install, _codex_mcp_remove,
                      "in new Codex chats", problem=_codex_mcp_problem, repair=_codex_mcp_repair,
                      unscoped=_codex_unscoped, named_args=tuple(mcp_command("codex")[1])),
               _codex_observe),
        Client("cursor", "Cursor", lambda: _home() / ".cursor",
               _json_target(lambda: _home() / ".cursor" / "mcp.json", "mcpServers", "cursor", "plain",
                            "after Cursor reloads its MCP servers"),
               _cursor_observe),
        Client("vscode", "VS Code + GitHub Copilot", lambda: _app_support("Code", "User"),
               _json_target(lambda: _app_support("Code", "User", "mcp.json"), "servers", "vscode", "vscode",
                            "after VS Code reloads its MCP servers"),
               _copilot_observe),
        Client("windsurf", "Windsurf", lambda: _home() / ".codeium" / "windsurf",
               _json_target(lambda: _home() / ".codeium" / "windsurf" / "mcp_config.json", "mcpServers",
                            "windsurf", "plain", "after Windsurf refreshes its MCP servers"),
               None, "Windsurf does not expose an execution trace to observe."),
        Client("gemini_cli", "Gemini CLI", lambda: _home() / ".gemini",
               _json_target(lambda: _home() / ".gemini" / "settings.json", "mcpServers", "gemini_cli", "plain",
                            "in new Gemini CLI sessions"),
               _gemini_observe),
        Client("copilot_cli", "GitHub Copilot CLI", _copilot_home,
               _json_target(lambda: _copilot_home() / "mcp-config.json", "mcpServers", "copilot_cli",
                            "copilot_cli", "in new Copilot CLI sessions"),
               None, "Copilot CLI observation is not supported yet."),
        Client("kiro", "Kiro", lambda: _home() / ".kiro",
               _json_target(lambda: _home() / ".kiro" / "settings" / "mcp.json", "mcpServers", "kiro", "plain",
                            "after Kiro reloads its MCP servers"),
               None, "Kiro observation is not supported yet."),
        Client("amazon_q", "Amazon Q Developer", lambda: _home() / ".aws" / "amazonq",
               _json_target(lambda: _home() / ".aws" / "amazonq" / "mcp.json", "mcpServers", "amazon_q", "plain",
                            "in new Amazon Q Developer sessions"),
               None, "Amazon Q Developer observation is not supported yet."),
    ]
}


def _target(client: Client, kind: str) -> Target | None:
    if kind == "mcp":
        return client.mcp
    return client.observe() if client.observe else None


# --- runtime switches ---------------------------------------------------------

_LOCK = threading.RLock()
_CACHE: dict[str, Any] = {"mtime": None, "data": {}}


def _switch_path() -> Path:
    return _data_dir() / "connections.json"


def _read_switches() -> dict[str, dict[str, bool]]:
    path = _switch_path()
    with _LOCK:
        try:
            mtime = path.stat().st_mtime_ns
        except FileNotFoundError:
            _CACHE.update(mtime=None, data={})
            return {}
        if _CACHE["mtime"] == mtime:
            return _CACHE["data"]
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        data = data if isinstance(data, dict) else {}
        _CACHE.update(mtime=mtime, data=data)
        return data


def _write_switch(client_id: str, kind: str, enabled: bool) -> None:
    path = _switch_path()
    with _LOCK:
        data = json.loads(json.dumps(_read_switches()))
        switches = data.setdefault(kind, {})
        previous = switches.get(client_id, True)
        if bool(previous) != bool(enabled):
            # Persist an opaque transition revision across CLI/server processes.
            # Older files remain valid and default to no previous revision.
            import secrets
            data.setdefault("switch_revisions", {}).setdefault(kind, {})[client_id] = secrets.token_hex(16)
        switches[client_id] = bool(enabled)
        writer._atomic_write(path, json.dumps(data, indent=2) + "\n")
        # Do not depend on filesystem timestamp granularity after an atomic
        # replace. Windows can report the same mtime for rapid successive
        # writes, which previously let the cache return the pre-write state.
        try:
            mtime = path.stat().st_mtime_ns
        except FileNotFoundError:
            mtime = None
        _CACHE.update(mtime=mtime, data=json.loads(json.dumps(data)))


def _record_install(client_id: str, kind: str) -> None:
    import time
    with _LOCK:
        data = json.loads(json.dumps(_read_switches()))
        data.setdefault("installed_at", {}).setdefault(kind, {})[client_id] = time.time()
        writer._atomic_write(_switch_path(), json.dumps(data, indent=2) + "\n")
        _CACHE.update(mtime=_switch_path().stat().st_mtime_ns, data=data)


def _record_unscoped(client_id: str) -> None:
    """Remember that this app may have started servers that do not name it."""
    import time
    with _LOCK:
        data = json.loads(json.dumps(_read_switches()))
        if not isinstance(data.get("unscoped_mcp"), dict):
            data["unscoped_mcp"] = {}
        data["unscoped_mcp"][client_id] = time.time()
        writer._atomic_write(_switch_path(), json.dumps(data, indent=2) + "\n")
        _CACHE.update(mtime=_switch_path().stat().st_mtime_ns, data=data)


def _boot_time() -> float | None:
    try:
        import psutil
        return float(psutil.boot_time())
    except Exception:
        return None


def unscoped_blocked(data: dict[str, Any] | None = None) -> list[str]:
    """Apps that are switched off but may still have servers that do not name them.

    While this is not empty, a caller without a client id could be one of those
    servers, so the AI-access check refuses it. An app counts when its saved
    entry still names no app, or when it did and the computer has not restarted
    since (a server the app started from the old entry may still be running).
    """
    data = _read_switches() if data is None else data
    switches = data.get("mcp")
    if not isinstance(switches, dict):
        return []
    seen = data.get("unscoped_mcp")
    seen = seen if isinstance(seen, dict) else {}
    blocked = []
    for client in CLIENTS.values():
        if switches.get(client.id, True) or client.mcp is None:
            continue
        recorded = seen.get(client.id)
        booted = _boot_time() if isinstance(recorded, (int, float)) else None
        still_running = isinstance(recorded, (int, float)) and (booted is None or booted <= recorded)
        if still_running or any(not entry.client for entry in _target_unscoped(client.mcp)):
            blocked.append(client.id)
    return blocked


def is_enabled(client_id: str | None, kind: str) -> bool:
    """Runtime switch; unknown clients and never-touched switches default to on."""
    if not client_id:
        return True
    value = (_read_switches().get(kind) or {}).get(client_id)
    return True if value is None else bool(value)


def mcp_access_snapshot(client_id: str) -> tuple[bool, str | None]:
    """Read one client switch and transition revision without a stale mtime cache.

    The overview fence rejects an unreadable or malformed existing file;
    a genuinely absent file retains the existing default-on contract.
    """
    with _LOCK:
        try:
            data = json.loads(_switch_path().read_text(encoding="utf-8"))
        except FileNotFoundError:
            return True, None
        if not isinstance(data, dict):
            raise ValueError("invalid connection switches")
        if not client_id:
            return not unscoped_blocked(data), None
        switches = data.get("mcp", {})
        revisions = data.get("switch_revisions", {})
        if not isinstance(switches, dict) or not isinstance(revisions, dict):
            raise ValueError("invalid connection switches")
        revisions = revisions.get("mcp", {})
        if not isinstance(revisions, dict):
            raise ValueError("invalid MCP switch revisions")
        enabled = switches.get(client_id, True)
        revision = revisions.get(client_id)
        if type(enabled) is not bool or (revision is not None and (
            not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{32}", revision)
        )):
            raise ValueError("invalid MCP switch state")
        return enabled, revision


# Agent frameworks whose observation is controlled by a client switch.
FRAMEWORK_CLIENTS = {
    "claude-code": "claude_code",
    "codex": "codex",
    "github-copilot": "vscode",
    "gemini-cli": "gemini_cli",
    "cursor": "cursor",
}


def observation_active(client_id: str) -> bool:
    """True when observation is both installed and switched on for this client."""
    client = CLIENTS.get(client_id)
    if client is None or client.observe is None:
        return True
    try:
        return is_enabled(client_id, "observe") and bool(client.observe().installed())
    except writer.ConfigConflict:
        return False


def hidden_frameworks() -> set[str]:
    """Frameworks whose stored history the Agents view hides by default."""
    return {fw for fw, cid in FRAMEWORK_CLIENTS.items() if not observation_active(cid)}


# --- public operations ----------------------------------------------------------

def _target_problem(target: Target) -> str | None:
    if target.problem is None:
        return None
    try:
        return target.problem()
    except (writer.ConfigConflict, OSError, ValueError):
        return None  # unreadable files are reported through "error" instead


def _target_unscoped(target: Target | None) -> list[Unscoped]:
    if target is None or target.unscoped is None:
        return []
    try:
        return target.unscoped()
    except (writer.ConfigConflict, OSError, ValueError):
        return []  # unreadable files are reported through "error" instead


def _unscoped_reason(target: Target, entries: list[Unscoped], enabled: bool) -> str:
    others = sorted({entry.client for entry in entries if entry.client})
    if all(entry.client for entry in entries):
        reason = f"The saved entry sends another app's name ({', '.join(others)}), so this switch does not control it. "
    else:
        reason = "The saved entry does not say which app it belongs to, so this switch cannot recognize it. "
    if not enabled and any(not entry.client for entry in entries):
        reason += "While this app is off, every connection that does not name its app is refused. "
    if target.rescope is None:
        return reason + _update_by_hand(target, entries)
    return reason + "Update the entry to fix this" + (", or switch the app off." if enabled else ".")


def _kind_status(client: Client, kind: str) -> dict[str, Any]:
    if kind == "observe" and client.observe is None:
        return {"supported": False, "reason": client.observe_unavailable}
    target = _target(client, kind)
    try:
        installed = target.installed()
        error = None
    except writer.ConfigConflict as exc:
        installed, error = False, str(exc)
    enabled = is_enabled(client.id, kind)
    problem = _target_problem(target) if installed else None
    unscoped = _target_unscoped(target)
    works = (installed and not problem) or any(not entry.problem for entry in unscoped)
    status = {
        "supported": True,
        "installed": installed or bool(unscoped),
        "enabled": enabled,
        # An entry whose Python or launcher is gone cannot start: never "on".
        # One that does not name the app does start, and can read.
        "on": works and enabled,
        "path": str(target.path()),
    }
    if error:
        status["error"] = error
    if unscoped:
        status["needs_repair"] = True
        status["repair_reason"] = _unscoped_reason(target, unscoped, enabled)
        if target.rescope is not None:
            status["can_update"] = True
    elif problem:
        status["needs_repair"] = True
        status["repair_reason"] = problem + " Turn it on again to repair it."
    if works and enabled:
        restart = _restart_needed(client.id, kind, target)
        if restart:
            status["restart_needed"] = restart
    return status


def client_status(client_id: str) -> dict[str, Any]:
    client = CLIENTS[client_id]
    return {
        "id": client.id,
        "label": client.label,
        "detected": client.detect().exists(),
        "mcp": _kind_status(client, "mcp"),
        "observe": _kind_status(client, "observe"),
    }


def list_connections() -> dict[str, Any]:
    return {
        "clients": [client_status(cid) for cid in CLIENTS],
        "cli": cli_command(),
        "notes": {
            "on_off": "On/off takes effect immediately; no restart needed once a client is set up.",
            "mcp_master_switch": "MCP reads also require the dashboard AI-access switch. A new install starts OFF until the person turns it on (at Redacted); afterward the choice is remembered unless Privacy is set to reset it on restart.",
        },
    }


def _kinds_for(client: Client, kinds: tuple[str, ...]) -> list[str]:
    return [k for k in kinds if not (k == "observe" and client.observe is None)]


def _rescope_after_off(target: Target, unscoped: list[Unscoped], *, remove: bool) -> dict[str, Any]:
    """Fix or delete an app's unnamed entries once it is switched off."""
    if not unscoped:
        return {}
    if target.rescope is None:
        result: dict[str, Any] = {"message": _update_by_hand(target, unscoped)}
    else:
        try:
            result = target.rescope(remove)
        except (writer.ConfigConflict, OSError) as exc:
            result = {"message": f"The saved entry could not be updated ({exc}). {_update_by_hand(target, unscoped)}"}
    if any(entry.client for entry in unscoped):
        # It sent another app's id, so the running server stops only on restart.
        result["takes_effect"] = target.applies
    return result


def change(client_id: str, action: str, kinds: tuple[str, ...] = KINDS) -> dict[str, Any]:
    """Apply on/off/remove to one client. Raises KeyError / ValueError / ConfigConflict."""
    if client_id not in CLIENTS:
        raise KeyError(client_id)
    if action not in {"on", "off", "remove"}:
        raise ValueError(f"unknown action {action!r}")
    if any(k not in KINDS for k in kinds):
        raise ValueError("kinds must be mcp and/or observe")
    client = CLIENTS[client_id]
    selected = _kinds_for(client, kinds)
    if not selected:
        raise ValueError(f"{client.label} supports only: mcp")
    changes: dict[str, Any] = {}
    for kind in selected:
        target = _target(client, kind)
        unscoped = _target_unscoped(target)
        if action == "on" and unscoped and target.rescope is None:
            raise writer.ConfigConflict(_update_by_hand(target, unscoped))
        if any(not entry.client for entry in unscoped):
            # Recorded even for "on": switching off later must also cover a
            # server the app started before its entry was updated.
            _record_unscoped(client.id)
        if action == "on":
            result = {"backup": None}
            if unscoped:
                result = target.rescope(False)
                result["takes_effect"] = target.applies
                _record_install(client.id, kind)
            installed = target.installed()
            problem = _target_problem(target) if installed else None
            if not installed or problem:
                # An existing entry that can no longer start is repaired, not
                # treated as already set up.
                backup, replaced = result["backup"], result.get("replaced_entries")
                result = (target.repair or target.install)() if problem else target.install()
                if replaced:
                    result.update(backup=backup, replaced_entries=replaced)
                if problem:
                    result["repaired"] = problem
                result["takes_effect"] = target.applies
                _record_install(client.id, kind)
            _write_switch(client.id, kind, True)
        elif action == "off":
            # The switch comes first: it must hold even if the file cannot be changed.
            _write_switch(client.id, kind, False)
            result = {"takes_effect": "immediately", **_rescope_after_off(target, unscoped, remove=False)}
        else:
            if unscoped:
                _write_switch(client.id, kind, False)
            replaced = _rescope_after_off(target, unscoped, remove=True)
            result = target.remove()
            if replaced:
                result = {**result, **replaced, "backup": replaced.get("backup") or result.get("backup")}
            _write_switch(client.id, kind, False)
        changes[kind] = result
    return {"action": action, "changes": changes, **client_status(client.id)}


# --- CLI ------------------------------------------------------------------------------

def cli_command() -> str:
    """A command that works from any directory (for people and agents)."""
    import shlex
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(ROOT / 'owg_connect.py'))}"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["local-model"]:
        from shared.local_model_readiness import setup
        return setup(argv[1:])
    parser = argparse.ArgumentParser(
        prog="owg_connect.py",
        description="Connect AI clients to OpenWorkGraph and switch them on/off. Prints JSON.",
        epilog="For local model discovery and diagnostics: owg_connect.py local-model --help",
    )
    parser.add_argument("action", choices=["list", "setup", "bootstrap", "on", "off", "remove", "repair-runtime"])
    parser.add_argument("client_pos", nargs="?", choices=sorted(CLIENTS))
    parser.add_argument("--client", dest="client_opt", choices=sorted(CLIENTS),
                        help="known local client id")
    parser.add_argument("--self", dest="self_route", action="store_true",
                        help="route an arbitrary agent without guessing another product's config")
    environment = parser.add_mutually_exclusive_group()
    environment.add_argument("--local", action="store_true",
                             help="this shell is the user's actual OpenWorkGraph computer")
    environment.add_argument("--remote", action="store_true",
                             help="this shell is a cloud/remote/sandbox agent environment")
    parser.add_argument("--name", default="", help="agent/product name for generic self-routing and audit identity")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--mcp", action="store_true", help="only the MCP context connection")
    group.add_argument("--observe", action="store_true", help="only agent observation")
    parser.add_argument("--recording-approved", action="store_true",
                        help="Linux bootstrap only: the person explicitly agreed to start recording")
    parser.add_argument("--allow-source", action="store_true",
                        help="development only: allow setup to point MCP at this checkout")
    args = parser.parse_args(argv)

    if args.action == "list":
        if any((args.client_pos, args.client_opt, args.self_route, args.local, args.remote, args.name, args.allow_source)):
            parser.error("list does not take setup-routing arguments")
        print(json.dumps(list_connections(), indent=2))
        return 0

    if args.action == "repair-runtime":
        if any((args.client_pos, args.client_opt, args.self_route, args.local, args.remote, args.name,
                args.allow_source, args.mcp, args.observe)):
            parser.error("repair-runtime takes no other arguments")
        result = repair_runtime_paths()
        print(json.dumps(result, indent=2))
        return 2 if result["errors"] else 0

    if args.client_pos and args.client_opt and args.client_pos != args.client_opt:
        parser.error("client was supplied twice with different values")
    client_id = args.client_opt or args.client_pos

    if args.action == "bootstrap":
        if args.observe or args.mcp:
            parser.error("bootstrap configures MCP context automatically; do not pass --mcp or --observe")
        if args.allow_source:
            parser.error("--allow-source is development-only for setup --client, not autonomous bootstrap")
        if args.self_route and client_id:
            parser.error("use either --self or --client, not both")
        if args.self_route and not args.name and not args.remote:
            parser.error("bootstrap --self requires --name for a local/diagnostic external agent")
        if not args.self_route and not client_id and args.local:
            parser.error("local bootstrap requires --client <id> or --self --name <agent>")
        from .agent_bootstrap import run as run_agent_bootstrap
        result = run_agent_bootstrap(
            local=args.local,
            remote=args.remote,
            client_id=client_id or "",
            self_route=bool(args.self_route),
            name=args.name,
            recording_approved=args.recording_approved,
        )
        print(json.dumps(result, indent=2))
        return 0 if result.get("status") not in {"error", "install_failed", "install_not_detected", "connection_failed", "start_failed"} else 2

    if args.action == "setup":
        if args.observe:
            print(json.dumps({
                "error": "setup configures MCP context only; enable Observe separately and only when the person asks for it",
                "observe_changed": False,
            }, indent=2))
            return 2
        if args.self_route:
            if client_id:
                parser.error("use either --self or --client, not both")
            if args.allow_source:
                parser.error("--allow-source is only for setup --client")
            try:
                result = setup_self(local=args.local, remote=args.remote, name=args.name)
            except ValueError as exc:
                print(json.dumps({"error": str(exc)}, indent=2))
                return 2
            print(json.dumps(result, indent=2))
            return 0
        if args.local or args.remote or args.name:
            parser.error("--local/--remote/--name require setup --self")
        if not client_id:
            parser.error("setup requires --self or a client id")
        try:
            result = setup_connection(client_id, allow_source=args.allow_source)
        except writer.ConfigConflict as exc:
            print(json.dumps({"error": str(exc), "manual_setup_required": True}, indent=2))
            return 2
        print(json.dumps(result, indent=2))
        return 0

    if not client_id:
        parser.error("a client is required for on/off/remove")
    if any((args.self_route, args.local, args.remote, args.name)):
        parser.error("--self/--local/--remote/--name are valid only with setup/bootstrap")
    if args.allow_source:
        parser.error("--allow-source is valid only with setup")
    kinds = ("mcp",) if args.mcp else ("observe",) if args.observe else KINDS
    try:
        result = change(client_id, args.action, kinds)
    except writer.ConfigConflict as exc:
        print(json.dumps({"error": str(exc), "manual_setup_required": True}, indent=2))
        return 2
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}, indent=2))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())