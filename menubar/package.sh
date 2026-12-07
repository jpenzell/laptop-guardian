#!/bin/bash
# Makes Guardian.dmg from the app build.sh has built: the window a person sees when they open
# the download, with Guardian and a shortcut to Applications to drag it onto.
#   GUARDIAN_BUNDLE=1 GUARDIAN_ARCHS="arm64 x86_64" bash build.sh && bash package.sh
# With GUARDIAN_SIGN_IDENTITY (and the notary settings build.sh describes) the disk image is
# signed, notarized and stapled too.
set -euo pipefail
cd "$(dirname "$0")"
APP=build/Guardian.app
[ -d "$APP" ] || { echo "build the app first: bash build.sh" >&2; exit 1; }
[ -f "$APP/Contents/Resources/helper/guardian.py" ] || {
  echo "this app has no helper inside; build it with GUARDIAN_BUNDLE=1" >&2; exit 1; }
STAGE=build/dmg
DMG=build/Guardian.dmg
rm -rf "$STAGE" "$DMG"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/Guardian.app"
ln -s /Applications "$STAGE/Applications"
hdiutil create -volname "Guardian" -srcfolder "$STAGE" -ov -format UDZO "$DMG" >/dev/null
rm -rf "$STAGE"
if [ -n "${GUARDIAN_SIGN_IDENTITY:-}" ]; then
  codesign --force --timestamp --sign "$GUARDIAN_SIGN_IDENTITY" "$DMG"
  NOTARY=()
  if [ -n "${GUARDIAN_NOTARY_PROFILE:-}" ]; then
    NOTARY=(--keychain-profile "$GUARDIAN_NOTARY_PROFILE")
  elif [ -n "${GUARDIAN_NOTARY_APPLE_ID:-}" ]; then
    NOTARY=(--apple-id "$GUARDIAN_NOTARY_APPLE_ID" --team-id "$GUARDIAN_NOTARY_TEAM_ID" --password "$GUARDIAN_NOTARY_PASSWORD")
  fi
  if [ "${#NOTARY[@]}" -gt 0 ]; then
    xcrun notarytool submit "$DMG" "${NOTARY[@]}" --wait
    xcrun stapler staple "$DMG"
  fi
fi
echo "made $DMG ($(du -h "$DMG" | cut -f1))"
