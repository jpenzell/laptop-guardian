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

mkdir -p "$DIR"
chmod 700 "$DIR"
KEY="$DIR/key.pem"
CSR="$DIR/Guardian.certSigningRequest"
P12="$DIR/guardian.p12"

step "1 of 4: the certificate request"
if [ -f "$DIR/email" ]; then
  EMAIL="$(cat "$DIR/email")"
else
  printf 'Your Apple ID email (the one you enrolled with): '
  read -r EMAIL
  [ -n "$EMAIL" ] || fail "An email is needed; run this again."
  printf '%s' "$EMAIL" > "$DIR/email"
fi
if [ ! -f "$KEY" ]; then
  printf 'Your name, as Apple shows it on your developer account: '
  read -r NAME
  "$SSL" genrsa -out "$KEY" 2048 2>/dev/null
  chmod 600 "$KEY"
  "$SSL" req -new -key "$KEY" -out "$CSR" -subj "/emailAddress=$EMAIL/CN=${NAME:-Guardian}/C=US"
  say "Made the request: Finder is showing it (Guardian.certSigningRequest). Apple's certificate page"
  line "is opening. There:"
  line "  1. choose  Developer ID Application  and click Continue"
  line "  2. if it asks which kind, choose the  G2 Sub-CA  one"
  line "  3. Choose File: pick Guardian.certSigningRequest (the file Finder is showing), Continue"
  line "  4. click Download (it lands in Downloads; leave it there)"
  open -R "$CSR" || true
  open "https://developer.apple.com/account/resources/certificates/add" || true
else
  say "The request was made on an earlier run; looking for the certificate Apple gave back."
fi

step "2 of 4: the certificate"
CER=""
for try in 1 2 3 4; do
  CER="$(find "$DL" -maxdepth 1 -name '*.cer' -newer "$KEY" -print 2>/dev/null | while read -r f; do
           printf '%s\t%s\n' "$(stat -f %m "$f" 2>/dev/null || stat -c %Y "$f")" "$f"; done | sort -rn | head -1 | cut -f2-)"
  [ -n "$CER" ] && break
  if [ "$try" -lt 4 ]; then
    go_on "When the certificate has downloaded, press Return."
  fi
done
if [ -z "$CER" ]; then
  printf 'Drag the downloaded .cer file into this window, then press Return: '
  read -r CER
  # a path dragged into Terminal arrives with a trailing space and backslashes before spaces
  CER="$(printf '%s' "$CER" | sed -e 's/ *$//' -e "s/^'//" -e "s/'$//" -e 's/\\\(.\)/\1/g')"
fi
[ -f "$CER" ] || fail "No certificate file found. Run this again once it has downloaded."
PEM="$DIR/cert.pem"
"$SSL" x509 -inform DER -in "$CER" -out "$PEM" 2>/dev/null || "$SSL" x509 -in "$CER" -out "$PEM" \
  || fail "$CER is not a certificate file."
SUBJECT="$("$SSL" x509 -noout -subject -in "$PEM")"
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

PASS="$("$SSL" rand -hex 16)"
"$SSL" pkcs12 -export -inkey "$KEY" -in "$PEM" -name "Guardian Developer ID" -out "$P12" -passout "pass:$PASS"
"$SSL" pkcs12 -in "$P12" -passin "pass:$PASS" -noout 2>/dev/null || fail "Could not make the signing file."

step "3 of 4: the app-specific password (lets the build machine send builds to Apple to check)"
say "Apple's account page is opening. Sign in, then: Sign-In and Security > App-Specific Passwords >"
line "the + button, name it  Guardian notary , and copy the password it shows (xxxx-xxxx-xxxx-xxxx)."
open "https://account.apple.com/account/manage" || true
APPPW=""
while [ "${#APPPW}" -lt 16 ]; do
  printf 'Paste it here (it will not show on screen) and press Return: '
  read -r -s APPPW
  printf '\n'
  APPPW="$(printf '%s' "$APPPW" | tr -d ' ')"
  [ "${#APPPW}" -ge 16 ] || say "That looks too short; it has four groups of four letters."
done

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
  go_on "Secret $n of 5: its name, $NAME, is on the clipboard. Paste it into Name, then press Return."
  printf '%s' "$VALUE" | pbcopy
  if [ "$n" -lt 5 ]; then
    go_on "Its value is on the clipboard. Paste it into Secret, click Add secret, click New repository secret, then press Return."
  else
    go_on "Its value is on the clipboard. Paste it into Secret, click Add secret, then press Return."
  fi
done
printf '' | pbcopy
rm -rf "$DIR"
say "Done. The signing key now exists only as a GitHub secret; this Mac's copy is deleted."
say "Tell Claude \"the signing secrets are in\": it will make a signed test build, check that Apple"
line "accepts it, and then publish Guardian for download."
