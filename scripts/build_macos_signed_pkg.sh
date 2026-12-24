#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(tr -d '[:space:]' < "$ROOT/VERSION")"
APP="$ROOT/dist/OpenWorkGraph.app"
PKG_ROOT="$ROOT/dist/.signed-pkg-root"
UNSIGNED="$ROOT/dist/OpenWorkGraph-macOS-v$VERSION-unsigned.pkg"
SIGNED="$ROOT/dist/OpenWorkGraph-macOS-v$VERSION.pkg"
APP_ZIP="$ROOT/dist/OpenWorkGraph-macOS-v$VERSION-app-notary.zip"

: "${APPLE_APPLICATION_IDENTITY:?APPLE_APPLICATION_IDENTITY is required}"
: "${APPLE_INSTALLER_IDENTITY:?APPLE_INSTALLER_IDENTITY is required}"
: "${APPLE_ID:?APPLE_ID is required for notarization}"
: "${APPLE_APP_PASSWORD:?APPLE_APP_PASSWORD is required for notarization}"
: "${APPLE_TEAM_ID:?APPLE_TEAM_ID is required for notarization}"

# notarytool may return a successful process status for a rejected submission.
# Check the machine-readable result before accepting either staple.
notarize() {
  local asset="$1"
  xcrun notarytool submit "$asset" --apple-id "$APPLE_ID" \
    --password "$APPLE_APP_PASSWORD" --team-id "$APPLE_TEAM_ID" \
    --wait --output-format json | python3 -c '
import json, sys, uuid
result = json.load(sys.stdin)
if not isinstance(result, dict) or result.get("status") != "Accepted":
    sys.exit("Apple did not accept the notarization submission")
print("Apple accepted submission", uuid.UUID(result["id"]))
'
}

if [[ ! "$APPLE_TEAM_ID" =~ ^[A-Z0-9]{10}$ ]]; then
  echo "Invalid Apple team identifier" >&2
  exit 2
fi

if [[ ! -d "$APP/Contents/Resources/openworkgraph/.runtime/python" ]]; then
  echo "Expected offline app bundle. Run scripts/build_macos_app_bundle.sh first." >&2
  exit 2
fi

rm -rf "$PKG_ROOT"
rm -f "$UNSIGNED" "$SIGNED" "$SIGNED.sha256" "$APP_ZIP"

# Sign embedded Mach-O code first, then the stable application bundle. The
# embedded Python interpreter/dependencies therefore carry a Developer ID code
# requirement instead of changing identity on each tester extraction.
# The meeting window runs in the embedded Python, and the hardened runtime blocks the microphone without this.
# Speech recognition is downloaded on request and signed by others, so library validation would refuse to load it.
ENTITLEMENTS="$(mktemp)"
cat > "$ENTITLEMENTS" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>com.apple.security.device.audio-input</key><true/><key>com.apple.security.cs.disable-library-validation</key><true/></dict></plist>
PLIST
while IFS= read -r -d '' file_path; do
  if /usr/bin/file -b "$file_path" | grep -q 'Mach-O'; then
    codesign --force --options runtime --timestamp --entitlements "$ENTITLEMENTS" --sign "$APPLE_APPLICATION_IDENTITY" "$file_path"
  fi
done < <(find "$APP/Contents/Resources/openworkgraph/.runtime" -type f -print0)

codesign --force --options runtime --timestamp --deep --entitlements "$ENTITLEMENTS" --sign "$APPLE_APPLICATION_IDENTITY" "$APP"
codesign --verify --deep --strict --verbose=2 \
  -R "anchor apple generic and certificate leaf[subject.OU] = \"$APPLE_TEAM_ID\"" "$APP"

# Notarize and staple the .app itself so direct Gatekeeper assessment after
# installation does not depend only on the outer installer ticket.
/usr/bin/ditto -c -k --keepParent "$APP" "$APP_ZIP"
notarize "$APP_ZIP"
xcrun stapler staple "$APP"
xcrun stapler validate "$APP"
spctl --assess --type execute --verbose=4 "$APP"
rm -f "$APP_ZIP"

mkdir -p "$PKG_ROOT/Applications"
/usr/bin/ditto "$APP" "$PKG_ROOT/Applications/OpenWorkGraph.app"

pkgbuild   --root "$PKG_ROOT"   --ownership recommended   --identifier "com.kinvectum.openworkgraph.pkg"   --version "$VERSION"   "$UNSIGNED"

productsign --sign "$APPLE_INSTALLER_IDENTITY" "$UNSIGNED" "$SIGNED"
rm -f "$UNSIGNED"
signature="$(LC_ALL=C pkgutil --check-signature "$SIGNED")"
printf '%s\n' "$signature" | grep -E "1\. Developer ID Installer: .*\($APPLE_TEAM_ID\)[[:space:]]*$" >/dev/null

notarize "$SIGNED"
xcrun stapler staple "$SIGNED"
xcrun stapler validate "$SIGNED"
spctl --assess --type install --verbose=4 "$SIGNED"

HASH="$(shasum -a 256 "$SIGNED" | awk '{print $1}')"
printf '%s  %s\n' "$HASH" "$(basename "$SIGNED")" > "$SIGNED.sha256"
rm -rf "$PKG_ROOT"
echo "Built signed/notarized offline app installer: $SIGNED"
