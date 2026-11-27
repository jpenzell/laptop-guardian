#!/bin/bash
# Laptop Guardian: one-line install on a Mac.
#
#   curl -fsSL https://raw.githubusercontent.com/jpenzell/laptop-guardian/main/install.sh | bash
#
# Options go after `bash -s --`, e.g.  ... | bash -s -- --no-autopilot
#   --no-autopilot   install and watch, but only notify (nudge mode); autopilot is the default
#   --dir PATH       where to keep the code (default ~/laptop-guardian)
#   --dry-run        print the steps without doing them
#
# What it does, in order: makes sure Apple's Command Line Tools are there (python3, git, the
# Swift compiler), clones or updates the repository, runs the tests, installs the helper as a
# login agent, builds and installs the shield in the menu bar, switches autopilot on, sends a
# test notification, and prints what to allow in System Settings. Everything runs as you.
set -euo pipefail

REPO_URL="https://github.com/jpenzell/laptop-guardian.git"
DIR="$HOME/laptop-guardian"
AUTOPILOT=1
DRY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --no-autopilot) AUTOPILOT=0 ;;
    --dir) DIR="$2"; shift ;;
    --dry-run) DRY=1 ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

say() { printf '\n%s\n' "$*"; }
run() { echo "+ $*"; if [ "$DRY" = 0 ]; then "$@"; fi; }

if [ "$DRY" = 0 ] && [ "$(uname -s)" != "Darwin" ]; then
  echo "Laptop Guardian runs on macOS (the helper reads the Mac's own memory-pressure signal)." >&2
  exit 1
fi

if [ "$DRY" = 0 ] && ! xcode-select -p >/dev/null 2>&1; then
  say "Apple's Command Line Tools are needed first (they bring python3, git and the Swift compiler)."
  say "macOS will offer to install them now. When that finishes, run this installer again."
  xcode-select --install || true
  exit 0
fi

PY=/usr/bin/python3
if [ "$DRY" = 0 ] && ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
  PY="$(command -v python3 || true)"
  if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
    echo "python3 3.9 or newer is needed; the Command Line Tools provide it (xcode-select --install)." >&2
    exit 1
  fi
fi

say "1/6  Getting the code into $DIR"
if [ -d "$DIR/.git" ]; then
  run git -C "$DIR" pull --ff-only
else
  run git clone "$REPO_URL" "$DIR"
fi
cd "$DIR" 2>/dev/null || [ "$DRY" = 1 ]

say "2/6  Running the tests on this Mac (a few seconds)"
run "$PY" test_guardian.py
run "$PY" test_scratch.py
run "$PY" test_archive.py

say "3/6  Installing the helper (starts at login, restarts if it dies)"
run "$PY" guardian.py install

say "4/6  Building the shield for the menu bar (about a minute)"
if ! run "$PY" guardian.py menu install; then
  say "The menu bar app did not build. The helper works without it; run 'python3 guardian.py menu install' later."
fi

if [ "$AUTOPILOT" = 1 ]; then
  say "5/6  Switching autopilot on"
  run "$PY" guardian.py autopilot on
else
  say "5/6  Leaving Guardian in notify-only mode (autopilot off)"
  run "$PY" guardian.py config --set mode=nudge
fi

say "6/6  A test notification"
run "$PY" guardian.py test-notify

say "Done. Look for the shield in the menu bar."
cat <<'TXT'
Two things macOS asks once:
  - Notifications: allow them for Guardian (and for Script Editor, which it falls back to).
  - Full Disk Access: so the helper can measure Documents, Downloads and Desktop. Run
      python3 guardian.py doctor
    and it prints the exact steps for this version of macOS.
Later:  python3 guardian.py status      python3 guardian.py report      python3 guardian.py update
TXT
