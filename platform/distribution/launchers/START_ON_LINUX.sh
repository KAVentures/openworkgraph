#!/bin/bash
# OpenWorkGraph launcher for Linux desktops.
#
# Mirrors START_ON_MAC.command with XDG locations: the code is copied into a
# stable per-user directory, and the runtime, environment, configuration and
# captured data are preserved across upgrades.
set -euo pipefail
umask 077

MODE="demo"
if [ "${1:-}" = "--mode" ]; then
  MODE="${2:-}"
elif [ "${1:-}" = "--demo" ]; then
  MODE="demo"
fi
if [ "$MODE" != "observe" ] && [ "$MODE" != "demo" ]; then
  echo "Unknown OpenWorkGraph mode: $MODE"
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$SCRIPT_DIR/pyproject.toml" ]; then
  SOURCE_DIR="$SCRIPT_DIR"
else
  SOURCE_DIR="$(cd "$SCRIPT_DIR/../../.." && pwd)"
fi
INSTALL_DIR="${OWG_LINUX_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/openworkgraph}"
RUNTIME_DIR="$INSTALL_DIR/.runtime"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/openworkgraph"
LOG_FILE="$STATE_DIR/setup.log"
UV_VERSION="0.12.14"

# Do not sync --delete into a checkout, home directory or symlink target.
if [[ "$INSTALL_DIR" == / || "$INSTALL_DIR" == "$(realpath -m -- "$HOME")" ||
      "$INSTALL_DIR" != /* || -L "$INSTALL_DIR" || "$(realpath -m -- "$INSTALL_DIR")" != "$INSTALL_DIR" ]]; then
  echo "Use a canonical absolute install path without symlinks." >&2
  exit 1
fi
MARKER="$INSTALL_DIR/.owg-linux-install"
CONTENTS=""
if [ -d "$INSTALL_DIR" ]; then
  CONTENTS="$(ls -A -- "$INSTALL_DIR")"
fi
if [ -n "$CONTENTS" ]; then
  if [[ ! -f "$MARKER" || -L "$MARKER" ]] || ! grep -Fxq 'openworkgraph-linux-v1' "$MARKER"; then
    echo "Refusing to replace an unmanaged directory." >&2
    exit 1
  fi
fi
if [[ "$SOURCE_DIR" != "$INSTALL_DIR" && ( "$SOURCE_DIR/" == "$INSTALL_DIR/"* || "$INSTALL_DIR/" == "$SOURCE_DIR/"* ) ]]; then
  echo "Source and installation directories must not overlap." >&2
  exit 1
fi

if [[ "$STATE_DIR" != /* || "$(realpath -m -- "$STATE_DIR")" != "$STATE_DIR" || -L "$LOG_FILE" ]]; then
  echo "Refusing an unsafe setup log path." >&2
  exit 1
fi
mkdir -p "$STATE_DIR"
exec > >(tee -a "$LOG_FILE") 2>&1

fail() {
  echo
  echo "Setup did not complete. The log is here:"
  echo "$LOG_FILE"
  exit 1
}
trap fail ERR

mkdir -p "$INSTALL_DIR"
printf '%s\n' openworkgraph-linux-v1 > "$MARKER"

echo "Preparing OpenWorkGraph in $INSTALL_DIR…"
# Preserve the local runtime, environment, configuration and captured data.
# rsync is not installed on every distribution, so fall back to tar with the
# same exclusions and remove files that the new version no longer ships.
EXCLUDES=(.owg-linux-install .git .venv .runtime .pytest_cache __pycache__ data config.json .deps-stamp)
if [ "$SOURCE_DIR" != "$INSTALL_DIR" ]; then
  if command -v rsync >/dev/null 2>&1; then
    RSYNC_ARGS=()
    for item in "${EXCLUDES[@]}"; do RSYNC_ARGS+=(--exclude "/$item" --exclude "$item/"); done
    rsync -a --delete "${RSYNC_ARGS[@]}" "$SOURCE_DIR/" "$INSTALL_DIR/"
  else
    TAR_ARGS=()
    for item in "${EXCLUDES[@]}"; do TAR_ARGS+=(--exclude "./$item"); done
    TAR_ARGS+=(--exclude "__pycache__" --exclude ".pytest_cache")
    find "$INSTALL_DIR" -mindepth 1 -maxdepth 1 \
      ! -name .owg-linux-install ! -name .venv ! -name .runtime ! -name data ! -name config.json ! -name .deps-stamp \
      -exec rm -rf {} +
    (cd "$SOURCE_DIR" && tar -cf - "${TAR_ARGS[@]}" .) | (cd "$INSTALL_DIR" && tar -xf -)
  fi
fi

# A source checkout keeps implementation helpers below apps/, integrations/
# and platform/. Installed payloads keep the historical root filenames.
if [ "$SCRIPT_DIR" != "$SOURCE_DIR" ] || [ ! -f "$INSTALL_DIR/start.py" ]; then
  cp "$SOURCE_DIR/apps/desktop/start.py" "$INSTALL_DIR/start.py"
  cp "$SOURCE_DIR/apps/desktop/config.example.json" "$INSTALL_DIR/config.example.json"
  cp "$SOURCE_DIR/apps/desktop/demo_data.py" "$INSTALL_DIR/demo_data.py"
  cp "$SOURCE_DIR/integrations/agents/owg_connect.py" "$INSTALL_DIR/owg_connect.py"
  cp "$SOURCE_DIR/integrations/agents/owg_bootstrap.sh" "$INSTALL_DIR/owg_bootstrap.sh"
  cp "$SOURCE_DIR/platform/distribution/launchers/START_ON_LINUX.sh" "$INSTALL_DIR/START_ON_LINUX.sh"
  cp "$SOURCE_DIR/platform/distribution/installers/install_linux.sh" "$INSTALL_DIR/install_linux.sh"
  cp "$SOURCE_DIR/platform/distribution/installers/uninstall_linux.sh" "$INSTALL_DIR/uninstall_linux.sh"
  chmod +x "$INSTALL_DIR/START_ON_LINUX.sh" "$INSTALL_DIR/install_linux.sh" "$INSTALL_DIR/uninstall_linux.sh"
fi

cd "$INSTALL_DIR"

export UV_NO_MODIFY_PATH=1
export UV_PYTHON_INSTALL_DIR="$RUNTIME_DIR/python"
export UV_PYTHON_BIN_DIR="$RUNTIME_DIR/python-bin"
export UV_CACHE_DIR="${OWG_UV_CACHE_DIR:-$RUNTIME_DIR/cache}"

# Reuse an explicitly provided or already installed uv; otherwise download the
# pinned version into the private runtime directory.
UV_BIN="${OWG_UV_BIN:-}"
if [ -z "$UV_BIN" ] && [ -x "$RUNTIME_DIR/bin/uv" ]; then UV_BIN="$RUNTIME_DIR/bin/uv"; fi
if [ -z "$UV_BIN" ] && command -v uv >/dev/null 2>&1; then UV_BIN="$(command -v uv)"; fi
if [ -z "$UV_BIN" ]; then
  echo "Downloading runtime (first launch can take about 1 minute)…"
  echo "No system Python installation is required."
  mkdir -p "$RUNTIME_DIR/bin"
  INSTALLER="$RUNTIME_DIR/uv-install.sh"
  curl --fail --location --silent --show-error \
    "https://astral.sh/uv/${UV_VERSION}/install.sh" \
    --output "$INSTALLER"
  UV_INSTALL_DIR="$RUNTIME_DIR/bin" sh "$INSTALLER"
  rm -f "$INSTALLER"
  UV_BIN="$RUNTIME_DIR/bin/uv"
fi

if [ ! -x .venv/bin/python ]; then
  echo "Downloading Python runtime (first launch can take about 1 minute)…"
  rm -rf .venv .deps-stamp
  "$UV_BIN" venv --python 3.12 --managed-python .venv
fi

# Reinstall dependencies whenever an upgrade changes them, not only on the
# first launch: an upgrade that adds a dependency must not start half-installed.
STAMP="$(sha256sum pyproject.toml | cut -d' ' -f1)"
REINSTALL=()
# Releases that ship shared/package_identity.py renamed the private package.
# Migrate only this installation's environment, never data or settings.
if [ -f shared/package_identity.py ]; then
  PACKAGE_STATE="$(.venv/bin/python -m shared.package_identity)"
  case "$PACKAGE_STATE" in
    legacy)
      echo "Updating OpenWorkGraph's private package identity…"
      "$UV_BIN" pip uninstall --python .venv/bin/python workflow-observer
      rm -f .deps-stamp
      REINSTALL=(--reinstall-package openworkgraph)
      ;;
    missing) rm -f .deps-stamp ;;
    current) ;;
    *) echo "Unexpected package identity state; refusing to start." >&2; exit 2 ;;
  esac
fi
if [ ! -f .deps-stamp ] || [ "$(cat .deps-stamp)" != "$STAMP" ]; then
  echo "Installing OpenWorkGraph dependencies…"
  "$UV_BIN" pip install --python .venv/bin/python "${REINSTALL[@]}" -e ".[desktop]" || {
    # Speech recognition has no build for some systems. Everything else works without it.
    echo "Installing without meeting transcription, which is not available for this system."
    "$UV_BIN" pip install --python .venv/bin/python "${REINSTALL[@]}" -e .
  }
  printf '%s\n' "$STAMP" > .deps-stamp
fi

if [ ! -f config.json ]; then
  cp config.example.json config.json
fi

trap - ERR
if [ "${OWG_LINUX_SETUP_ONLY:-0}" = "1" ]; then
  echo "OpenWorkGraph is installed in $INSTALL_DIR."
  exit 0
fi
if [ "$MODE" = "observe" ] && ! command -v xdotool >/dev/null 2>&1; then
  echo "Note: install xdotool to record the active window on X11 desktops."
fi
if [ "$MODE" = "demo" ]; then
  echo "Starting OpenWorkGraph demo…"
else
  echo "Starting OpenWorkGraph…"
fi
EXTRA=()
if [ "${OWG_NO_OPEN_DASHBOARD:-0}" = "1" ]; then EXTRA+=(--no-open-dashboard); fi
# Output goes through tee above; without this Python would show it only on exit.
export PYTHONUNBUFFERED=1
exec .venv/bin/python start.py --mode "$MODE" "${EXTRA[@]}"
