#!/bin/bash
set -euo pipefail

# Remove managed AI client integration BEFORE deleting the interpreter or
# scripts that Claude Code, Codex etc. might still execute after uninstall.
INSTALL_DIR="${OWG_LINUX_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/openworkgraph}"
APPLICATIONS_DIR="${OWG_LINUX_APPLICATIONS_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/applications}"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/openworkgraph"
YES=0
if [ "${1:-}" = "--yes" ] || [ "${OWG_UNINSTALL_YES:-0}" = "1" ]; then YES=1; fi

if [ "$YES" -ne 1 ]; then
  echo "This removes OpenWorkGraph, its runtime, all local history/data,"
  echo "and OpenWorkGraph-managed MCP connections and hooks from your AI apps."
  echo "It preserves unrelated AI app settings and hooks."
  printf 'Type DELETE to continue: '
  read -r answer
  if [ "$answer" != "DELETE" ]; then
    echo "Uninstall cancelled."
    exit 0
  fi
fi

# Never mistake an unrelated process on 8787 for an OWG process and kill it.
port_in_use() {
  if command -v ss >/dev/null 2>&1; then
    ss -ltnH 'sport = :8787' 2>/dev/null | grep -q .
    return $?
  fi
  (exec 3<>/dev/tcp/127.0.0.1/8787) >/dev/null 2>&1
}
if port_in_use; then
  echo "Port 8787 is in use. Quit OpenWorkGraph before uninstalling." >&2
  exit 2
fi

# Refuse to delete a directory that is not an OpenWorkGraph installation.
MARKER="$INSTALL_DIR/.owg-linux-install"
if [[ "$INSTALL_DIR" == / || "$INSTALL_DIR" == "$(realpath -m -- "$HOME")" ||
      "$INSTALL_DIR" != /* || -L "$INSTALL_DIR" || "$(realpath -m -- "$INSTALL_DIR")" != "$INSTALL_DIR" ||
      ! -f "$INSTALL_DIR/START_ON_LINUX.sh" || -L "$MARKER" || ! -f "$MARKER" ]] ||
   ! grep -Fxq 'openworkgraph-linux-v1' "$MARKER"; then
  echo "$INSTALL_DIR does not look like an OpenWorkGraph installation; nothing removed." >&2
  exit 1
fi

CONNECT="$INSTALL_DIR/owg_connect.py"
if [ -f "$CONNECT" ]; then
  PYTHON="${OWG_UNINSTALL_PYTHON:-}"
  if [ -z "$PYTHON" ] || [ ! -x "$PYTHON" ]; then
    if [ -x "$INSTALL_DIR/.venv/bin/python" ]; then PYTHON="$INSTALL_DIR/.venv/bin/python"; fi
  fi
  if [ -z "$PYTHON" ] || [ ! -x "$PYTHON" ]; then
    echo "Cannot clean up AI clients: Python unavailable. Runtime preserved." >&2
    exit 1
  fi
  echo "Removing only OpenWorkGraph-managed AI integrations..."
  # Fail closed: stale entries must never keep pointing at a deleted runtime.
  for client in claude_code claude_desktop codex cursor vscode windsurf gemini_cli copilot_cli kiro amazon_q; do
    if ! "$PYTHON" "$CONNECT" remove "$client" >/dev/null; then
      echo "Could not remove the $client integration; runtime preserved." >&2
      exit 1
    fi
  done
fi

# Remove the menu entry only if this installer created it.
ENTRY="$APPLICATIONS_DIR/openworkgraph.desktop"
if [ -f "$ENTRY" ]; then
  if grep -q '^X-OpenWorkGraph-Managed=true$' "$ENTRY"; then
    rm -f "$ENTRY"
  else
    echo "Skipping unexpected menu entry at $ENTRY." >&2
  fi
fi

rm -rf "$INSTALL_DIR"
rm -rf "${XDG_DATA_HOME:-$HOME/.local/share}/openworkgraph-meeting"  # downloaded speech models
# Only remove the log we own. Preserve unrelated files at the state location.
if [[ "$STATE_DIR" == /* && "$(realpath -m -- "$STATE_DIR")" == "$STATE_DIR" && -d "$STATE_DIR" ]]; then
  rm -f -- "$STATE_DIR/setup.log"
  rmdir -- "$STATE_DIR" 2>/dev/null || true
fi
echo "OpenWorkGraph integrations, runtime and local data removed."
echo "Remove the optional OpenWorkGraph browser extension from your browser's extensions page."
