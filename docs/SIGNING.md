# Signing Guardian so any Mac opens it

A Mac refuses to open a downloaded app unless Apple can tell who made it. Two things fix
that: an Apple Developer ID (a paid membership, about $99 a year) and "notarization" (Apple
scans each build; free with the membership). Once the five values below are saved in the
repository's settings, every release is signed and notarized by GitHub's build machine. No
certificate lives on your own Mac's disk beyond the day you create it.

## Part 1: only the owner can do this (about 15 minutes, then a wait)

1. **Join the Apple Developer Program.** <https://developer.apple.com/programs/enroll/>, sign in
   with your Apple ID, choose **Individual** (your name appears as the developer; approval is
   usually a day or two) or **Organization** (the company's name appears; Apple asks for the
   company's D-U-N-S number and it can take a week or more). Individual is the quick way and
   can be changed later.
2. When Apple confirms, note your **Team ID**: <https://developer.apple.com/account> > Membership
   details (ten letters and digits).
3. Make an **app-specific password** for notarization: <https://account.apple.com> > Sign-In and
   Security > App-Specific Passwords > "+", name it "Guardian notary". Keep the password it
   shows (xxxx-xxxx-xxxx-xxxx).

## Parts 2 and 3, the guided way (about ten minutes, on your Mac)

In Terminal:

```
cd ~/laptop-guardian && python3 guardian.py update; bash menubar/signing-setup.sh
```

It asks for your Apple ID email and your name, makes the certificate request and opens Apple's
certificate page (choose **Developer ID Application**, upload Guardian.certSigningRequest from your Desktop, click
Download). It checks that what you downloaded is the right kind of certificate and was made from
this Mac's request, opens Apple's account page for the app-specific password (Part 1, step 3; you
paste it into Terminal, where it does not show), then opens GitHub's New secret page and puts each
of the five names and values on your clipboard in turn. Nothing goes into your keychain, and its
working folder is deleted at the end. If it stops halfway, run it again: it picks up where it left
off; `bash menubar/signing-setup.sh --start-over` begins from scratch. The Team ID is read from the certificate, so Part 1, step 2 is not needed this way.

Before saving them, it asks Apple whether the Apple ID and app-specific password work, and asks
again if Apple refuses them. If a release build later says "Invalid credentials" from Apple, only
those need fixing: `bash menubar/signing-setup.sh --notary` checks a new pair with Apple and walks
the three NOTARY_ secrets on GitHub's page.

The same steps by hand follow, for reference.

## Part 2 by hand: the certificate (five minutes on a Mac)

1. Open **Keychain Access** > menu Keychain Access > Certificate Assistant > **Request a
   Certificate From a Certificate Authority**. Your email, your name, "Saved to disk". This makes
   a small `.certSigningRequest` file.
2. <https://developer.apple.com/account/resources/certificates/add> > **Developer ID Application** >
   upload that file > download the `.cer` > double-click it (it lands in Keychain Access under
   "login" > "My Certificates" as "Developer ID Application: Your Name (TEAMID)").
3. In Keychain Access, right-click that certificate > **Export** > format `.p12` > give it a
   password you make up now. This file plus its password is the signing identity.

## Part 3 by hand: hand the five values to GitHub

On github.com open the repository > **Settings > Secrets and variables > Actions > New
repository secret**, five times:

| name | value |
|---|---|
| `DEVELOPER_ID_P12` | the `.p12` file as text: in Terminal `base64 -i Certificates.p12 \| pbcopy`, then paste |
| `DEVELOPER_ID_P12_PASSWORD` | the password you made up in Part 2, step 3 |
| `NOTARY_APPLE_ID` | your Apple ID email |
| `NOTARY_TEAM_ID` | the Team ID from Part 1, step 2 |
| `NOTARY_PASSWORD` | the app-specific password from Part 1, step 3 |

Then delete the `.p12` and `.certSigningRequest` files from your Mac. Secrets cannot be read
back by anyone, including assistants; they are only handed to the release build.

## Part 4: a release

On github.com open the repository > **Actions > Release > Run workflow**, tick **Publish**, and
click the green button (pushing the branch `release` does the same). About ten minutes later
`Guardian.dmg` is on the repository's Releases page as `v<version>`: built for Apple silicon and
Intel with its helper inside, signed, and notarized by Apple. With Publish unticked the same run
is a rehearsal: it builds the disk image and keeps it with the run without publishing anything.
Without the secrets the build is unsigned, and a published one carries a note telling people
about "Open Anyway".

To check a downloaded copy:
`spctl -a -vv -t open --context context:primary-signature Guardian.dmg` should say
"accepted, source=Notarized Developer ID". The release run makes the same check on the app and
on the disk image before it publishes, and prints Apple's reasons if Apple refuses a build.
