#!/bin/bash
set -euo pipefail

# The Mac download for one person: open it and drag the app to Applications.
# It holds the same app as the .pkg, which organizations install with their own tools.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIST="$ROOT/dist"
APP="$DIST/OpenWorkGraph.app"
STAGE="$DIST/.dmg-root"
DMG="$DIST/OpenWorkGraph-macOS.dmg"

if [[ ! -d "$APP" ]]; then
  echo "Expected $APP. Run scripts/build_macos_app_bundle.sh first." >&2
  exit 2
fi

codesign --verify --deep --strict --verbose=2 "$APP"

rm -rf "$STAGE"
rm -f "$DMG" "$DMG.sha256"
mkdir -p "$STAGE"
/usr/bin/ditto "$APP" "$STAGE/OpenWorkGraph.app"
ln -s /Applications "$STAGE/Applications"

# hdiutil can find the new disk busy for a moment, for example while Spotlight reads it.
for attempt in 1 2 3 4 5; do
  if hdiutil create -volname "OpenWorkGraph" -srcfolder "$STAGE" -fs APFS -format ULMO -ov "$DMG"; then break; fi
  if [[ "$attempt" == 5 ]]; then exit 1; fi
  sleep $((attempt * 5))
done
hdiutil verify "$DMG"
rm -rf "$STAGE"

HASH="$(shasum -a 256 "$DMG" | awk '{print $1}')"
printf '%s  %s\n' "$HASH" "$(basename "$DMG")" > "$DMG.sha256"
echo "Built macOS download: $DMG"
