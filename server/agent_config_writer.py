from __future__ import annotations

"""Explicit, reversible one-click agent-observation setup.

The dashboard owner clicks Connect/Disconnect; nothing here runs automatically.
Every write is conservative:

* the existing file is backed up before the first change of each write;
  backups never overwrite each other, and the oldest copy (the file before
  OpenWorkGraph first changed it) is kept alongside the newest ones;
* only OpenWorkGraph-owned entries are added or removed, everything else is
  preserved byte-for-byte (TOML) or key-for-key (JSON);
* files that cannot be parsed, or that already contain a foreign
  configuration for the same section, are never modified; the caller falls
  back to the manual copy/paste flow instead;
* writes are atomic (temp file + rename) and keep the original file mode.
"""

import json
import os
import shutil
import tempfile
import time
import tomllib
from pathlib import Path
from typing import Any, Callable, Iterable

CLAUDE_HOOK_MARKER = "adapters.claude_code_hook"
CODEX_BLOCK_START = "# >>> OpenWorkGraph agent observation (managed; remove via dashboard) >>>"
CODEX_BLOCK_END = "# <<< OpenWorkGraph agent observation <<<"


class ConfigConflict(Exception):
    """The file exists but cannot be changed safely; use manual setup."""


def _home() -> Path:
    override = os.getenv("OWG_CONNECTIONS_HOME", "").strip()
    return Path(override) if override else Path.home()


def claude_settings_path() -> Path:
    override = os.getenv("OWG_CLAUDE_SETTINGS_PATH", "").strip()
    return Path(override) if override else _home() / ".claude" / "settings.json"


def codex_config_path() -> Path:
    override = os.getenv("OWG_CODEX_CONFIG_PATH", "").strip()
    if override:
        return Path(override)
    codex_home = os.getenv("CODEX_HOME", "").strip()
    return (Path(codex_home) if codex_home else _home() / ".codex") / "config.toml"


BACKUPS_KEPT = 3


def _backup_order(candidate: Path) -> tuple[str, int]:
    # "<name>.owg-backup-YYYYmmdd-HHMMSS[-N]": order by the creation stamp in
    # the name, then the same-second counter. File mtimes are no guide:
    # copy2 keeps the source file's mtime.
    stamp = candidate.name.rsplit(".owg-backup-", 1)[-1]
    parts = stamp.split("-")
    counter = int(parts[2]) if len(parts) == 3 and parts[2].isdigit() else 1
    return "-".join(parts[:2]), counter


def _backup(path: Path) -> str | None:
    if not path.exists():
        return None
    stamp = f"{path.name}.owg-backup-{time.strftime('%Y%m%d-%H%M%S')}"
    # One change often writes the same file twice within a second (MCP entry,
    # then hooks). Never overwrite an earlier backup: it may be the only copy
    # of the file as it was before OpenWorkGraph changed it.
    # Continue after the highest counter in use: a counter freed by retention
    # must not be reused, or the newer copy would sort as an older one.
    second = stamp.rsplit(".owg-backup-", 1)[-1]
    counter = max((count + 1 for when, count in map(_backup_order, path.parent.glob(f"{path.name}.owg-backup-*"))
                   if when == second), default=1)
    while True:
        backup = path.with_name(stamp if counter == 1 else f"{stamp}-{counter}")
        try:
            # Some AI-client configs contain bearer credentials. A backup must
            # never inherit world-readable permissions from a legacy config.
            fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            counter += 1
            continue
        break
    try:
        with os.fdopen(fd, "wb") as handle, path.open("rb") as source:
            shutil.copyfileobj(source, handle)
        shutil.copystat(path, backup)
        os.chmod(backup, 0o600)
    except BaseException:
        backup.unlink(missing_ok=True)
        raise
    # Bounded retention of OWG-generated copies; do not touch user backups.
    # The oldest copy is kept as well: it is the file as it was before
    # OpenWorkGraph first changed it, which uninstall cannot restore otherwise.
    backups = sorted(path.parent.glob(f"{path.name}.owg-backup-*"), key=_backup_order)
    for stale in backups[1:-BACKUPS_KEPT]:
        try:
            stale.unlink()
        except OSError:
            pass
    return str(backup)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _default_claude_env() -> dict[str, str]:
    """Return OWG's local, write-only structural Claude telemetry settings.

    Connections calls the writer without an HTTP Request object. Resolve the same
    safe local defaults here so the unified Connections switch cannot silently
    fall back to hooks-only observation.
    """
    from adapters._agent_client import _base_url
    from adapters.claude_code_otel import env_settings
    from server.agent_auth import ensure_agent_ingest_token

    return env_settings(token=ensure_agent_ingest_token(), base_url=_base_url())


def _resolved_claude_env(managed_env: dict[str, str] | None) -> dict[str, str]:
    return _default_claude_env() if managed_env is None else dict(managed_env)


# --- Claude Code: hooks + logs-only OTel in ~/.claude/settings.json ----------

def _load_claude(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigConflict(f"{path} is not valid JSON; fix it or use manual setup") from exc
    if not isinstance(data, dict):
        raise ConfigConflict(f"{path} is not a JSON object; use manual setup")
    hooks = data.get("hooks")
    if hooks is not None and not isinstance(hooks, dict):
        raise ConfigConflict(f"'hooks' in {path} has an unexpected shape; use manual setup")
    env = data.get("env")
    if env is not None and not isinstance(env, dict):
        raise ConfigConflict(f"'env' in {path} has an unexpected shape; use manual setup")
    return data


def _is_owg_handler(handler: Any) -> bool:
    if not isinstance(handler, dict):
        return False
    return CLAUDE_HOOK_MARKER in str(handler.get("command", "")) + " " + " ".join(map(str, handler.get("args") or []))


def _strip_owg_hooks(data: dict[str, Any]) -> int:
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return 0
    removed = 0
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue
        kept_groups = []
        for group in groups:
            if isinstance(group, dict) and isinstance(group.get("hooks"), list):
                before = len(group["hooks"])
                group["hooks"] = [h for h in group["hooks"] if not _is_owg_handler(h)]
                removed += before - len(group["hooks"])
                if not group["hooks"]:
                    continue
            kept_groups.append(group)
        if kept_groups:
            hooks[event] = kept_groups
        else:
            del hooks[event]
    if not hooks:
        data.pop("hooks", None)
    return removed


def _claude_hooks_configured(data: dict[str, Any]) -> bool:
    return any(
        _is_owg_handler(h)
        for groups in (data.get("hooks") or {}).values() if isinstance(groups, list)
        for group in groups if isinstance(group, dict)
        for h in (group.get("hooks") or []) if isinstance(group.get("hooks"), list)
    )


def claude_owg_hook_events(data: dict[str, Any]) -> set[str]:
    """Hook events that currently have an OpenWorkGraph handler."""
    found: set[str] = set()
    for event, groups in (data.get("hooks") or {}).items():
        if not isinstance(groups, list):
            continue
        for group in groups:
            handlers = group.get("hooks") if isinstance(group, dict) else None
            if isinstance(handlers, list) and any(_is_owg_handler(h) for h in handlers):
                found.add(str(event))
    return found


def claude_missing_hook_events(required: Iterable[str]) -> list[str]:
    """Required events missing from an existing OpenWorkGraph hook install.

    Empty when OpenWorkGraph's hooks are not installed at all: that is "off", not
    "outdated", and must not be turned on behind the user's back.
    """
    try:
        data = _load_claude(claude_settings_path())
    except ConfigConflict:
        return []
    present = claude_owg_hook_events(data)
    if not present:
        return []
    return sorted(set(required) - present)


def _claude_env_matches(data: dict[str, Any], managed_env: dict[str, str]) -> bool:
    existing = data.get("env") if isinstance(data.get("env"), dict) else {}
    return all(str(existing.get(key) or "") == str(value) for key, value in managed_env.items())


def _validate_claude_env_conflicts(data: dict[str, Any], managed_env: dict[str, str]) -> None:
    existing = data.get("env") if isinstance(data.get("env"), dict) else {}
    conflicts = [key for key, desired in managed_env.items() if key in existing and str(existing.get(key)) != str(desired)]
    if conflicts:
        joined = ", ".join(sorted(conflicts))
        raise ConfigConflict(
            f"Claude Code already has different telemetry settings for {joined}. "
            "OpenWorkGraph will not overwrite them; use manual setup or an OTLP collector/tee."
        )


def _merge_claude_env(data: dict[str, Any], managed_env: dict[str, str]) -> None:
    env = data.setdefault("env", {})
    if not isinstance(env, dict):
        raise ConfigConflict("Claude Code 'env' has an unexpected shape; use manual setup")
    for key, value in managed_env.items():
        env[key] = str(value)


def _strip_matching_claude_env(data: dict[str, Any], managed_env: dict[str, str]) -> int:
    env = data.get("env")
    if not isinstance(env, dict):
        return 0
    removed = 0
    for key, expected in managed_env.items():
        if key in env and str(env.get(key)) == str(expected):
            del env[key]
            removed += 1
    if not env:
        data.pop("env", None)
    return removed


def claude_status(managed_env: dict[str, str] | None = None) -> dict[str, Any]:
    path = claude_settings_path()
    try:
        data = _load_claude(path)
    except ConfigConflict as exc:
        return {"configured": False, "path": str(path), "error": str(exc)}
    desired_env = _resolved_claude_env(managed_env)
    hooks_configured = _claude_hooks_configured(data)
    telemetry_configured = _claude_env_matches(data, desired_env)
    return {
        "configured": hooks_configured and telemetry_configured,
        "hooks_configured": hooks_configured,
        "telemetry_configured": telemetry_configured,
        "path": str(path),
    }


def claude_connect(fragment_factory: Callable[[], dict], managed_env: dict[str, str] | None = None) -> dict[str, Any]:
    path = claude_settings_path()
    data = _load_claude(path)
    desired_env = _resolved_claude_env(managed_env)
    _validate_claude_env_conflicts(data, desired_env)
    _strip_owg_hooks(data)
    hooks = data.setdefault("hooks", {})
    for event, groups in fragment_factory()["hooks"].items():
        existing = hooks.setdefault(event, [])
        if not isinstance(existing, list):
            raise ConfigConflict(f"hooks.{event} in {path} has an unexpected shape; use manual setup")
        existing.extend(groups)
    _merge_claude_env(data, desired_env)
    backup = _backup(path)
    _atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return {
        "configured": True,
        "hooks_configured": True,
        "telemetry_configured": True,
        "path": str(path),
        "backup": backup,
        "note": "Takes effect in new Claude Code sessions.",
    }


def claude_disconnect(managed_env: dict[str, str] | None = None) -> dict[str, Any]:
    path = claude_settings_path()
    if not path.exists():
        return {"configured": False, "path": str(path), "backup": None}
    data = _load_claude(path)
    desired_env = _resolved_claude_env(managed_env)
    removed_hooks = _strip_owg_hooks(data)
    removed_env = _strip_matching_claude_env(data, desired_env)
    if not (removed_hooks or removed_env):
        return {"configured": False, "path": str(path), "backup": None}
    backup = _backup(path)
    _atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return {
        "configured": False,
        "hooks_configured": False,
        "telemetry_configured": False,
        "path": str(path),
        "backup": backup,
    }


# --- Claude Code: the synchronous SessionStart brief hook ----------------------
# Separate from the observational hooks above (which run async, so Claude Code
# ignores their output): this one returns additionalContext, and exists only
# while the person has turned on briefs for Claude Code.

CLAUDE_BRIEF_MARKER = "adapters.claude_code_brief"


def _is_brief_handler(handler: Any) -> bool:
    return isinstance(handler, dict) and CLAUDE_BRIEF_MARKER in str(handler.get("command", ""))


def _brief_groups(data: dict[str, Any]) -> list[Any]:
    hooks = data.get("hooks") if isinstance(data.get("hooks"), dict) else {}
    groups = hooks.get("SessionStart")
    return groups if isinstance(groups, list) else []


def claude_brief_installed() -> bool:
    try:
        data = _load_claude(claude_settings_path())
    except ConfigConflict:
        return False
    return any(
        _is_brief_handler(h)
        for group in _brief_groups(data) if isinstance(group, dict) and isinstance(group.get("hooks"), list)
        for h in group["hooks"]
    )


def _strip_brief(data: dict[str, Any]) -> int:
    hooks = data.get("hooks")
    if not isinstance(hooks, dict) or not isinstance(hooks.get("SessionStart"), list):
        return 0
    removed = 0
    kept = []
    for group in hooks["SessionStart"]:
        if isinstance(group, dict) and isinstance(group.get("hooks"), list):
            before = len(group["hooks"])
            group["hooks"] = [h for h in group["hooks"] if not _is_brief_handler(h)]
            removed += before - len(group["hooks"])
            if not group["hooks"]:
                continue
        kept.append(group)
    if kept:
        hooks["SessionStart"] = kept
    else:
        del hooks["SessionStart"]
    if not hooks:
        data.pop("hooks", None)
    return removed


def claude_brief_connect(handler_factory: Callable[[], dict]) -> dict[str, Any]:
    path = claude_settings_path()
    data = _load_claude(path)
    _strip_brief(data)
    hooks = data.setdefault("hooks", {})
    existing = hooks.setdefault("SessionStart", [])
    if not isinstance(existing, list):
        raise ConfigConflict(f"hooks.SessionStart in {path} has an unexpected shape; use manual setup")
    existing.append({"hooks": [handler_factory()]})
    backup = _backup(path)
    _atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return {"installed": True, "path": str(path), "backup": backup, "note": "Takes effect in new Claude Code sessions."}


def claude_brief_disconnect() -> dict[str, Any]:
    path = claude_settings_path()
    if not path.exists():
        return {"installed": False, "path": str(path), "backup": None}
    data = _load_claude(path)
    if not _strip_brief(data):
        return {"installed": False, "path": str(path), "backup": None}
    backup = _backup(path)
    _atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return {"installed": False, "path": str(path), "backup": backup}


# --- Codex: [otel] in ~/.codex/config.toml ------------------------------------

def _strip_codex_block(
    text: str,
    marker_start: str = CODEX_BLOCK_START,
    marker_end: str = CODEX_BLOCK_END,
) -> tuple[str, bool]:
    start = text.find(marker_start)
    if start < 0:
        return text, False
    end = text.find(marker_end, start)
    if end < 0:
        raise ConfigConflict("The OpenWorkGraph block in the Codex config is incomplete; fix it manually")
    end += len(marker_end)
    if text[end:end + 1] == "\n":
        end += 1
    head = text[:start].rstrip("\n")
    tail = text[end:].lstrip("\n")
    joined = head + ("\n\n" if head and tail else "\n" if head else "") + tail
    return joined, True


def _parse_toml(text: str, path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigConflict(f"{path} is not valid TOML; fix it or use manual setup") from exc


def _parse_generated_toml(text: str, path: Path, what: str) -> dict[str, Any]:
    """Parse a candidate file; the original already parsed, so a failure is ours to explain."""
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        # E.g. "mcp_servers = { ... }" written inline: TOML forbids adding a
        # [mcp_servers.<name>] table to it, so appending would break the file.
        raise ConfigConflict(
            f"{path} is valid, but {what} cannot be added to it safely (a table it needs may be "
            "defined inline); nothing was changed. Add it manually instead."
        ) from exc


def codex_status() -> dict[str, Any]:
    path = codex_config_path()
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    managed = CODEX_BLOCK_START in text
    if not managed:
        return {"configured": False, "partial_configured": False, "path": str(path)}
    try:
        otel = _parse_toml(text, path).get("otel") or {}
    except ConfigConflict as exc:
        return {"configured": False, "partial_configured": True, "path": str(path), "error": str(exc)}
    rich = (
        isinstance(otel, dict)
        and "exporter" in otel
        and "trace_exporter" in otel
        and otel.get("log_user_prompt") is False
        # Reconnect upgrades old OWG blocks that caused warnings in Codex.
        and "log_agent_responses" not in otel
        and "log_guardian_assessments" not in otel
    )
    return {"configured": bool(rich), "partial_configured": not bool(rich), "path": str(path)}


def codex_connect(snippet: str) -> dict[str, Any]:
    path = codex_config_path()
    original = path.read_text(encoding="utf-8") if path.exists() else ""
    remainder, _ = _strip_codex_block(original)
    if "otel" in _parse_toml(remainder, path):
        raise ConfigConflict(
            f"{path} already has its own [otel] settings. OpenWorkGraph will not overwrite them; "
            "merge the keys manually instead."
        )
    block = f"{CODEX_BLOCK_START}\n{snippet.strip()}\n{CODEX_BLOCK_END}\n"
    body = remainder.rstrip("\n")
    updated = (body + "\n\n" if body else "") + block
    parsed = _parse_generated_toml(updated, path, "OpenWorkGraph's [otel] block")
    otel = parsed.get("otel") or {}
    if not isinstance(otel, dict) or "exporter" not in otel or "trace_exporter" not in otel:
        raise ConfigConflict("Generated Codex configuration did not validate; use manual setup")
    backup = _backup(path)
    _atomic_write(path, updated)
    return {
        "configured": True,
        "partial_configured": False,
        "path": str(path),
        "backup": backup,
        "note": "Takes effect the next time Codex starts.",
    }


def codex_disconnect() -> dict[str, Any]:
    path = codex_config_path()
    if not path.exists():
        return {"configured": False, "path": str(path), "backup": None}
    original = path.read_text(encoding="utf-8")
    remainder, removed = _strip_codex_block(original)
    if not removed:
        return {"configured": False, "path": str(path), "backup": None}
    _parse_toml(remainder, path)
    backup = _backup(path)
    _atomic_write(path, remainder)
    return {"configured": False, "partial_configured": False, "path": str(path), "backup": backup}
