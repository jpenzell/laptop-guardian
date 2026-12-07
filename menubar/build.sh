#!/bin/bash
# Builds Guardian.app (the shield in the menu bar) with Apple's Command Line Tools: no Xcode,
# no packages. `guardian.py menu install` runs this and puts the result in ~/Applications.
set -euo pipefail
cd "$(dirname "$0")"
OUT=build
APP="$OUT/Guardian.app"
rm -rf "$OUT"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
# Built for the Mac it is built on. An app marked "macOS 13.0 or later" does not open on
# macOS 12, so an older Mac gets its own version as the floor; a newer one keeps 13.0.
# GUARDIAN_MACOS_MIN overrides it (to try an older floor from a newer Mac).
HOST="$(sw_vers -productVersion)"
MAJOR="${HOST%%.*}"
REST="${HOST#*.}"
MINOR="${REST%%.*}"
if [ "$MAJOR" -ge 13 ]; then MIN=13.0
elif [ "$MAJOR" -ge 11 ]; then MIN="$MAJOR.0"
elif [ "$MAJOR" -eq 10 ] && [ "$MINOR" -ge 15 ]; then MIN=10.15
else
  echo "The menu bar app needs macOS 10.15 or newer; this Mac has $HOST. The helper works without it." >&2
  exit 1
fi
MIN="${GUARDIAN_MACOS_MIN:-$MIN}"
# One architecture by default (this Mac's). A release sets GUARDIAN_ARCHS="arm64 x86_64" for an
# app that runs on Apple silicon and Intel alike.
ARCHS="${GUARDIAN_ARCHS:-$(uname -m)}"
SLICES=()
for A in $ARCHS; do
  swiftc -O -swift-version 5 -target "$A-apple-macos$MIN" main.swift -o "$OUT/Guardian-$A"
  SLICES+=("$OUT/Guardian-$A")
done
if [ "${#SLICES[@]}" -gt 1 ]; then
  lipo -create "${SLICES[@]}" -output "$APP/Contents/MacOS/Guardian"
else
  cp "${SLICES[0]}" "$APP/Contents/MacOS/Guardian"
fi
rm -f "${SLICES[@]}"
cp Info.plist "$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set :LSMinimumSystemVersion $MIN" "$APP/Contents/Info.plist"
# The app carries the helper's version number, so the two can be compared.
VERSION="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' ../guardian.py | head -1)"
if [ -n "$VERSION" ]; then
  /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" "$APP/Contents/Info.plist"
fi
# A downloadable Guardian carries its helper inside (GUARDIAN_BUNDLE=1): on first launch the
# app copies it to ~/Library/Application Support/Guardian and installs it from there. A build
# from a git clone does not need this; its helper runs from the clone.
if [ -n "${GUARDIAN_BUNDLE:-}" ]; then
  H="$APP/Contents/Resources/helper"
  mkdir -p "$H/chrome-extension"
  cp ../guardian.py ../scratch.py ../archive.py ../guardian_mcp.py ../LICENSE "$H/"
  cp ../chrome-extension/manifest.json ../chrome-extension/*.js ../chrome-extension/*.html "$H/chrome-extension/"
  cp -R ../chrome-extension/icons "$H/chrome-extension/icons"
  rm -f "$H/chrome-extension"/test_*
fi
ICONSET="$OUT/AppIcon.iconset"
mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  "$APP/Contents/MacOS/Guardian" --icon "$ICONSET/icon_${s}x${s}.png" "$s"
  "$APP/Contents/MacOS/Guardian" --icon "$ICONSET/icon_${s}x${s}@2x.png" "$((s * 2))"
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
rm -rf "$ICONSET"
# Signing. Ad hoc by default, which is fine on the Mac that built the app. To hand the app to
# another Mac without Gatekeeper refusing it, sign with a Developer ID and notarize:
#   GUARDIAN_SIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"
#   GUARDIAN_NOTARY_PROFILE=guardian     # made once with: xcrun notarytool store-credentials guardian
# then `python3 guardian.py menu install` (which runs this script) signs, notarizes and staples.
#   (or, on a build machine with no keychain profile: GUARDIAN_NOTARY_APPLE_ID, GUARDIAN_NOTARY_TEAM_ID
#    and GUARDIAN_NOTARY_PASSWORD, an app-specific password)
if [ -n "${GUARDIAN_SIGN_IDENTITY:-}" ]; then
  codesign --force --options runtime --timestamp --sign "$GUARDIAN_SIGN_IDENTITY" "$APP"
  NOTARY=()
  if [ -n "${GUARDIAN_NOTARY_PROFILE:-}" ]; then
    NOTARY=(--keychain-profile "$GUARDIAN_NOTARY_PROFILE")
  elif [ -n "${GUARDIAN_NOTARY_APPLE_ID:-}" ]; then
    NOTARY=(--apple-id "$GUARDIAN_NOTARY_APPLE_ID" --team-id "$GUARDIAN_NOTARY_TEAM_ID" --password "$GUARDIAN_NOTARY_PASSWORD")
  fi
  if [ "${#NOTARY[@]}" -gt 0 ]; then
    ZIP="$OUT/Guardian.zip"
    ditto -c -k --keepParent "$APP" "$ZIP"
    xcrun notarytool submit "$ZIP" "${NOTARY[@]}" --wait
    xcrun stapler staple "$APP"
    rm -f "$ZIP"
  fi
  codesign --verify --strict "$APP"
  echo "signed as $GUARDIAN_SIGN_IDENTITY"
else
  codesign --force --sign - "$APP" >/dev/null 2>&1
fi
echo "built $APP (for macOS $MIN and newer)"
