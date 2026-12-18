#!/bin/bash
# One-command OpenWorkGraph installer for Linux.
#
# Downloads the pinned release's source archive, hands over to
# START_ON_LINUX.sh (the source of truth for installation, upgrades, runtime
# setup and data preservation) and adds an application-menu entry.
set -euo pipefail
umask 077

RELEASE_VERSION="0.123.1"
URL="${OWG_INSTALL_URL:-https://github.com/KAVentures/openworkgraph/archive/refs/tags/v${RELEASE_VERSION}.tar.gz}"
MODE="${OWG_INSTALL_MODE:-demo}"
if [ "$MODE" != "observe" ] && [ "$MODE" != "demo" ]; then
  echo "OWG_INSTALL_MODE must be observe or demo." >&2
  exit 2
fi

TMP="$(mktemp -d)"
cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT

ARCHIVE="$TMP/openworkgraph.tar.gz"
echo "Downloading OpenWorkGraph v$RELEASE_VERSION for Linux..."
if [ -n "${OWG_INSTALL_TARBALL_PATH:-}" ]; then
  cp "$OWG_INSTALL_TARBALL_PATH" "$ARCHIVE"
else
  curl -fL --retry 3 --retry-delay 1 "$URL" -o "$ARCHIVE"
fi
mkdir -p "$TMP/unpacked"
tar -xzf "$ARCHIVE" -C "$TMP/unpacked"

START="$(find "$TMP/unpacked" -maxdepth 5 -path '*/platform/distribution/launchers/START_ON_LINUX.sh' -type f | head -n 1)"
if [ -z "$START" ]; then
  echo "Could not find the OpenWorkGraph launcher in the release archive." >&2
  exit 1
fi
chmod +x "$START"

INSTALL_DIR="${OWG_LINUX_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/openworkgraph}"
APPLICATIONS_DIR="${OWG_LINUX_APPLICATIONS_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/applications}"
ENTRY="$APPLICATIONS_DIR/openworkgraph.desktop"

# Set up (or upgrade) the stable installation first; the launcher is the
# source of truth for copying, runtime setup and data preservation.
echo "Installing OpenWorkGraph..."
OWG_LINUX_SETUP_ONLY=1 /bin/bash "$START" --mode "$MODE"

# Only a successful setup gets a menu entry. It merely reopens the stable
# installation; it never owns data.
if [ "${OWG_INSTALL_NO_SHORTCUT:-0}" != "1" ]; then
  mkdir -p "$APPLICATIONS_DIR"
  if [[ -L "$ENTRY" ]] || { [[ -e "$ENTRY" ]] && ! grep -qx 'X-OpenWorkGraph-Managed=true' "$ENTRY"; }; then
    echo "Refusing to overwrite an unrelated desktop entry." >&2
    exit 1
  fi
  if [[ "$INSTALL_DIR" =~ [^[:alnum:]/._\ -] ]]; then
    echo "Use a simple installation path or disable the desktop shortcut." >&2
    exit 1
  fi
  TMP_ENTRY="$(mktemp "$APPLICATIONS_DIR/.openworkgraph.desktop.XXXXXXXX")"
  cat > "$TMP_ENTRY" <<DESKTOP
[Desktop Entry]
Type=Application
Name=OpenWorkGraph
Comment=Local-first record of your work
Exec=/bin/bash "$INSTALL_DIR/START_ON_LINUX.sh"
Terminal=true
Categories=Utility;
X-OpenWorkGraph-Managed=true
DESKTOP
  mv "$TMP_ENTRY" "$ENTRY"
  echo "OpenWorkGraph menu entry installed in $APPLICATIONS_DIR."
fi

rm -rf "$TMP"
trap - EXIT
echo "Starting OpenWorkGraph..."
echo "After this first setup, you can reopen it from your application menu as OpenWorkGraph."
exec /bin/bash "$INSTALL_DIR/START_ON_LINUX.sh" --mode "$MODE"
