# Beta: feedback, daily summaries and updates

## How it fits together

- **On each Mac** the helper offers *Send feedback…* and, once (an hour after it starts), asks
  whether it may send an anonymous daily summary. What is sent: [PRIVACY.md](PRIVACY.md).
- **The server** (`server/`) is a Cloudflare Worker with a D1 database `guardian-beta`. It takes
  `POST /v1/checkin` (one row per Mac per day) and `POST /v1/feedback` (at most ten a day per
  Mac), and shows everything at **`/admin`**, behind a password.
- **Updates**: a downloaded Guardian checks GitHub's latest release once a day. *Update
  Guardian* in the shield downloads the release's `Guardian.dmg`, checks that Apple notarized
  the app inside, that the same developer team signed it, and that it is newer, then puts it in
  place of the old app and restarts it. Anything doubtful leaves the old app untouched and opens
  the download page instead. Source installs keep updating with git as before.

## Deploying the server (once)

The database already exists. The Worker is deployed by the **Beta server** workflow whenever
`server/` changes on `main`, once one repository secret exists (GitHub > the repository >
Settings > Secrets and variables > Actions > New repository secret):

- `CLOUDFLARE_API_TOKEN`: Cloudflare dashboard > My Profile > API Tokens > Create Token > use
  the **Edit Cloudflare Workers** template, then *Add more* > Account > **D1** > Edit. Create it
  and copy the token once. (Only if that token can reach more than one Cloudflare account, also
  add `CLOUDFLARE_ACCOUNT_ID`, from Workers & Pages, right-hand column.)

Then run Actions > **Beta server** > Run workflow (or push a change to `server/`). The log ends
with the Worker's address, `https://guardian-beta.lucky-river-e241.workers.dev`. That address
is in `BETA_SERVER` in `guardian.py`; a release carries it to every Mac.

## Reading what came in

Open `https://guardian-beta.lucky-river-e241.workers.dev/admin`. The browser asks for a user
name (anything) and the password. The page lists feedback newest first, then each Mac's latest
day: how tight memory was, slow spells, what Guardian did, errors, disk space and the biggest
apps. Click a Mac for its history and the exact summary it sent.

To set or change the password: add (or update) the repository secret `DASHBOARD_PASSWORD`
(Settings > Secrets and variables > Actions), then run Actions > Beta server > Run workflow. Only the
password's SHA-256 reaches Cloudflare, as an encrypted Worker secret; the hash in
`server/wrangler.toml` is then no longer deployed, and the run checks the new password works. Keep
the password in a password manager: nothing else holds it.

## Deleting a tester's data

Every report carries the Mac's code, the 8 characters shown in that Mac's shield menu ("Mac
1a2b3c4d") and at the start of its row on the dashboard. When a tester asks for their data to be
removed, ask them for that code and run, in Cloudflare's D1 console for `guardian-beta`:

```sql
DELETE FROM checkins WHERE install LIKE '1a2b3c4d%';
DELETE FROM feedback WHERE install LIKE '1a2b3c4d%';
```

(An assistant with the Cloudflare connector can run this too.) At the end of the beta, empty
both tables the same way without the `WHERE`, as the privacy note promises.

## Shipping a fix

Raise `VERSION` in `guardian.py`, add a line to `CHANGELOG.md`, push to `main`, then Actions >
**Release** > Run workflow with *Publish* ticked. Within a day every downloaded copy shows
*Update Guardian*, and one click installs it.
