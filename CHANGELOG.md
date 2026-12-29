# Changelog

Guardian was developed from 2026-11-10 to 2026-11-23 inside the `imagination-applied`
repository and moved here as one commit on 2026-11-23. The history below is reconstructed
from that branch's commit messages, so the fixes the README used to point at "in the git log"
are still on record.

## 1.6.0 (unreleased): slow moments during AI work: mark them, ease them, check that it helped

For an 8 GB Mac where an AI task, a browser and typing all want the same memory. Built on
1.5.1. With relief off (the default) Guardian acts as before; only the measuring is new.

- **"It felt slow just now"** at the top of the shield's menu (and `guardian slow`). One click
  marks the moment and says what this Mac was doing in the minute before, from readings it
  already had plus one fresh look: it was this Mac (memory being read back from disk or
  unsqueezed, macOS at critical, the processor held back for heat, a queue), this Mac was
  calm (so a slow reply was not this Mac's memory), or there are no readings to say. Not
  measured is never written down as calm.
- **Relief around AI work, off unless you turn it on** (`relief`; This Mac's Guardian → "Ease
  the Mac around my AI work"). Heavy disk scans (the disk census, the daily tidy-up, the
  work-folder scan, the "Free up disk space" measurement) wait for a quiet moment, at most 12
  hours (the daily tidy-up, which has its own hour, at most one day) and never when the disk
  is nearly full. When two readings in a row are slow during AI
  work, Guardian may offer one thing: up to five Chrome tabs unused for ten minutes go to
  sleep. Yes or no on the shield, or without asking if you choose that (act mode only).
- **Extension 0.5.2 decides which tabs, and looks twice.** Never the tab in front, a draft, a
  call, an AI conversation, a tab in a group or still loading, a tab on the same site as the
  tab in front, or one whose idle time is unknown; each tab is checked again the moment before
  it sleeps; eight tabs at most whatever is asked; nothing once the Mac has eased. It tells
  Guardian whether the tab in front is an AI conversation as yes or no, never which.
- **Did it help?** Every refresh, trim, quit, simulator shutdown, step-aside and relief is
  followed: how slow it was before, about two minutes after, and whether that lasted to ten
  minutes; a restart of the helper keeps open follow-ups and what you said. The menu asks
  "Did … help?" (better, same, worse) when it had been slow. With
  relief on, two actions in a row with no lasting gain are held back for six hours, three or
  one "worse" for a day. Memory and disk given back are written down as supporting numbers.
- **A trial that can be read afterwards** (`guardian trial start | stop | status | report`, and
  in the menu). Eight days, relief off and on by the calendar in alternating order, the same
  trigger counted both ways, raw counts and hours next to the paired differences, and a verdict
  only after three comparable pairs. The measures are fixed in `docs/TRIAL.md`.
- **Two columns in `samples.tsv`**: who was at the Mac (`ai`, `on`, `away`, `?`) and the trial's
  condition. Guardian's own processor time is written to the diary hourly.

Not yet run on a real Mac: the menu rows, the offer, and the trial itself.

## 1.5.1 (2026-12-29): "Quit Xcode first" with Xcode closed

- **"Quit Xcode first" no longer appears with Xcode closed.** A command-line tool that ships
  inside an app (the `git` under `Xcode.app/Contents/Developer`) counted as the app being open,
  so one stuck `git` blocked "Clear it" for a day. Only the app itself counts now.

## 1.5.0 (2026-12-29): when the sum is the problem; clearing and moving without a drive

From a week on an 8 GB Mac running Claude, ChatGPT, Chrome and Xcode at once: memory was tight
85% of the time, nothing was done for the last three and a half days because no single app was
over its own limit, and the disk reached 3.2 GB free and then ran out.

- **The biggest unused app is named when memory stays tight.** After 20 minutes of pressure,
  the largest ordinary app that has not been in front or busy for 90 minutes gets a line on
  the shield with a Quit button (the same as Cmd+Q: the app asks about unsaved work). Never
  automatic; AI apps, browsers and anything in `protect` are never named. `idle_apps`.
- **A booted iOS Simulator is one line, not 200 "other" programs,** and an unused one can be
  shut down from the shield (`devtools.simulator`: `ask`, `auto` or `never`).
- **Disk emergency under 5 GB free** (`disk.emergency_gb`): the shield goes red, Guardian says
  so hourly, clears caches every half hour, offers "Free up disk space" every four hours, and
  may refresh an AI app set to auto at 1.5 GB, because quitting an app is what returns swap.
- **"Free up disk space" can clear what rebuilds itself.** Xcode's build products and device
  support files (8.5 GB on that Mac) are rows with a "Clear it" button, only while Xcode is
  closed. Device support is its own row in the disk report.
- **It can move things to Dropbox when no drive is connected.** The checked archive is written
  into the Dropbox folder; once Dropbox has uploaded it, Guardian asks macOS to keep it online
  only, which is when the space comes back, and says so. The move needs room for the copy
  first. Restore works as before. Only the Dropbox folder macOS manages
  (`~/Library/CloudStorage`) qualifies; iCloud Drive is not offered yet. `archive.cloud`.
- **A reinstall keeps the program that holds the folder permissions.** On a Mac whose developer
  folder points at Xcode, `install` (and so `update` from Terminal) started the helper as
  Xcode's Python, which macOS has allowed nothing, and Documents, Downloads, Desktop and the
  drive went unreadable without a word. The interpreter of the existing install is now kept
  while it still works.
- **Extension 0.5.1: a worker whose alarms are gone puts them back.** On that Mac two copies
  were loaded and switched on and neither had been heard from in nine days. The alarms were
  only set on install and on browser start; if Chrome drops them without either event, nothing
  wakes the extension again. Now every worker start restores a missing alarm.
- **A watched work folder is no longer offered whole.** `~/Documents/Codex` (16.6 GB, changed
  that day) was the first row; only its unused sub-folders are rows now.
- **`guardian status` counts agent sessions** and the helper programs each one started.

## 1.4.9 (2026-12-17): no more daily AI runs; the diagnosis no longer moves the disk floor

From a month of status pages from two Macs:

- **The automatic AI diagnosis is off unless you turn it on** (`ai.auto`). It ran after any day
  with three pressure episodes, which on an 8 GB Mac is every day: a run in the owner's AI app
  each day, started when memory was already short. "Ask the AI what is slowing this Mac" in
  the menu and `guardian ask` still run one on request.
- **A diagnosis can no longer change the disk floor.** One raised it from 20 GB to 40 GB on a
  Mac with 13 GB free, which made "Only 13 GB of disk is free" permanent. A floor that a
  diagnosis set is put back to what it replaced when the helper starts; a floor the owner
  chose is left alone.
- **Asking Claude leaves no saved conversation.** The `claude` tool is now run with
  `--no-session-persistence` in an empty folder (and asked again without the flag if it is too
  old to know it), as ChatGPT's engine already was with `--ephemeral`.
- **The status page says more about the AI apps:** what the biggest app's memory is made of
  ("Inside ChatGPT: codex 3.8 GB, ..."), which AI wrote each diagnosis, and every settings
  change in the last week.

## 1.4.8 (2026-12-13): a failed move says which file and which disk

The first real move to a drive stopped with "[Errno 5] Input/output error" and nothing else.
A move that fails now names the file and says whether this Mac could not read it or the drive
could not write it, with what to try (plug the drive in directly, Disk Utility's First Aid, or
leave that item out). The same wording is used when a second copy or a restore fails. Nothing
about what is moved or kept changed: any error still leaves the original where it was.

## 1.4.7 (2026-12-13): the rest of Codex's second review

From Codex's second review (log 5179), checked against the code:

- **Chrome extension 0.5.0.** It now watches every frame of a page, so a draft in an embedded
  editor keeps its tab awake. Unsent text is kept per form: sending a search box no longer
  clears a letter in another form. A tab the extension has never heard from (open since before
  it was added, or on a site whose access you withheld) is left alone. **Parking is off unless
  you turn it on** in its settings. The store description fits Chrome's 132 characters. It says
  hello to Guardian every ten minutes even with stepping aside off.
- Guardian remembers when the extension last talked to it, across restarts, and offers "Add the
  Chrome extension" only when it has not heard from it in two weeks.
- **Unknown is not zero.** The disk census has one time budget, and a timed-out `du` is not
  followed by a walk. A row with a path that answered an error, or a `du` that could not read
  everything, is marked incomplete and left out of comparisons, so a folder that was unreadable
  for a day no longer shows as gigabytes freed and then grown. Freed space counts only what was
  really removed.
- The daily tidy-up treats unknown free space as unknown (not as a full disk), and asks again
  which apps are open just before clearing their caches.
- An unreadable ledger, permission probe or scanned folder, a damaged ledger line or an
  unreadable settings file no longer stop the helper. Events that cannot be written to a full
  disk are held and written later.
- **Updates:** the earlier kept version is replaced only once the new copy is complete; if the
  replaced app cannot be moved, it stays next to the app and the menu offers it. **Go back**
  copies the kept version first and only then moves the current one to the Trash.
- **Menu clicks** carry an id the helper sends back with its answer. A click that could not be
  handed over, or that the helper never picks up, ends the dialog's wait with a plain message
  instead of "Copying..." for good.
- **Install test** fails when the app or helper is not running, needs a fresh heartbeat, no
  longer hands the updater a download link, and requires a kept previous version.
- **Dashboard password:** a `DASHBOARD_PASSWORD` repository secret now becomes an encrypted
  Worker secret on deploy, instead of a hash in the public settings file.
- docs/CHROME_WEB_STORE.md: the listing, single purpose, why each permission, privacy answers
  and the package to upload.

## 1.4.6 (2026-12-13): moves take exactly what you approved, and nothing they cannot bring back

From Codex's second review (log 5179), checked against the code:

- **Move all** no longer takes the selected row along with the unused work folders (it could
  take a folder changed today, or a file). Each row is identified by its full path, so two
  folders with the same name under two roots are never confused.
- The approved list in **Move old work folders** is what moves: the background run no longer
  re-scans and adds folders that became eligible after you answered, or picks another drive.
- Big folders in Downloads now really move when picked. Before, the archive's own rules refused
  them, so the dialog offered them every day and nothing happened. Old Codex threads are no longer
  listed: they are sessions, which Guardian never removes.
- Anything that holds Mac-only data the archive cannot carry (a resource fork, or extended
  attributes other than download and Finder notes) stays on the Mac, and the dialog says which file.
- Before removing the original, Guardian steps it aside and checks it once more: an app that
  saved into it at the last moment is caught, the original is put back and the copy discarded.
- A move that copied but could not remove everything is reported as partial, with where the
  copy is and what is left, and the item stays listed. One item's error no longer hides how
  the others went.
- Uninstall keeps the record of what is on which drive when it cannot be read, instead of
  treating it as empty.
- A public release must be signed and notarized and use a new version number.
- The daily offer remembers what it last showed across restarts.

## 1.4.5 (2026-12-13): Free up disk space moves files too

- **Move it to the drive** now works for a file as well as a folder: the same checked copy (one
  .tar with a recorded checksum, read back and compared byte for byte before the file is removed),
  brought back with `guardian.py archive --restore NAME`. A file moves only when picked on its own
  (never by "Move all"), and stays if it changed in the last hour, is an unfinished download, or
  the drive lacks room; the dialog says which.

## 1.4.4 (2026-12-12): Free up disk space says how it went

- After **Move it to the drive**, the dialog now ends with the outcome under its buttons (moved,
  or why the folder stayed) instead of saying "Copying..." until it was closed. A moved folder
  leaves the list; one that stayed says why next to its name.
- Picking a file and clicking Move now says that Guardian only moves folders, and to use
  Show it in Finder.
- The once-a-day offer is not shown again when its list is the same as last time (it comes back
  after a week, or as soon as something new is worth moving).
- One unreadable folder ("Input/output error") no longer stops the disk measurement, the daily
  tidy-up of caches and old logs, and the disk ledger. On the first real Mac all three had failed
  for two days. Errors on the status page now say where in Guardian they happened.
- The status page lists what Free up disk space moved or kept in the last three days.

## 1.4.3 (2026-12-10): adding the Chrome extension from the menu

- **Add the Chrome extension…** appears under This Mac's Guardian when Chrome is installed and
  the extension has not been heard from in ten minutes. One click opens Chrome's Extensions
  page, shows the extension's folder in Finder, puts its location on the clipboard, and opens a
  window with the three steps. The window is its own process, so it never holds up Guardian's
  other jobs. Downloaded copies had no documented way to add the extension before.
- The uninstall confirmation and the tester guide say to remove the extension from Chrome too.

## 1.4.2 (2026-12-10): found by installing the download on clean Macs

- **Apple's tools.** A Mac whose Xcode has another name (Xcode-beta, Xcode_16.4) was told to
  install Apple's Command Line Tools although they work. Guardian now asks macOS which
  developer folder is selected.
- **Update check.** When GitHub's API refuses (it allows 60 requests an hour per internet
  address without an account, which a shared address can use up), the check reads the public
  release page instead.
- **Install test.** A workflow downloads the published Guardian.dmg on clean Apple silicon and
  Intel Macs, checks Apple accepts it, sets it up, sends feedback, uninstalls from the menu, and
  separately updates from an older release.

## 1.4.1 (2026-12-10): beta readiness

From three independent reviews before the first outside testers.

- **Data safety.** The Trash is emptied only a month after an item went in (its modified date
  used to decide, so something old trashed today could go at once). Clearing old logs never
  touches Guardian's own folder, which holds the list of folders moved to a drive. "Move all"
  only takes folders shown to be unused; a big folder that may be in use moves only when picked.
- **No surprise choices.** No dialog chooses on Return while you are typing: the share
  question defaults to Not now and waits for a pause, and Return no longer means Move.
- **Privacy.** The summary sends app names, issue kinds and error kinds, never error messages,
  issue titles or helper arguments (they could hold file and drive names). Downloaded copies
  never hand the diary to an AI account unasked. PRIVACY.md says what feedback carries.
- **Downloaded copies.** Turn Guardian off and Uninstall Guardian in the menu; refuses to set
  up from the disk image; explains a missing Command Line Tools install; notifications come
  from Guardian instead of Script Editor; folder access is a tip, not a warning; in-place
  updates need both apps signed by the same developer team.
- **Clearer while working.** A clicked row says "working…" until it is done, and the update
  row says "Updating Guardian…" instead of offering a second update.
- **For testers.** docs/TESTERS.md; the menu shows a short Mac code that matches the beta
  dashboard; the welcome question names the Trash.
- **Beta server.** Text posted where a number belongs can never become markup on the
  dashboard; admin pages forbid scripts outright; it keeps only the fields Guardian sends.
- **From Codex's review.** Restoring a moved folder checks the drive's copy against the
  checksum taken when it was moved. Uninstall keeps a dated, checked copy of the list of moved
  folders. Setup says so when macOS refuses to start the helper and offers "Finish setting up".
  An update keeps the previous version, and "Go back to the previous version…" appears if the
  new one will not start. A refresh leaves caches alone if you reopened the app meanwhile, and
  says so if the app does not come back. Helpers whose folder is unknown are left alone while
  a thread is in use. The welcome question starts on "Only tell me". Refresh settings added by
  path are sent only as "other".

## 1.4.0 (2026-12-09)

- **Beta feedback.** *Send feedback…* under This Mac's Guardian: a note, an optional reply
  address, a look at exactly what will be sent, then Send. Goes to Guardian's own server
  (`server/`, a Cloudflare Worker with a dashboard at `/admin`).
- **Opt-in daily health summary.** Asked once, an hour after the helper starts; a tick in the
  same menu turns it on or off. Anonymous: a random id, the Mac model, the day's numbers and the
  biggest apps by name and size; paths and email addresses are removed. docs/PRIVACY.md lists
  every field.
- **One-click updates for the downloaded app.** *Update Guardian* now downloads the new release,
  checks Apple's notarization, the developer team and the version, swaps the app and restarts
  it. Anything doubtful leaves the old app and opens the download page as before.
- **Refreshes on small Macs.** The size from which ChatGPT or Claude is worth refreshing is now
  at most 35% of the Mac's memory (never below 2.5 GB): 2.8 GB on an 8 GB Mac. The Air spent 67%
  of a day under memory pressure with ChatGPT at 2.8-3.8 GB while the floor was 6 GB, and
  Guardian did nothing all day. The status page also says why each app was last not refreshed.
- The status page lists the biggest places on the disk right now ("Disk now"), each catch-all
  row with its biggest folders. 1.3.1 only named a folder when it grew between two snapshots,
  so the Air at 13.9 GB free (floor 20) still could not say where its space had gone.

## 1.3.1 (2026-12-07)

- The disk report names the folder. The first real Mac lost 22.7 GB to "Other Application
  Support" in one afternoon and nothing could say whose folder it was. The two rows that mean
  "every other app's data" (Other Application Support, App containers) now record their biggest
  folders with each snapshot; the report and the fast-drop notification say which folder grew,
  or, on the first snapshot after this update, which are biggest now.
- `menubar/signing-setup.sh`: a guided, one-time signing setup for the owner. It makes the
  certificate request, checks the downloaded Developer ID certificate against it, bundles the
  signing file, and puts each of the five GitHub secrets on the clipboard in turn; it uses nothing
  in the keychain and deletes its working folder. Tested on each build machine end to end.
- The status page no longer prints "last asked Nones before" when the Chrome extension has not
  checked in since the helper started.

## 1.3.0 (2026-12-07)

- A Guardian you download and double-click. `Guardian.dmg` holds the app for Apple silicon and
  Intel with its helper inside; on first launch it asks one question, copies the helper to
  `~/Library/Application Support/Guardian`, installs it and starts at login. A newer app
  replaces the helper by itself. An app install learns of updates from GitHub's releases.
- Built and tested on real Macs for every change (GitHub Actions: macOS 15 on Apple silicon
  and Intel, and the newest macOS): the Python tests, the extension checks under jsc, the
  Swift build, and a full install from the disk image on the build machine.
- Release pipeline: signs with a Developer ID and notarizes when the repository has the
  secrets (docs/SIGNING.md); publishes the disk image as a release.

## 1.2.0 (2026-12-07)

- Fixed: the first monthly rollover of a long-lived diary put the current month's lines
  into last month's archive, and a day's report then missed them (the first real Mac's page:
  6 samples of a day that had 1,300, "last start: none"). Lines are now split by their own
  month, and archives are also chosen by file date, which repairs a Mac already rolled over.
- Without Terminal: "This Mac's Guardian" in the menu (check for updates, status page on/off,
  connect Claude and ChatGPT, check-up). The helper lists these entries and the app draws
  them, so later additions need no new app build.
- A pointer to Guardian in the Applications folder; opening it twice gives one shield.
- An update builds the new shield before touching the running one; a failed build leaves it.
- A second copy into a cloud folder is offered only when it leaves the Mac above its disk floor.
- CI workflow for real Macs (tests, app build on macOS 13 and 14); runs once GitHub Actions
  is enabled for the repository.

## 1.1.0 (2026-12-07)

- A click under "Needs a look" does the thing. Folder access, agent threads, the archive
  offer and the second copy no longer open a page of text: each opens a window whose buttons
  act (open the Full Disk Access row, show the program to drag, check again and restart the
  helper if needed; trim or start a fresh thread; "Move them to <drive>"; pick a drive or a
  cloud folder and copy). A second copy can go to Dropbox or iCloud Drive when the copy leaves
  10 GB free. Tests prove no issue's click writes a text page.
- `mirror on`: each Mac keeps a status page about itself in Dropbox (`Guardian Status/<Mac>.md`,
  hourly; seven-day table, last report, daily check-up), so every Mac's Guardian can be
  checked from anywhere, including by an assistant that cannot reach the Mac.
- No change to the menu bar app's Swift code: the new windows use the dialog it already draws.

## 1.0.0 (2026-12-01)

The close-out release. Everything below ran on two Macs for two weeks first.

- A lever on Claude: Claude joins the refresh list with a 4 GB floor and its own idle
  signals; an idle Cowork virtual machine (over 2 GB, agent idle 6 hours) makes a refresh due
  on its own; the dialog names the machine; one Basic-mode switch sets Claude and ChatGPT to
  refresh by themselves or to ask.
- "Free up disk space": the review tier made clickable. The biggest items in Downloads,
  Documents, Desktop, old Codex thread months and unused work folders, in one picker; a
  folder moves to the drive as a checked archive, a file is shown in Finder; offered by
  itself once a day below the disk floor while the owner is at the keyboard.
- "A second copy of your archives" picks the drive and copies on one click instead of
  opening instructions.
- Guardian as an MCP tool server (`guardian_mcp.py`): `mcp install` registers it with Claude
  Desktop, Claude Code and the Codex CLI. Reads everything; acts only through the running
  helper; settings and bounded tuning only.
- Samples land on a fixed beat (one interval after each cycle starts) instead of drifting
  by the length of the cycle.
- A Mac with no AI command skips the daily diagnosis quietly, once a day in the diary,
  instead of failing it every day.

- `guardian.py update` fetches the newest version, fast-forwards, runs the three test files
  on this Mac, rebuilds the menu bar app and reinstalls the helper (which also repairs the
  Python path after an Apple tools update). `update --check` only looks. The helper checks
  once a day and the shield shows "Update Guardian (N new changes)" when there is something;
  nothing is pulled until that is clicked.
- The diary rolls over monthly (`events-YYYY-MM.jsonl`, `samples-YYYY-MM.tsv`), early at
  64 MB, and keeps six months. Reports read across the seam.
- Sleep and wake: a gap of more than three sampling intervals restarts the hot/idle clocks and
  the swap/disk histories, so a process that was busy when the lid closed is not reniced on
  the first sample after waking and no false fast-drop alert follows.
- Notifications are shown by the menu bar app under Guardian's own name and icon when it is
  running; the helper falls back to the old way (osascript, "Script Editor") within twenty
  seconds if the app does not take them.
- Basic and advanced mode. The shield opens in Basic: the headline, what needs a look, the
  three biggest users of memory, the one-click fixes, pause, the report and the check-up, and
  settings for mode and notifications. "Show advanced settings and tools" adds refresh
  consent per app, auto-trim, archive offers, threads, fresh-thread hand-off, the AI
  diagnosis and the log folder.
- Signing and notarization in `menubar/build.sh` via `GUARDIAN_SIGN_IDENTITY` and
  `GUARDIAN_NOTARY_PROFILE`; ad hoc signing stays the default.
- `install.sh`: a one-line install for a fresh Mac.
- Chrome extension 0.4.0: parking survives a plain bookmark named "Guardian Parked"; the
  popup never sticks on "Tidying"; a tab with unsaved form text is left alone; an emptied
  never-touch list falls back to the standard one.
- `--version`, and `doctor` says whether a newer version is published.

## 2026-11-23 (branch tip fc7d36f, 91da01c, 3d2a1de, d1adb8e)

- Ready for an older second Mac: the menu bar app builds for the Mac it is built on (floor
  10.15; row pictures and section headers degrade on macOS 11 and 12); the helper names the
  Mac by its Sharing name; directions for pre-13 System Preferences.
- What the second Mac taught; examples no longer name the owner.
- License: PolyForm Noncommercial 1.0.0 for personal use, a commercial license from
  TheaterThink LLC for business use.
- Moved to its own repository.

## 2026-11-17 (0b2d513, 9f56c66)

- A refresh waiting for a quiet moment that never comes asks (keep waiting / refresh now /
  stop waiting) instead of lapsing; lapses by itself only after 12 hours.
- An app's virtual machine (Claude's Cowork VM) is counted under the app.
- Tests run in a throwaway folder and cannot reach the real diary or settings.
- The report counts refreshes and trims as things Guardian did.

## 2026-11-11 to 2026-11-13

- Measure the lag itself (swap-in and decompression rates), say who has the RAM, and let
  Chrome step aside; lag levels recalibrated on real readings; steadier shield; honest disk
  alert (swap files no longer read as "disk space fell").
- Name who is behind a slow spell; sharper early warning; fresh-thread hand-off; the
  extension says its version and updates itself; the diary names its columns.
- Offer a refresh in the calm after a slow spell.
- Pages opened from the menu come to the front (shown by the app, not the background helper).
- The fresh-thread helper is a dialog; the hand-off note is written by ChatGPT's own engine,
  Claude as the alternative; a fresh thread in one click.
- A signed-out AI does not stop the daily diagnosis.

## 2026-11-10 (first real Mac)

- Memory measured as physical footprint via libproc (`ps` RSS read 5 to 13 times low under
  pressure on an 8 GB Mac with 9 GB of swap).
- Classes fixed on real output: Chrome's "Aperitif Renderer" helpers, Claude Code's native
  bundle, the ChatGPT app's embedded Codex workers, Apple silicon `pmset` output, Python.app
  behind `/usr/bin/python3`, Electron renderers folding into their app, crashpad handlers.
- Disk census locations as they exist on a real Mac (Codex `thread_history` SQLite, Codex and
  Claude desktop caches, Cowork VM bundle named in the report tier).
- The disk census runs on a worker thread; sampling never waits on `du`.
- A failed diagnosis is not a diagnosis (retry, fallback engine, one real diagnosis a day).
- Refresh a bloated AI app while it is idle, with consent; disk ledger, fast-drop alert,
  caches cleared when an app quits with little disk free.
- Offer to move unused work folders to an external drive, checked copy by copy; warn while an
  archive has only one home and offer a second copy.
- A folder macOS refuses to show is unknown, not empty; the helper is started as the real
  Python program so Full Disk Access applies to it.
- A shield in the menu bar, quieter alerts (critical by default), extension fixes.
- Trim idle helpers, flag heavy threads, warn before a slow spell; trim on its own when memory
  fills up fast (a switch, off by default).

## 2026-11-10 (before any Mac)

- 0.1: the watchdog: kernel memory-pressure level, process classes, tiered actions
  (observe / nudge / act), diary, `ask` to Claude Code or Codex.
- 0.2: the disk layer (`scratch.py`), the Chrome extension (sleep and park), AI-app
  awareness (desktop apps, MCP server children, orphans), PLAN.md.
- 0.3: autopilot (act mode + daily hygiene + bounded self-tuning + undo + live config reload).
- 0.4: macOS desk-review fixes before the first real run; `mac-first-run.sh`.
