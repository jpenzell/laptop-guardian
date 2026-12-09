#!/bin/bash
# Sets up signing for Guardian's release builds, once, on the owner's Mac:
#   bash menubar/signing-setup.sh
# It makes the Developer ID certificate's private key here, has you upload the request to Apple
# and download the certificate, bundles the two into the file GitHub's build machine signs with,
# asks for the app-specific password, then puts each of the five values on your clipboard in turn
# for GitHub's "New repository secret" page. Nothing goes into your keychain, and the working
# folder is deleted at the end: after that the signing key exists only as a GitHub secret.
# If it stops halfway, run it again: it picks up where it left off.
# docs/SIGNING.md describes the same steps done by hand.
set -euo pipefail
REPO=jpenzell/laptop-guardian
DIR="${GUARDIAN_SIGNING_DIR:-$HOME/Library/Application Support/Guardian/signing}"
DL="${GUARDIAN_DOWNLOADS:-$HOME/Downloads}"
SSL=/usr/bin/openssl                  # Apple's LibreSSL: its .p12 files import on every macOS
[ -x "$SSL" ] || SSL=openssl

say() { printf '\n%s\n' "$*"; }
line() { printf '%s\n' "$*"; }
step() { printf '\n== %s\n' "$*"; }
go_on() { printf '\n%s ' "${1:-Press Return when that is done.}"; read -r _; }
fail() { printf '\n%s\n' "$*" >&2; exit 1; }

# Ask Apple whether an Apple ID + app-specific password + team can send builds to be checked
# ("notarized"). The first real setup saved a pair Apple refused, found only by the first build.
notary_check() {
  local out
  out="$(xcrun notarytool history --apple-id "$1" --team-id "$2" --password "$3" </dev/null 2>&1)" && { echo ok; return; }
  case "$out" in
    *greement*) echo agreement ;;
    *401*|*"Invalid credentials"*|*nauthenticated*|*"password is incorrect"*) echo bad ;;
    *) echo unknown ;;
  esac
}

ask_app_password() {
  APPPW=""
  while [ "${#APPPW}" -lt 16 ]; do
    printf 'Waiting for you: paste the app-specific password and press Return (nothing appears as you paste; that is normal): '
    read -r -s APPPW
    printf '\n'
    APPPW="$(printf '%s' "$APPPW" | tr -d ' ')"
    [ "${#APPPW}" -ge 16 ] || say "That looks too short; it has four groups of four letters (xxxx-xxxx-xxxx-xxxx)."
  done
}

# Sets EMAIL and APPPW to a pair Apple accepts for team TEAM (asks again until it does).
get_notary_login() {
  ask_app_password
  while :; do
    case "$(notary_check "$EMAIL" "$TEAM" "$APPPW")" in
      ok) say "Apple accepted that Apple ID and app-specific password."; return ;;
      agreement) say "Apple wants a new agreement accepted first: developer.apple.com > Account (sign in) shows it."
                 open "https://developer.apple.com/account" </dev/null >/dev/null 2>&1 || true
                 go_on "Waiting for you: accept it there, then press Return to ask Apple again."
                 continue ;;
      unknown) say "Could not ask Apple to check them right now (no network, or Apple's notary tool is missing);"
               line "going on without the check."; return ;;
    esac
    say "Apple refused that pair: $EMAIL with that app-specific password."
    line "The email must be the Apple ID you sign in to developer.apple.com with, and the password must be"
    line "one made under that same Apple ID (account.apple.com > Sign-In and Security > App-Specific Passwords)."
    printf 'Type the Apple ID email again (or just press Return to keep %s): ' "$EMAIL"
    read -r again
    [ -n "$again" ] && EMAIL="$again"
    ask_app_password
  done
}

if [ "${1:-}" = "--notary" ]; then
  # Fix only the notarization login (NOTARY_APPLE_ID, NOTARY_TEAM_ID, NOTARY_PASSWORD).
  say "Fixing the Apple ID and app-specific password the build machine uses to have Apple check builds."
  printf 'Type the Apple ID email you sign in to developer.apple.com with, then press Return: '
  read -r EMAIL
  say "Your Team ID is ten letters and digits, shown at developer.apple.com > Account > Membership details"
  line "(it is also the code in brackets in your certificate's name). That page is opening."
  open "https://developer.apple.com/account#MembershipDetailsCard" </dev/null >/dev/null 2>&1 || true
  printf 'Type the Team ID, then press Return: '
  read -r TEAM
  TEAM="$(printf '%s' "$TEAM" | tr -d ' ' | tr '[:lower:]' '[:upper:]')"
  say "If you need a new app-specific password: account.apple.com > Sign-In and Security >"
  line "App-Specific Passwords > the + button. That page is opening."
  open "https://account.apple.com/account/manage" </dev/null >/dev/null 2>&1 || true
  get_notary_login
  say "GitHub's secrets page is opening. Three secrets get the new values, one at a time."
  open "https://github.com/$REPO/settings/secrets/actions" </dev/null >/dev/null 2>&1 || true
  for NAME in NOTARY_APPLE_ID NOTARY_TEAM_ID NOTARY_PASSWORD; do
    case "$NAME" in
      NOTARY_APPLE_ID) VALUE="$EMAIL" ;;
      NOTARY_TEAM_ID) VALUE="$TEAM" ;;
      NOTARY_PASSWORD) VALUE="$APPPW" ;;
    esac
    printf '%s' "$VALUE" | pbcopy
    go_on "Waiting for you: click the pencil next to $NAME; its new value is on the clipboard. Paste it, click Update secret, then press Return."
  done
  printf '' | pbcopy
  say "Done. Tell Claude \"the notary secrets are fixed\": it will run the signed test build again."
  exit 0
fi

if [ "${1:-}" = "--start-over" ]; then
  rm -rf "$DIR"
  say "Started over: the earlier request and its key are gone."
fi
mkdir -p "$DIR"
chmod 700 "$DIR"
KEY="$DIR/key.pem"
CSR="$DIR/Guardian.certSigningRequest"
P12="$DIR/guardian.p12"
say "This takes about ten minutes. When it waits for you it says so; it is not stuck."
line "Press Control-C to stop at any time. Running it again picks up where it left off;"
line "  bash ~/laptop-guardian/menubar/signing-setup.sh --start-over   begins from scratch."

DESK="${GUARDIAN_DESKTOP:-$HOME/Desktop}"
apple_steps() {
  # a copy on the Desktop: the working folder is inside Library, which a browser's file window
  # hides (the first real run got stuck at "Choose File"). The request holds nothing secret.
  cp "$CSR" "$DESK/Guardian.certSigningRequest" 2>/dev/null || true
  say "The request (Guardian.certSigningRequest) is on your Desktop, and Apple's certificate page is"
  line "opening in your browser (sign in there if it asks). On that page:"
  line "  1. choose  Developer ID Application  and click Continue"
  line "  2. if it asks which kind, choose the  G2 Sub-CA  one"
  line "  3. Choose File > Desktop > Guardian.certSigningRequest, then Continue"
  line "  4. click Download (it lands in Downloads; leave it there)"
  open "https://developer.apple.com/account/resources/certificates/add" </dev/null >/dev/null 2>&1 || true
}

find_cer() {
  # the newest .cer in Downloads that arrived after this Mac's request was made
  find "$DL" -maxdepth 1 -name '*.cer' -newer "$KEY" -print 2>/dev/null </dev/null | while read -r f; do
    printf '%s\t%s\n' "$(stat -f %m "$f" 2>/dev/null || stat -c %Y "$f")" "$f"; done | sort -rn | head -1 | cut -f2-
}

step "1 of 4: the certificate request"
if [ -f "$DIR/email" ]; then
  EMAIL="$(cat "$DIR/email")"
else
  printf 'Type your Apple ID email (the one you enrolled with), then press Return: '
  read -r EMAIL
  [ -n "$EMAIL" ] || fail "An email is needed; run this again."
  printf '%s' "$EMAIL" > "$DIR/email"
fi
if [ ! -f "$KEY" ] || [ ! -s "$CSR" ]; then
  printf 'Type your name as Apple shows it on your developer account, then press Return: '
  read -r NAME
  if [ ! -f "$KEY" ]; then
    "$SSL" genrsa -out "$KEY.new" 2048 </dev/null >/dev/null 2>&1 || fail "Could not make a key (openssl genrsa)."
    mv "$KEY.new" "$KEY"
    chmod 600 "$KEY"
  fi
  # stdin closed: openssl must never sit waiting for typed answers
  "$SSL" req -new -key "$KEY" -out "$CSR.new" -subj "/emailAddress=$EMAIL/CN=${NAME:-Guardian}/C=US" </dev/null \
    || fail "Could not make the certificate request (openssl req)."
  mv "$CSR.new" "$CSR"
fi

step "2 of 4: the certificate"
CER="$(find_cer)"
if [ -z "$CER" ]; then
  apple_steps
  line "If macOS asks whether Terminal may use your Downloads folder, click Allow."
fi
tries=0
while [ -z "$CER" ]; do
  go_on "Waiting for you: when the certificate has downloaded, press Return."
  CER="$(find_cer)"
  tries=$((tries + 1))
  if [ -z "$CER" ] && [ "$tries" -ge 2 ]; then
    say "No new certificate in Downloads yet. If it went somewhere else, drag the .cer file into this"
    printf '%s' "window and press Return; or just press Return to look in Downloads again: "
    read -r DRAGGED
    # a path dragged into Terminal arrives with a trailing space and backslashes before spaces
    DRAGGED="$(printf '%s' "$DRAGGED" | sed -e 's/ *$//' -e "s/^'//" -e "s/'$//" -e 's/\\\(.\)/\1/g')"
    if [ -n "$DRAGGED" ] && [ -f "$DRAGGED" ]; then
      CER="$DRAGGED"
    else
      CER="$(find_cer)"
      [ -n "$CER" ] || apple_steps
    fi
    tries=0
  fi
done
[ -f "$CER" ] || fail "No certificate file found. Run this again once it has downloaded."
PEM="$DIR/cert.pem"
"$SSL" x509 -inform DER -in "$CER" -out "$PEM" </dev/null 2>/dev/null || "$SSL" x509 -in "$CER" -out "$PEM" </dev/null \
  || fail "$CER is not a certificate file."
SUBJECT="$("$SSL" x509 -noout -subject -in "$PEM" </dev/null)"
case "$SUBJECT" in
  *"Developer ID Application"*) ;;
  *) fail "That is not a Developer ID Application certificate ($SUBJECT). On Apple's page choose
Developer ID Application, upload the same request again, and run this again." ;;
esac
if [ "$("$SSL" x509 -noout -modulus -in "$PEM" | "$SSL" md5)" != "$("$SSL" rsa -noout -modulus -in "$KEY" 2>/dev/null | "$SSL" md5)" ]; then
  fail "That certificate was made from a different request, not the one this Mac made. Upload
$CSR on Apple's page, download what it gives back, and run this again."
fi
TEAM="$(printf '%s' "$SUBJECT" | sed -n 's/.*(\([A-Z0-9]\{10\}\)).*/\1/p' | head -1)"
[ -n "$TEAM" ] || fail "Could not read the Team ID from the certificate ($SUBJECT)."
say "Certificate OK: $(printf '%s' "$SUBJECT" | sed -n 's/.*\(Developer ID Application: [^/,]*\).*/\1/p')"

PASS="$("$SSL" rand -hex 16 </dev/null)"
"$SSL" pkcs12 -export -inkey "$KEY" -in "$PEM" -name "Guardian Developer ID" -out "$P12" -passout "pass:$PASS" </dev/null
"$SSL" pkcs12 -in "$P12" -passin "pass:$PASS" -noout </dev/null 2>/dev/null || fail "Could not make the signing file."

step "3 of 4: the app-specific password (lets the build machine send builds to Apple to check)"
say "Apple's account page is opening. Sign in, then: Sign-In and Security > App-Specific Passwords >"
line "the + button, name it  Guardian notary , and copy the password it shows (xxxx-xxxx-xxxx-xxxx)."
open "https://account.apple.com/account/manage" || true
get_notary_login

step "4 of 4: the five secrets on GitHub"
say "GitHub's New secret page is opening (sign in if asked). Each name and each value is put on your"
line "clipboard in turn: paste it, come back here, press Return."
open "https://github.com/$REPO/settings/secrets/actions/new" || true
P12B64="$(base64 -i "$P12" 2>/dev/null || base64 < "$P12")"
P12B64="$(printf '%s' "$P12B64" | tr -d '\n')"
n=0
for NAME in DEVELOPER_ID_P12 DEVELOPER_ID_P12_PASSWORD NOTARY_APPLE_ID NOTARY_TEAM_ID NOTARY_PASSWORD; do
  n=$((n + 1))
  case "$NAME" in
    DEVELOPER_ID_P12) VALUE="$P12B64" ;;
    DEVELOPER_ID_P12_PASSWORD) VALUE="$PASS" ;;
    NOTARY_APPLE_ID) VALUE="$EMAIL" ;;
    NOTARY_TEAM_ID) VALUE="$TEAM" ;;
    NOTARY_PASSWORD) VALUE="$APPPW" ;;
  esac
  printf '%s' "$NAME" | pbcopy
  go_on "Waiting for you. Secret $n of 5: its name, $NAME, is on the clipboard. Paste it into Name, then press Return."
  printf '%s' "$VALUE" | pbcopy
  if [ "$n" -lt 5 ]; then
    go_on "Its value is on the clipboard. Paste it into Secret, click Add secret, click New repository secret, then press Return."
  else
    go_on "Its value is on the clipboard. Paste it into Secret, click Add secret, then press Return."
  fi
done
printf '' | pbcopy
rm -rf "$DIR"
rm -f "$DESK/Guardian.certSigningRequest"
say "Done. The signing key now exists only as a GitHub secret; this Mac's copy is deleted."
say "Tell Claude \"the signing secrets are in\": it will make a signed test build, check that Apple"
line "accepts it, and then publish Guardian for download."
