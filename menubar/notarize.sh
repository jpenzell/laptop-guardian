#!/bin/bash
# notarize.sh FILE [TARGET]: hands FILE to Apple's notary service, waits for the answer, and
# staples the ticket onto TARGET (FILE itself when no TARGET is given; an app is sent as a zip
# and the ticket goes on the app). When Apple says no, prints Apple's own list of reasons and
# fails, so a build machine's log shows why. Reads the same settings build.sh describes:
# GUARDIAN_NOTARY_PROFILE, or GUARDIAN_NOTARY_APPLE_ID + GUARDIAN_NOTARY_TEAM_ID +
# GUARDIAN_NOTARY_PASSWORD. With neither it does nothing.
set -euo pipefail
FILE="$1"
TARGET="${2:-$1}"
if [ -n "${GUARDIAN_NOTARY_PROFILE:-}" ]; then
  ARGS=(--keychain-profile "$GUARDIAN_NOTARY_PROFILE")
elif [ -n "${GUARDIAN_NOTARY_APPLE_ID:-}" ]; then
  ARGS=(--apple-id "$GUARDIAN_NOTARY_APPLE_ID" --team-id "${GUARDIAN_NOTARY_TEAM_ID:-}" --password "${GUARDIAN_NOTARY_PASSWORD:-}")
else
  echo "no notary settings: $TARGET is not notarized"
  exit 0
fi
LOG="$(mktemp)"
xcrun notarytool submit "$FILE" "${ARGS[@]}" --wait 2>&1 | tee "$LOG" || true
if ! grep -q "status: Accepted" "$LOG"; then
  ID="$(sed -n 's/^ *id: //p' "$LOG" | head -1)"
  echo "Apple did not accept $FILE." >&2
  if [ -n "$ID" ]; then
    echo "Apple's reasons:" >&2
    xcrun notarytool log "$ID" "${ARGS[@]}" >&2 || true
  fi
  rm -f "$LOG"
  exit 1
fi
rm -f "$LOG"
xcrun stapler staple "$TARGET"
