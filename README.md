# Laptop Guardian

A small watchdog that lives on a Mac which runs AI agents (Claude Code, Codex, Cowork)
and a lot of Chrome, and keeps it from grinding to a halt. One Python file, no
dependencies, runs as you, never as root.

It does three things the usual "memory cleaner" apps don't:

1. **Watches the right signal.** Free RAM on a Mac is supposed to be near zero. The real
   freeze signal is the kernel's own memory-pressure level plus growing swap and
   compressor use. Guardian reads that directly (`kern.memorystatus_vm_pressure_level`),
   the same signal behind Activity Monitor's pressure graph. It stays silent at green.
2. **Knows who started what.** Every process you own is classified: your Chrome, a
   Chrome that an agent launched (Playwright, headless, temp profile), a Chrome you opened
   with remote debugging for Codex, a Claude/Codex CLI session, a local model worker, a dev
   server, a GUI app. Chrome's forty helper processes fold into one line. That is what lets
   it act on an abandoned automation browser while never touching the Chrome you are
   typing in.
3. **Learns your machine.** It keeps a diary (one line about every 30 s, every decision with its
   reason). `guardian ask` hands that diary to Claude Code or Codex and gets back a plain
   English diagnosis, a one-time to-do list, and a config change you review before it is
   applied. It does this when you ask (the menu, or `guardian ask`). It can also do it on its
   own after a bad day (three pressure episodes) if you set `ai.auto` to true; that is off by
   default, because on a small Mac every day is a bad day and it became a run in your AI app
   every day.

**Testing it?** Start with [docs/TESTERS.md](docs/TESTERS.md): installing, what it does to
your Mac, how to pause or remove it, and how to send feedback. The rest of this page is for
people who want the details.

**Status:** 1.4, in a small beta. A signed, notarized download is on the
[release page](https://github.com/jpenzell/laptop-guardian/releases/latest). Running on two Macs since 2026-11-10 (an 8 GB Apple silicon Air on
macOS 27) and 2026-11-23 (an 8 GB Intel Mac on macOS 12.7). What the real Macs taught, and
every change since, is in [CHANGELOG.md](CHANGELOG.md).

| part | what | tests |
|---|---|---|
| `guardian.py` | the watchdog: memory pressure, process classes, tiered actions, diary, `ask`, `update`, `mcp` | 132 tests (policy + macOS parsers on output recorded from a real Mac); they run in a throwaway folder and cannot write to the real diary or settings |
| `menubar/` | the shield in the menu bar: what is going on, one-click fixes, a few settings | built and run on a real Mac (macOS 27, Apple silicon); the click path is covered by the guardian tests. It is built for the Mac it is built on, back to macOS 10.15; also built and run on macOS 12.7.6 on an Intel Mac with Swift 5.7 (2026-11-23); macOS 10.15 and 11 are checked against their rules from a newer Mac only |
| `scratch.py` | the disk side: census of app data folders in tiers, safe reclaim, swap-ceiling check | 17 tests |
| `archive.py` | old work folders move to an external drive: copy, read the copy back, compare, then remove | 20 tests, plus a real move of 5 GB to a USB drive |
| `slowdown.py` | slow moments during AI work: the mark, the trigger, the ten-minute follow-up, the hold-back, and the trial's arithmetic | 32 tests on made-up readings; the wiring is in the guardian tests |
| `guardian_mcp.py` | Guardian as an MCP tool server for Claude Desktop, Claude Code and Codex | driven over stdio by `test_mcp.py` |
| `chrome-extension/` | tabs you are done with go to sleep; if you turn it on, tabs untouched for days get parked as bookmarks | 64 logic checks that run on any Mac, plus 1 end-to-end run in real Chromium |

The menu bar app opens in a Basic mode (what a non-technical owner needs) and has an
Advanced mode behind one switch in its Settings. [PLAN.md](PLAN.md) holds the design and what
a professional release still needs.

## Install (two minutes)

**Download:** get `Guardian.dmg` from the [latest release](https://github.com/jpenzell/laptop-guardian/releases/latest),
open it, drag Guardian into Applications, open Guardian. It asks one question (fix safe
things on its own, or only tell you), sets up its helper and puts a shield in the menu bar.
No Terminal. It needs Apple's Command Line Tools for the helper's Python; if they are
missing, macOS offers to install them, and you open Guardian again afterwards. To update,
the shield says when a newer Guardian is out, and one click installs it. Releases are signed with a Developer ID and notarized by Apple, so
macOS opens them without a warning. *Send feedback…* under This Mac's Guardian reaches its maker;
an anonymous daily health summary is sent only if you say yes ([what is sent](docs/PRIVACY.md)).

**Or from the source,** one line, on a Mac (this is the way to follow day-to-day changes and
to change the code):

```bash
curl -fsSL https://raw.githubusercontent.com/jpenzell/laptop-guardian/main/install.sh | bash
```

It installs Apple's Command Line Tools if they are missing (then asks you to run it again),
clones the repository to `~/laptop-guardian`, runs the tests, installs the helper and the menu
bar shield, switches autopilot on and sends a test notification. Add `-s -- --no-autopilot`
to only be told about problems. Or by hand:

```bash
git clone https://github.com/jpenzell/laptop-guardian.git ~/laptop-guardian
cd ~/laptop-guardian
python3 test_guardian.py && python3 test_scratch.py && python3 test_archive.py && python3 test_slowdown.py && python3 test_mcp.py   # should say OK five times
python3 guardian.py menu install       # the shield in the menu bar (builds a small app; needs Apple's Command Line Tools)
python3 guardian.py scratch       # what is filling the disk
python3 guardian.py status        # what it sees right now
python3 guardian.py install       # launchd agent: starts at login, restarts if it dies
python3 guardian.py test-notify   # grant notification permission the first time
```

macOS ships `python3` with the Xcode Command Line Tools (`xcode-select --install` if
`python3` is missing). Nothing else is needed.

Or run it all in one go, read-only, with the output saved for review:

```bash
bash mac-first-run.sh            # tests, doctor, status, dry-run watch, simulate, scratch, chrome
bash mac-first-run.sh --install  # same, then autopilot on + notification + agent checks
```

Do this on each Mac. Logs and config are per machine and carry the hostname, so the
two diaries never get confused.

## Autopilot: always running, optimizing on its own

```bash
python3 guardian.py autopilot on
```

That is the one switch for "keep my Mac running smoothly". It installs the login agent if
needed, turns on act mode, and adds two things nudge/act alone do not do:

- **Daily hygiene.** Once a day (4 am by default, and once about ten minutes after a fresh
  start) it clears old logs and Trash, and clears rebuildable caches when they add up to
  more than 5 GB or the disk has less free space than twice your RAM. Caches of an app
  that is running are left alone until it quits.
- **Bounded self-tuning.** When a diagnosis runs in autopilot, numeric thresholds it suggests
  (cooldowns, idle times, memory limits) are applied on the spot, each within a fixed range.
  The disk floor is not one of them: a diagnosis once raised it to 40 GB on a Mac with 13 GB
  free, so it is yours to set, and a floor a diagnosis had set is put back when the helper
  starts. The automatic diagnosis after a bad day is off unless `ai.auto` is true. Anything else it
  suggests, such as a kill switch or a mode change, waits in `suggested-config.json` for
  you. Every change is logged and `guardian.py config --undo` reverts the last one.

The running agent reloads its config within a minute of any change, so `autopilot on`,
`autopilot off`, `config --set` and self-tuning all take effect without a restart.

```
$ python3 guardian.py autopilot status
autopilot: ON   mode=act   agent loaded: True   paused: False
  last hygiene: 2026-11-11T04:00:31 freed 2.3GB
  last self-tuning: never
  Last 24h: 1 pressure episodes, under pressure 4% of the time, 3 actions. Usual suspects: Google Chrome, agent:codex.
```

## Talk to it from Claude or ChatGPT (MCP)

```bash
python3 guardian.py mcp install        # Claude Desktop, Claude Code and the Codex CLI, in one go
python3 guardian.py mcp status
```

Guardian is also an MCP tool server (`guardian_mcp.py`, standard library only). Once
registered, any conversation in those apps can call it: "ask Guardian why this Mac is slow",
"show Guardian's report for yesterday", "have Guardian refresh ChatGPT at the next quiet
moment". The tools:

| tool | what |
|---|---|
| `guardian_status`, `guardian_report`, `guardian_diary`, `guardian_doctor`, `guardian_disk`, `guardian_config`, `guardian_update_check` | read everything Guardian knows |
| `guardian_refresh`, `guardian_trim`, `guardian_pause`, `guardian_resume` | act, through the running helper and its safeguards (an app is never refreshed while its agent works) |
| `guardian_set` | the settings the menu bar app can change: mode, notifications, refresh consent, auto-trim, archive offers |
| `guardian_tune` | threshold changes; applied only inside Guardian's own ranges, the rest saved for you to review; `config --undo` reverts |

What it cannot do from a conversation: change the code, the kill classes or the protect
list. Improvement to the program itself goes the normal way: a Claude Code or Codex session
reads the diary through these tools, changes the code, runs the tests, and `update`
installs it.

## Without Terminal

After the first install, nothing needs Terminal. The shield's menu has a "This Mac's
Guardian" entry with: Check for updates (and "Update Guardian" appears at the top when there
is one), Keep a status page in Dropbox, Connect Claude and ChatGPT to Guardian, and Run a
check-up. If the shield is ever gone, open Guardian from the Applications folder (a pointer
is put there; the app itself lives in your home folder's Applications). Opening it twice
does not give two shields. If its helper is not running, the menu says so and has "Start it".

Updating never takes the shield away: the new one is built first, and if that fails the one
you have stays and the update says so.

The downloaded app needs no Terminal at all. Releases are signed with an Apple Developer ID
and notarized, so macOS opens them without complaint; [docs/SIGNING.md](docs/SIGNING.md) has
how the signing is set up.

## How is it doing? (the status page)

```bash
python3 guardian.py mirror on      # once per Mac
```

Each Mac then keeps one small page about itself in your Dropbox, `Guardian Status/<Mac>.md`,
rewritten every hour: version, mode, what the helper last saw, a seven-day table (how often
memory was tight, slow spells, refreshes, trims, disk freed, notifications, restarts,
errors), the last day's report and, once a day, the full check-up. Open it from any device,
or point an assistant at it: that is how a session that cannot reach your Macs can still say
how every Guardian is running. It is written only, never read back, and holds app names, sizes
and counts, not file names or conversation text. `mirror now` rewrites it at once; `mirror
on --folder PATH` uses another synced folder; `mirror off` stops.

## A click does the thing

Everything under "Needs a look" either acts on the click or opens a window whose buttons act.
None of them ends in a page of instructions:

| it says | the click |
|---|---|
| an app has grown / the Mac is slow | refreshes or trims, after one confirmation |
| only N GB of disk is free | "Free up disk space": pick an item, move it to the drive |
| old work folders can move to a drive | the plan in a window with "Move them to <drive>" |
| archived folders exist on one drive only | a picker of other drives and cloud folders, then copy and check |
| Guardian is not allowed to read your folders | buttons that open the Full Disk Access row, show the program to drag in Finder, and check again (restarting the helper if macOS needs that) |
| agent threads are heavy or many | the list with "Trim idle helpers" and "Start a fresh thread" |

Two things stay reports because they are reports: "Today's report" and "Run a check-up".
One thing no program may do for you on a Mac: grant Full Disk Access, or press Chrome's
"Load unpacked". For those the click takes you to the exact spot.

## Keeping it up to date

```bash
python3 guardian.py update --check   # is a newer version published?
python3 guardian.py update           # fetch it, run the tests on this Mac, rebuild the shield, restart the helper
python3 guardian.py --version        # guardian 1.0.0 (abc1234, 2026-11-27)
```

The helper looks once a day (a quiet `git fetch`; nothing is pulled) and, when something is
published, the shield shows "Update Guardian (N new changes)". That click does the same as
`update`, except that the helper restarts itself rather than reinstalling the agent. If a
test fails on your Mac after pulling, `update` goes back to the version you had and says so.
Local edits in the repository folder stop an update; `update --force` sets them aside with
`git stash` first. Running `update` from Terminal also rewrites the agent's launchd file, which
is the fix after an Apple tools update moves Python.

## Basic and advanced

The shield opens in Basic mode: the headline, what needs a look, the three biggest users of
memory, the one-click fixes (trim, refresh, close duplicate tabs, clear caches), pause, the
report and the check-up, and settings for mode and notifications. Settings has one more
line, "Show advanced settings and tools", which adds: refresh consent per app, automatic
trimming, archive offers and the archive button, agent threads and their size, the
fresh-thread hand-off, the AI diagnosis, and the log folder. The same switch is
`menu.advanced` in the config.

## Claude, the Cowork machine, and the lever Guardian did not have

Two weeks on an 8 GB Mac showed Claude as the largest holder most days, 5 to 7 GB, of which
2.8 GB was Cowork's virtual machine, which stays resident for days and is released only
when Claude quits. Guardian could refresh ChatGPT but had no lever on Claude. Now:

- Claude is on the refresh list (`refresh.apps.Claude`, "ask" by default), with its own
  floor (`refresh.min_gb_apps.Claude`, 4 GB) and its own idle signal (Claude Code transcripts
  and Cowork session files).
- An idle virtual machine is a reason of its own: when it holds more than `refresh.vm_idle_gb`
  (2 GB) and Claude's agent has been idle for `refresh.vm_idle_hours` (6), a refresh is due
  even if memory is calm right now. The dialog says how much of the app is the machine.
- The Basic settings have one switch for it: "Refresh it by itself while I am away" sets
  Claude and ChatGPT to auto; "Ask me first" sets both back to ask. Autopilot (act mode) is
  required for auto to act unasked.

## Free up disk space: one click

The disk census measures Downloads, old Codex threads and work folders but never touched
them. Now the shield has "Free up disk space": the biggest of those, one picker, and the
buttons "Move it to <drive>" (a checked, restorable archive, for a folder or a file), "Move all
unused folders" and "Show it in Finder". A file or a folder outside the work folders moves only
when picked on its own, and stays if it changed in the last hour, is an unfinished download, or
holds Mac-only data (a resource fork) the archive cannot carry. The dialog ends with what happened.
Below the disk floor it opens by itself once a day while you are at the keyboard, unless the
list is the same as last time. `guardian.py disk --free` prints the same list. Bring anything
back with `guardian.py archive --restore NAME`.
"A second copy of your archives" is a picker too: choose the second drive, click, done.

## The shield in the menu bar

```bash
python3 guardian.py menu install     # build it, put it in ~/Applications, start it now and at login
python3 guardian.py menu status
python3 guardian.py menu uninstall   # the helper keeps running
```

One click on the shield shows what is going on and what you can do about it right now.

- **The icon.** A plain shield means nothing needs you. An amber dot means there is a
  problem with a fix, or a good moment to act (for example, ChatGPT has grown and its agent
  is idle). A filled shield with a red dot means memory is critically low. Two bars mean
  paused; a dashed shield means the helper is not running, with a button to start it.
  Memory being merely tight puts no dot there: on a small Mac it always is.
- **Needs a look.** Each entry says what is wrong and carries the one button that helps.
- **Using the most memory.** The five biggest apps, in GB as Activity Monitor counts them.
- **Fix it now.** Trim an AI app's idle helpers (interrupts nothing), refresh a bloated AI
  app (it asks first, and warns if its agent was just working), close duplicate Chrome tabs, clear rebuildable caches, move old work folders to
  a drive. These work at any time, not only when guardian would have offered.
- **Pause** for 30 minutes, an hour, three hours or until tomorrow; it resumes on its own.
- **Settings**, the few that matter: how much guardian does on its own, how often it
  notifies, what happens when ChatGPT grows, whether it offers to move old work folders.
  Every change goes through the same history as `config --set`, so `config --undo` works.
- **Today's report, a check-up, an AI diagnosis** open as text.

The app is only a face: about 800 lines of Swift, 16 MB, no permissions. It reads one small
file the helper writes after every sample (`~/Library/Logs/guardian/state.json`) and turns a
click into a request file (`~/.config/guardian/requests/`) that the helper picks up within a
second. So every action is still carried out, and logged, by the one program that has the
permissions. The helper accepts a short fixed list of actions and settings; anything else in
that folder is ignored. Requests older than ten minutes are dropped.

Notifications changed with it. The first real day produced 43 notifications that all said
memory was tight and offered nothing to do. Now a notification means a critical spell or
something you can act on, and the icon carries the steady state. "Whenever memory is
tight" in Settings brings the old behavior back.

## What "slow" really is, and who gets the RAM

macOS reports memory pressure as normal, warn or critical. That number is not what you feel.
The first real Mac, under heavy use, was swapping in 160 to 190 MB and decompressing 650 to
1,400 MB every second, with its processor spending more than a core on the shuffling, while
macOS said "level 2, 26% free". Its apps wanted 16.5 GB between them and 2.9 GB of that was
in RAM. The app in front had 11% of its memory in RAM; a browser in the background, with
five tabs still working, held more.

- **The lag meter.** Guardian reads how much memory is moved between RAM, the compressor and
  the disk per second (from `vm_stat`, every sample) and uses that as its definition of
  trouble: `slow` from 40 MB/s swapped in or 900 MB/s decompressed, `severe` from 100 or
  1,400, measured over about a minute. Those bars come from the first hour of readings: with
  lower ones the level was slow or worse 97% of the time, which tells you nothing; these gave
  46% fine, 25% slow, 28% very slow. Reading back from disk is what you feel, so it leads. The
  level rises at once and comes down only after two calmer readings in a row.
  Severe counts as critical everywhere: the shield, the notification, the automatic trim.
  The rates go into `samples.tsv` as two extra columns, and the thresholds are among the
  settings a diagnosis may tune.
- **Why, in plain words.** The menu's first entry says how much is being read back from disk,
  how much of the app in front is actually in RAM, and which background app is holding the
  most. `doctor` prints the live rate.
- **Who is behind it.** The biggest app is not always the one making the Mac shuffle. Guardian
  reads each process's page-fault counter (how often it reached for memory that was not in
  RAM; `proc_pidinfo`, under a millisecond for 500 processes) and adds the growth up per app.
  Checked against the kernel's own totals on the first real Mac: all processes together
  faulted about 10,000 times a second while 7,000 pages a second were unsqueezed. When one
  app is behind a third or more of it, the menu names it and says whether it is in front or
  in the background. The top three shares go into `samples.tsv` (`busiest`) and into each
  `lag` line of the diary, which is the evidence for deciding whether pausing background
  apps during a slow spell would help. Faults also count freshly allocated memory, so an app
  that is busy allocating shows up too; that is also pressure, but it is not the same thing.
- **Chrome steps aside.** The helper serves one read-only line of status on this Mac only
  (`http://127.0.0.1:47613/status`: `{"lag": "none" | "slow" | "severe"}`; no names, nothing
  private). The extension asks once a minute. When the Mac is struggling and no Chrome window
  is in front, it puts background tabs idle for five minutes to sleep at once, at most every
  five minutes, and parks nothing. It is more careful here than in its normal sweep: besides
  the active, pinned, private, sound-playing and never-touch tabs it also leaves any tab in a
  tab group (you or an agent put it there, and an agent may be working in it) and any tab
  still loading. After stepping aside it tells the helper how many tabs it slept, so the
  diary shows it (`"kind": "chrome", "stepped_aside": N`). If the helper is not running the
  extension behaves exactly as before. It can be switched off on the extension's settings page, or with `chrome.step_aside` in the config.

## Slow moments during AI work

When the Mac stalls while you are in ChatGPT, Claude or Codex, click the shield and **It felt
slow just now**. Guardian marks the moment and says what this Mac was doing in the minute
before: struggling (and with what), calm, or not measured. A calm Mac cannot say why an AI
reply was slow; that can be the network or the service.

**Relief** is off unless you turn it on (This Mac's Guardian → "Ease the Mac around my AI
work", or `relief.enabled`). With it on, heavy disk scans wait for a quiet moment, and when it
is slow during AI work Guardian may offer to put up to five unused Chrome tabs to sleep. The
extension decides which, under stricter rules than anywhere else: never the tab in front, a
draft, a call, an AI conversation, or a tab it knows nothing about. Every action Guardian
takes is followed for ten minutes, the menu asks whether it helped, and what does not help is
held back.

`guardian trial start` compares eight days with and without relief on the same Mac; see
[docs/TRIAL.md](docs/TRIAL.md) for what is measured and how the verdict is reached.

## Getting ahead of a bad spell

A refresh is relief, not prevention. On the first real Mac, ChatGPT was back at 10 GB half
an hour after being refreshed to 2.3 GB: that is what five Codex threads cost. Three things
came out of measuring where that memory sits.

```bash
python3 guardian.py trim            # dry run: idle helper programs that could close
python3 guardian.py trim --yes
python3 guardian.py threads         # agent threads written recently, with the size of their histories
```

- **Trim idle helpers.** Codex starts three tool servers and a few scripting helpers for
  every thread it opens. Ninety minutes after a relaunch, 62 of 80 had used no processor
  time at all and held 1.2 GB. Trim asks only those to stop: helpers of a listed app, over
  an hour old, idle for half an hour, with no children and not part of a running session.
  The app, its windows and anything working are untouched, and nothing is force-killed.
  Tested by closing two: Codex did not restart them and carried on. Then the first full trim
  on the real app closed 61 helpers (10.7 GB to 9.2 GB) and the owner reported Codex's tools
  still working. How Codex recovers was not observed, because the app was refreshed a few
  minutes later for other reasons; if a tool ever does not respond, a refresh restores it.
  Scripting helpers run in their thread's folder,
  so those of a thread written in the last half hour are spared. The tool servers carry
  nothing that names their thread, so one serving the thread in use can be among those
  closed. For that reason trimming on its own is a switch that starts off ("When memory
  fills up fast: Trim idle helpers on its own" in the menu's Settings). Switched on, and in
  autopilot, guardian trims when the early warning fires, when the Mac is already slow, or
  when memory is critical, at most once every half hour. What it did stays in the menu; a
  banner each time only if notifications are set to "all" (it ran three times the first
  afternoon).
- **Flag heavy threads.** The Codex engine holding a thread with a 1.2 GB history open was
  itself using 1.1 GB. Guardian lists a thread once its history passes 300 MB, says so once
  in a notification, and counts how many threads are in use at the same time.
- **Start fresh from a long thread, in one click.** "Start a fresh thread from a long one" in
  the menu opens a dialog that lists the threads used in the last two days, biggest first.
  *Write the note* has Guardian read the conversation straight from the thread's file (your
  messages and the agent's replies; in a 109 MB thread that is under 1 MB, the rest is tool
  output), has an AI write a hand-off note from it, and shows the note. *Open a new thread
  with it* then opens the ChatGPT app's Codex with the note already in the message box
  (`codex://threads/new?prompt=...&path=...`, the app's own documented link); you read it
  and press Send. No copying, no pasting, and the heavy thread is never woken. What leaves
  the Mac is said in the dialog before the click: the text of that one conversation goes to
  whichever service writes the note. It is cut to 150,000 characters (the first three of
  your messages, then as much of the end as fits), tool output and injected context are
  left out, and the diary records counts only.
  The writer is ChatGPT's own Codex engine by default: it ships inside the ChatGPT app
  (`Contents/Resources/codex-cli/bin/codex`), is signed in whenever the app is, and the
  thread already lives with OpenAI. It is run with no saved session, no user config, a
  read-only sandbox in an empty folder, and the conversation on standard input. *Use Claude
  instead* sends it to the `claude` command-line tool. The first real click, on 2026-11-13,
  failed because Claude was then the only writer and its sign-in had expired; a failure now
  says so in plain words and offers the other writer for the same thread in one click. A
  writer asked for by name is never swapped for the other. *Do it by hand* keeps the old way: the request in a
  box with a *Copy the request* button, to paste into the long thread yourself. Nothing
  reaches the clipboard, Claude or the app until a button is clicked; nothing is deleted.
- **An app's virtual machine is counted under the app.** After a week the biggest line in
  the list was `com.apple.Virtualization.VirtualMachine`, 2.5 to 2.8 GB around the clock,
  filed under "system": the Claude app's machine, which made Claude look like 1.7 GB when it
  held about 5. A machine runs as a system service that launchd starts, so its parent says
  nothing; the files it has open do (its tools inside `/Applications/<App>.app`, its disk in
  that app's Application Support folder). Guardian asks `lsof` once per machine, adds it to
  the app's line, and the menu shows "of which its virtual machine" underneath. It is never
  part of anything Guardian closes or refreshes.
- **A signed-out AI does not stop the diagnosis.** On 2026-11-13 the `claude` tool's sign-in
  expired ("OAuth session expired and could not be refreshed") and the daily diagnosis
  failed twice. When the first AI is not signed in, and only then, the other one this Mac
  has is asked: in practice the Codex engine inside the ChatGPT app, run with no saved
  session, no user config and a read-only sandbox. The `claude` tool is asked the same way:
  no saved session, in an empty folder, so a diagnosis or a hand-off note does not show up
  as a conversation in Claude's history. The diagnosis file says which one wrote it and why. Any other failure stays a failure, and an AI named in `ai.command` is never
  swapped for another.
- **Pages come to the front.** The thread list, the fresh-thread steps, the check-up, the
  report and the diagnosis used to be opened by the helper, a background program, and so
  landed behind whatever was in front: two clicks, two pages in a text editor that was
  already open, nothing seen. The helper now only names the page in the state file, and
  the menu bar app shows it in a window of its own, in front.
- **Chrome says why it left tabs alone.** Seven slow spells in a row ended "0 tabs put to
  sleep", which read as a fault. From 0.3.4 the extension adds counts by reason to what it
  tells Guardian (asleep, in front, in a tab group, never-touch, pinned, playing sound,
  loading, recently used, ready): numbers only, no address or title. The answer that evening
  was 11 of 13 tabs asleep already, one in front and one in a group; what Chrome still held
  was those two tabs, its graphics process and itself. The diary keeps the counts with every
  step-aside report, and the menu's entry about Chrome says them in words.
  `kill -USR1` on the menu bar app also saves a picture of its own dialog and page windows
  to the log folder, so an install can be looked at without a view of the screen.
- **Warn early.** Swap climbing 1 GB within ten minutes came before 19 of that day's 25
  critical spells, usually by 5 to 12 minutes; 9 of its 16 firings were followed by one.
  When it fires, the shield gets its amber dot and the menu offers the gentlest fix first:
  trim if there is something to trim, otherwise a refresh. No notification; the dot is
  enough for a signal that is right a little over half the time.
  A second day sharpened it. Swap also jumps when macOS has just moved a batch of squeezed
  memory to disk, which frees RAM: 4 of that day's 11 warnings came with free memory at
  44 to 52% and none of the four was followed by a slow spell, while 6 of the other 7 were.
  So the warning now needs free memory below 40% (`early.max_free_pct`).
- **One spell, one episode.** macOS flips between "normal" and "warn" every half minute on a
  full Mac, and the diary counted each flip: 46 "episodes" in a day, many 31 seconds long.
  An episode now ends after four calm readings in a row (`episode_end_samples`).
- **The diary names its columns.** Columns were added to `samples.tsv` over time while the
  first line of a file that already existed kept the old names. That line is now brought up to
  date once per run; older rows are left as they are, with fewer fields.

## Disk: what the free space was spent on

Free disk is the ceiling for swap, so on a small Mac it matters as much as memory.

```bash
python3 guardian.py disk                 # free space, trend, where it went, who gets it back
python3 guardian.py disk --snapshot      # measure everything now (about a minute) and compare
python3 guardian.py disk --big           # biggest items in Downloads, Documents, Desktop
python3 guardian.py disk --big --in ~/Documents/Codex
```

- **A ledger.** Every six hours (and on demand) guardian measures every place it knows, with
  no byte counted twice, plus the places outside the home folder: the per-user temp folder,
  swap files, /Applications, Apple's model and update downloads, system logs. `disk` and
  `report` show what changed between snapshots and how much of the change nothing measured
  explains. The first real Mac lost 8 GB in two hours while every home folder guardian
  watched grew 0.1 GB; it was leftover temp folders, which is why the ledger looks there.
- **A fast-drop alert.** When free space falls 3 GB within an hour, guardian measures and
  names what grew. Swap files are left out of that sum: they live on the same disk and
  breathe by gigabytes with memory pressure, and an early version reported that as lost space.
- **Caches cleared at the right moment.** An app's caches cannot be cleared while it runs,
  and AI apps and browsers are always running. In act mode, when one of them quits and less
  than 40 GB is free, its caches are cleared right then.
- **Snapshots are compared only with their equals.** A snapshot taken without Full Disk
  Access cannot see Mail, Messages, Photos or other apps' containers. On the first real Mac
  the helper got that access at midday and the next alert said pictures had grown 14 GB and
  app containers 8 GB; they had only been hidden. Each snapshot now records how much it
  could see, and two that differ are not compared.
- **Yours to decide.** Documents, Downloads, agent session histories and VM images are
  measured and listed, never touched. `disk --big` dates each folder by the newest change
  anywhere inside it, not by the folder's own date. Old work folders can move to an
  external drive: see the next section.

## Archive: old work folders move to an external drive

Caches are the small part. On the first real Mac the biggest thing on the disk was 41 GB of
dated Codex work folders in `~/Documents/Codex`. That is your work, so guardian never
deletes it. What it can do, when you say so, is move the folders nobody is using to an
external drive and bring any of them back on request.

```bash
python3 guardian.py archive                    # dry run: what could move, what stays and why, where to
python3 guardian.py archive --yes              # copy, check each copy, then remove the folders here
python3 guardian.py archive --only 2026-09-17  # just these     --older-than 14    --to "My Passport"
python3 guardian.py archive --root ~/Documents/Codex/2026-09-23/project/work   # look inside one folder
python3 guardian.py archive --list             # what is on a drive now
python3 guardian.py archive --restore 2026-09-17
python3 guardian.py archive --offer off        # stop guardian asking on its own
python3 guardian.py archive --second-copy      # copy archives that have one home to a second drive, checked
python3 guardian.py archive --second-home DIR  # a folder where you keep your own copies; guardian looks there
python3 guardian.py archive --check            # read every reachable copy and compare it with its checksum
```

- **"Unused" is measured, not guessed.** A folder qualifies when no file or folder anywhere
  inside it has changed for 30 days *and* no Codex or Claude Code thread has worked in it in
  that time (guardian reads the working folder from the top of each recent session log; it
  never writes there). Both rules came from the first real Mac. Going by each folder's own
  date, 37 GB looked a month old; a 22 GB folder dated September had build logs from two
  weeks before, and the oldest folder of all, unchanged for two months, was the working
  folder of a thread that had been active that morning. The honest number was 5 GB.
- **Nothing is removed on trust.** Each folder becomes one `.tar` file on the drive, written
  under a temporary name. Guardian then reads that file back from the drive, bypassing the
  file cache, and compares it with the folder entry by entry and byte by byte. Only if
  everything matches, and the folder did not change during the copy, is the file given its
  final name, the move recorded, and the folder removed. Any doubt (a mismatch, a full or
  unplugged drive, a file that changed, a cloud placeholder that is not really on this
  disk) leaves the folder exactly where it was and no half copy behind.
- **You can always find it again.** The drive gets `Guardian Archive/<this Mac>/Documents/
  Codex/<name>.tar` with a small `.json` card beside it (date, size, checksum). The folder
  the work came from gets one text file, `ARCHIVED-BY-GUARDIAN.txt`, listing what went where
  and the command that brings each one back. `archive --restore` unpacks to the original
  place, checks the result against the drive's copy, and refuses to overwrite anything or
  to fill the disk. The drive keeps its copy; guardian never deletes from the drive.
- **One drive is not a backup.** After a move the folder exists in one place. Guardian says
  so in the question before you agree, in the notification afterward, in `archive --list`,
  in `doctor`, behind the shield, and once a week for as long as it stays true. It keeps
  track of where each archive has copies. With a second drive connected, the shield offers
  to copy the archives there: the first copy is read once and must still match the checksum
  recorded when it was written, and the new copy is read back. If you keep your own copy
  somewhere (a cloud folder, a network share), name the folder with `--second-home` and
  guardian recognizes a copy by name and exact size, marked as unchecked. A copy counts
  while its drive is away; it stops counting if the file disappears or changes size. When
  the first drive is not connected, `--restore` reads from the second copy.
- **It asks; it never decides.** When less than 40 GB is free, an external drive is
  connected, at least 2 GB would move and you are at the keyboard, guardian shows one dialog
  with three buttons. "Not now" (the default button, so a stray Return moves nothing) means
  no question for three days. "Show me" opens the full list as a text file and asks again
  in ten minutes. "Move them" starts the copy as its own low-priority process; a
  notification tells you what moved and how much is free. A diagnosis cannot change any of
  the `archive` settings on its own.
- **Which drives.** Mounted under `/Volumes`, local, writable, APFS / Mac OS Extended /
  exFAT, and not another volume of the startup disk. Network shares and FAT32 are left out.
- **Limits.** Finder tags and other extended attributes are not kept; sockets and pipes are
  not copied. Measured on a USB hard drive: about 26 MB/s end to end (write, read back,
  compare), so 5 GB takes a few minutes and 20 GB about a quarter of an hour. Memory use
  stays near 20 MB whatever the folder size. Only the children of the configured roots are
  offered (`archive.roots`, default `Documents/Codex`); `~/Library`, `~/Downloads` and every
  dot-folder (transcripts, sessions) are refused as roots.

## Refresh when idle: getting memory back from an AI app that has grown

Long-running AI apps pile up. On the first real Mac (8 GB) the ChatGPT app, which embeds
Codex, held 10 GB in 99 processes: about 75 were helpers over an hour old that had done
almost nothing, and 3.8 GB of its caches could never be cleared because it never quit.

```bash
python3 guardian.py refresh                       # what it sees and what it would do, read-only
python3 guardian.py refresh ChatGPT --now         # do it now (refuses while Codex is working)
python3 guardian.py refresh ChatGPT --when-quiet  # the helper does it at the next quiet moment
python3 guardian.py refresh ChatGPT --cancel      # stop waiting for that moment
python3 guardian.py refresh ChatGPT --mode auto   # ask | auto | never
```

A refresh quits the app the way Cmd+Q does, clears that app's caches, reopens it in the
background, and writes what came back (memory before and after, disk freed) to the diary
and to `report`. The running agent considers it only when all of these hold: the app is
listed under `refresh.apps`, it holds more than `min_gb` (6), the Mac is under memory
pressure, its agent has been idle for `agent_idle_minutes` (20; for Codex that means no
session file written), the app is not the one in front, and it was not refreshed in the
last six hours.

"Under memory pressure" turned out to be the wrong moment to look. An agent is idle when the
Mac is calm, and busy when it is not: the first real day had 16 slow spells and 2 offers, and
with ChatGPT at 10.5 GB on an 8 GB Mac the verdict read "nothing to do: no memory pressure".
So the calm after a slow spell counts too: if the Mac was measured slow in the last two hours
(`slow_memory_minutes`) and the app holds three quarters of the RAM's worth or more
(`outgrown_ram_share`), the offer is made then, and the menu lists it as a good moment. A
"not now" still holds for two hours. The dialog also waits for a pause of ten seconds in
typing (`ask_pause_seconds`): one that appears under a keystroke gets answered by it.

Consent is per app:

- **ask** (default, and only for ChatGPT out of the box): a dialog with *Not now*,
  *Always when idle* and *Refresh now*. It waits until you are at the keyboard to ask.
- **auto**: no dialog; it acts when the agent is idle and you have been away from the
  keyboard for three minutes. Act mode only. Needs an activity signal for the app.
- **never**: left alone. Any app not listed is never touched.

**At the next quiet moment.** A refresh you ask for while the app's agent is working used to
be refused and forgotten: on the first evening "Refresh now" met a Codex thread that had
written 77 seconds earlier, and getting it done took a waiter written by hand. Now the
request is remembered. In the menu, *Refresh* on an app whose agent is working offers *At
the next quiet moment* (the default), *Refresh now anyway* and *Cancel*; a *Refresh now* in
the dialog that meets an agent which just woke up is kept the same way; from a terminal it
is `refresh APP --when-quiet`. Guardian then refreshes the app once its agent has been
quiet for `agent_idle_minutes` and the app is not the one in front, so nothing half-typed
in it is lost. You are not asked again and need not be away, and the size, pressure and
"not now" rules do not apply: you asked. It waits `wait_minutes` (120), through a restart
of the helper, and never during a meeting or presentation. While it waits the menu lists
it under "Needs a look" with a button to cancel. If the app is quit by hand or will not
quit, it stops and the diary says which.

If no quiet moment comes, it asks instead of lapsing. On 2026-11-16 a request made at 14:51
waited two hours while the agent worked, lapsed without a word, and the Mac stayed slow
until 20:42 with the app at 9 to 10 GB. Now, when the wait runs out, a dialog says why
nothing happened and offers *Keep waiting* (the default, another `wait_minutes`), *Refresh
now* (which stops the agent's task) and *Stop waiting*. It asks earlier, once, after
`wait_ask_minutes` (30) if the Mac is measurably slow and the app has outgrown the RAM. It
does not ask while you are away or typing; the request simply stands. No answer means keep
waiting. Only after `wait_give_up_hours` (12) does a request lapse by itself.

It is never forced. If the app does not quit within 45 seconds it is left running, and
nothing is cleared or relaunched. The AI diagnosis may tune the thresholds but can never
change the consent. Chats and threads live in the app's own storage and are kept; open
windows may need reopening.

What autopilot never does: close an app you can see without your say-so, interrupt a
running agent task, delete transcripts, sessions,
downloads or anything outside rebuildable caches, or act while paused or while you are
presenting. `autopilot off` drops back to nudge mode (still watching, only notifying).

## The three modes

| mode | what it does | default |
|---|---|---|
| `observe` | log only, never speaks | |
| `nudge` | log + notifications that name the offender; tells you what `act` would have done | yes |
| `act` | nudge + reclaims known-safe targets (below). GUI apps are never killed | |

Run in `nudge` for a few days, read `guardian report`, then switch:

```bash
python3 guardian.py config --set mode=act
launchctl kickstart -k gui/$(id -u)/local.guardian
```

### What `act` mode is allowed to do

| situation | action | why it is safe |
|---|---|---|
| Automation Chrome (Playwright / headless / temp profile) whose parent process is gone and that has been idle 10 min (2 min under pressure) | close it | nobody is driving it; it is the classic leak from an agent run that ended badly |
| Automation Chrome over 2 GB while the Mac is under memory pressure | close it | the agent that owns it can relaunch; your real Chrome is a different class |
| Any non-GUI process at 90%+ CPU for 10 min | `renice` it to low priority | reversible, loses nothing, gives the UI its CPU back |
| Local model worker (Ollama runner, llama-server) over 12 GB at **critical** pressure, two samples in a row | close it | the serving daemon stays up and reloads the model on next request |
| Dev server (next, vite, webpack, astro) over 3 GB at **critical** pressure | close it | a restart is one command |
| Claude / Codex CLI session older than 24 h and idle 15 min | notify only (set `agent_sessions.kill_when_stale` to close) | your sessions matter; default is to tell you |
| One Chrome renderer (a single tab) over 2.5 GB under pressure for 5 min | notify only (set `renderers.kill_under_pressure` to close) | closing a renderer shows "Aw, Snap" on that tab; reload brings it back |
| Disk free below 20 GB | notify | swap cannot grow past free disk; low disk turns pressure into freezes |
| CPU thermally throttled | notify | the Mac is slow because it is hot, not because of RAM |

What it will never do: kill anything owned by root or another user, kill a GUI app
(anything under `/Applications/*.app`, except an automation browser), kill Finder, Dock,
Terminal, Dropbox, Claude, Codex, Chrome, Zoom, Keynote (the `protect` list), or act while
you are presenting (see quiet mode).

### Quiet mode

If Keynote or PowerPoint is running, or you are in a Zoom meeting (`CptHost` present),
notifications stop and all actions are held except closing an abandoned automation
browser. Before a talk you can also hard-pause:

```bash
python3 guardian.py pause     # until resume; survives restarts
python3 guardian.py resume
```

## The disk side ("scratch")

macOS swaps into free disk. When the folders that apps scribble into fill the disk, there
is nowhere for memory to spill and the Mac freezes instead of slowing down. So guardian
measures those folders and sorts them into tiers:

```
$ python3 guardian.py scratch
Disk free: 41.2 GB  (this is also the ceiling for swap)
Time Machine local snapshots: 6 (purgeable, but they still crowd swap; thin with: sudo tmutil thinlocalsnapshots / 50000000000 4)
Reclaimable now: 7.8 GB safe caches + up to 2.1 GB old logs/trash  ->  guardian.py scratch --reclaim safe --yes

     GB  tier      location                   what
  14.20  review    Codex sessions             Codex session logs (10GB+ is normal); back up before pruning
   6.10  safe      Chrome caches              page, script and GPU caches; Chrome rebuilds them  [Google Chrome is running; skipped until it quits]
   3.90  report    Downloads                  yours to sort; often the biggest folder
   2.40  review    Claude Code transcripts    every Claude Code conversation as JSONL; this is your history ...
   1.10  safe      Claude desktop caches      Electron caches of the Claude desktop app
   ...
```

| tier | what | who deletes |
|---|---|---|
| `safe` | rebuildable caches: Chrome, Claude desktop (Electron), ChatGPT desktop, Dropbox cache, npm/pip/brew/uv | `scratch --reclaim safe --yes`; automatically in act mode when disk drops below `disk_floor_gb` |
| `safe-old` | logs, Trash, Claude Code shell snapshots and debug logs older than 14 to 30 days | same |
| `review` | your data or expensive binaries: Codex sessions, Claude Code transcripts, iOS backups, Playwright browsers, Xcode DerivedData, Docker images | you, with a backup; guardian only measures and explains |
| `report` | Downloads, app data folders | nobody |

Caches of an app that is running are skipped until it quits. Nothing outside your home
folder is ever touched, symlinks are never followed, and the default is a dry run.

## Chrome: tabs you are done with

Guardian cannot see inside Chrome, and Chrome's own Memory Saver only acts when memory is
already tight. The extension in `chrome-extension/` does the two things that matter:

- **Sleep** tabs idle longer than an hour (`chrome.tabs.discard`): the tab stays in the
  strip, its memory is freed, it reloads when you click it.
- **Park** tabs untouched for three days, only if you turn parking on in its settings:
  bookmarked under "Guardian Parked / date", then closed.

It never touches the active tab, pinned tabs, private (incognito) tabs, tabs playing sound,
or sites on the never-touch list (claude.ai, chatgpt.com, Meet, Zoom, Gmail, Calendar by
default, because a conversation may be mid-run). Nor a tab with something typed and not sent,
in any frame of the page (editors often sit in an iframe), and not a tab the extension has not
heard from at all (open since before it was added, or on a site whose access you withheld). Basic mode is one choice (gentle / normal /
aggressive); advanced mode exposes the minutes and the list. The badge shows the tab count.

Idle is measured from when you last had the tab in front. Chrome's own number is when you
last switched *to* a tab, so version 0.1 could put a tab to sleep five minutes after you
left it, however long you had been reading it; the extension now also remembers when it
last saw each tab in front. Sleeping a tab reloads it when you come back, so text typed
into a form and not submitted is lost; pin a tab, or add its site to the list, to keep it.

Load it: the shield's **This Mac's Guardian → Add the Chrome extension…** walks you through it
(it appears when Chrome is installed and the extension has not been heard from). By hand:
chrome://extensions, turn on Developer mode, "Load unpacked", pick the `chrome-extension`
folder (for a downloaded copy, `~/Library/Application Support/Guardian/code/chrome-extension`). Chrome only loads new files when the round arrow on that card is
clicked, and nobody remembers to: on the first real Mac, Chrome ran a day-old copy through
three updates. So from 0.3.2 the extension says which version it is when it asks, and from
0.3.3 Guardian answers with the version in its folder and the extension reloads itself when
that is newer (once per version, so a folder that does not match cannot cause a loop). The
shield's menu only brings it up when that did not happen within five minutes, or when the
running copy is too old to do it; then it has a button that opens the page. `doctor` prints
both versions.
From 0.3.0 the extension may also talk to one
address, Guardian's status page on this Mac (`127.0.0.1:47613`), and nowhere else. Test the logic on any Mac, no install needed:

```bash
/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc chrome-extension/test_logic_jsc.js
```

64 checks against a stand-in for Chrome: every never-touch rule, the bookmark saved before
a tab is closed, the counts. `node chrome-extension/test_extension.mjs` runs it end to end
in a throwaway Chrome profile (needs Node 22).

## Claude and ChatGPT on this Mac

`status` has a line for them:

```
  AI on this Mac  : Claude 2.3GB/4p, Claude helpers (MCP servers) 0.9GB/12p, ChatGPT 0.6GB/2p, agent:claude 1.1GB/3p, agent:codex 0.8GB/2p
```

The Claude and ChatGPT desktop apps are the `ai_app` class and are never killed. The
`node` processes the Claude app spawns (one per MCP server) fold into "Claude helpers". An
MCP server whose parent app has quit is an orphan and is closed after 10 idle minutes in
act mode. Claude Code and Codex CLI sessions are counted per tool; stale ones are reported.

## Commands

```
guardian.py status                 pressure, swap, compressor, thermal, disk, top apps by class
guardian.py watch --once --dry-run one cycle, print decisions, exit
guardian.py watch --once --dry-run --simulate level=4,free=3   exercise the policy on fake readings
guardian.py report --hours 24      episodes, usual suspects, what Guardian did (refreshes, trims, clean-ups)
guardian.py ask                    Claude Code / Codex diagnoses the diary (`claude` on PATH, or the engine inside the ChatGPT app)
guardian.py config --apply-suggestion   apply the config change `ask` proposed
guardian.py scratch                disk census by tier; --reclaim safe|safe-old|all [--yes]
guardian.py disk                   free space, where it went, what comes back on its own; --snapshot, --big, --free
guardian.py refresh [APP]          quit, clean and reopen a bloated AI app while idle; --now, --when-quiet, --cancel, --mode ask|auto|never
guardian.py archive                old work folders to an external drive (dry run); --yes, --list, --restore NAME
guardian.py chrome                 tab census: how many tabs, how many duplicates
guardian.py chrome --close-duplicates   close duplicate URLs (all stay in History)
guardian.py doctor                 check install, permissions, swap ceiling, login items, whether a newer version is published
guardian.py update [--check] [--force] [--no-tests]   fetch the newest version, test it, rebuild the shield, restart the helper
guardian.py mcp install|uninstall|status [--client all|claude-desktop|claude-code|codex]   Guardian as an MCP tool server
guardian.py mirror on|off|now|status [--folder PATH]   a status page for this Mac in your Dropbox
guardian.py --version              the release and the commit it came from
guardian.py install | uninstall    launchd agent
guardian.py trim [--yes]           close an AI app's idle helper programs (dry run without --yes)
guardian.py threads                agent threads in use and the size of their histories
guardian.py menu install|uninstall|status   the shield in the menu bar
guardian.py autopilot on|off|status   always running and optimizing: act mode + daily hygiene + bounded self-tuning
guardian.py slow                   mark "it felt slow just now": what this Mac was doing in the minute before
guardian.py trial start|stop|status|report [--days N]   compare days with and without relief around AI work
guardian.py pause | resume
guardian.py config [--set key=value ...] [--undo]
```

## Where things live

| path | what |
|---|---|
| `~/.config/guardian/config.json` | your overrides; every key you leave out falls back to the defaults in `guardian.py` |
| `~/.config/guardian/suggested-config.json` | the last change `ask` proposed, until you apply it |
| `~/Library/Logs/guardian/events.jsonl` | every decision with class, reason, result. Rolls over monthly to `events-YYYY-MM.jsonl` (early at 64 MB); six months are kept (`diary.keep_months`) |
| `~/Library/Logs/guardian/samples.tsv` | one line about every 30 s (it rests 30 s after each look, so a slow or busy Mac spaces them further apart): level, free %, swap, compressor, load, disk, top 5 |
| `~/Library/Logs/guardian/digest-YYYY-MM-DD.md` | daily report, written at 8 am (`digest_hour`) |
| `~/Library/Logs/guardian/diagnosis-*.md` | what the AI said |
| `~/Library/Logs/guardian/samples-YYYY-MM.tsv` | last months' samples, same rollover |
| `~/Library/Logs/guardian/notify/` | notifications on their way to the menu bar app (shown by it, or by the helper 20 s later) |
| `~/Library/Logs/guardian/state.json` | what the helper last saw, for the menu bar icon |
| `~/.config/guardian/requests/` | clicks from the menu bar, picked up within a second |
| `~/Applications/Guardian.app` | the menu bar app |
| `~/Library/Logs/guardian/disk-ledger.jsonl` | one disk measurement per line |
| `~/Library/Logs/guardian/archive.jsonl` | every folder moved to a drive or brought back, with where it is |
| `<drive>/Guardian Archive/<Mac>/...` | the moved folders, one `.tar` each |
| `~/Library/LaunchAgents/local.guardian.plist` | the agent |

A gap in `samples.tsv` means guardian itself was not running.

## Reading the first report

After a day in `nudge` mode:

```bash
python3 guardian.py report
python3 guardian.py ask
```

The report tells you what percentage of the day was spent under pressure and which
apps were named most often. The three usual outcomes:

- **Chrome is the top name every time.** Run `guardian.py chrome`. More than ~60 tabs or
  duplicates by the dozen is the cause. Turn on Memory Saver (chrome://settings/performance),
  audit extensions (each one runs in every tab), and let `--close-duplicates` do the boring part.
- **An automation browser or an agent session shows up at odd hours.** That is a run that
  ended without cleaning up. `act` mode handles the browser; for sessions decide whether
  you want `kill_when_stale`.
- **Pressure episodes with nobody big named.** Many medium processes, no single hog:
  look at `by class` in `status`. Often it is too many agent sessions open at once, or the
  swap ceiling (disk free below RAM size, see `doctor`).

## Config example

```json
{
  "mode": "act",
  "notify_cooldown_seconds": 900,
  "watch": ["Scratch", "Scratch Desktop", "Figma"],
  "agent_sessions": {"stale_after_hours": 36},
  "renderers": {"kill_under_pressure": true},
  "quiet_when_running": ["Keynote", "CptHost", "Microsoft PowerPoint", "OBS"]
}
```

`watch` names apps that should always be surfaced in `status` and reports even when
they are not the biggest (the question "is Scratch the problem?" gets answered either way).

## How it compares to what already exists

| project | the good idea guardian borrows | what it lacks |
|---|---|---|
| [mac-memory-guard](https://github.com/TomGranot/mac-memory-guard) | kernel pressure level as the only trigger; helpers folded per app | never acts; one dialog, no memory of yesterday |
| [oomguard](https://github.com/trentshaines/oomguard) | leaky strike counters; "a job is a process group"; disk as swap ceiling | kills the biggest job regardless of what it is; Swift build |
| [jäger](https://github.com/deltartificial/jager) | fast lane for agent-driven browsers; stale lane for forgotten sessions | Rust toolchain; no pressure awareness; no notion of GUI vs. automation Chrome |
| [mac-yolo-safeguards](https://github.com/IgorGanapolsky/mac-yolo-safeguards) | never touch GUI apps; orphaned automation Chrome is the known-safe reclaim | built around iOS Simulators and one person's agent fleet |
| [mac-optimize](https://github.com/kylebrodeur/mac-optimize) | disk hygiene, Codex session backups | notification only; separate tools, no single picture |

Guardian's additions: the process classifier (user vs. automation vs. debug browser,
agent sessions, model workers), quiet mode for presentations, the per-machine diary, the
`ask` loop that turns the diary into a diagnosis and a reviewed config change, and the
Chrome tab census.

## Limits, honestly

- Memory is the physical footprint from libproc (`proc_pid_rusage`), the number in
  Activity Monitor's "Memory" column, so compressed and swapped pages count. The first
  real run showed why: `ps` RSS read a 1.9 GB renderer as 150 MB on an 8 GB Mac with 9 GB
  of swap in use. RSS is only the fallback for processes libproc will not report.
- It cannot see inside Chrome. It knows a renderer is 3 GB, not which tab that is. Use
  `chrome://discards` or the `chrome` subcommand for that.
- It cannot free wired GPU memory or kernel leaks, and some slowness is not memory at all
  (thermal throttling is reported; a failing SSD or a Spotlight reindex is not).
- Notifications are shown by the menu bar app, under Guardian's own name, when it is
  running and you have allowed it (macOS asks once). When it is not running, or has not shown
  one within twenty seconds, the helper uses `osascript`, which macOS lists under "Script
  Editor" in System Settings > Notifications. Allow both once.
- After the Mac sleeps, the first sample notices the gap (more than three intervals without
  a sample) and restarts every "since" clock and the swap and disk histories, so nothing is
  reniced or alerted for time spent asleep. The gap is noted in the diary as a `wake` event.
- `chrome` needs Automation permission for Google Chrome the first time (macOS prompts).
- Policy tests run anywhere; the macOS sampling code paths (`sysctl`, `vm_stat`, `pmset`,
  launchd) were written against documented output formats and verified on Linux fallbacks
  only. `bash mac-first-run.sh` runs the whole read-only first pass on a Mac and saves the
  output; add `--install` to also switch autopilot on. Read what it prints.
- On macOS, Apple's and Homebrew's `python3` really execute a `Python.app` inside a
  framework. Guardian treats those as command-line processes, not GUI apps, so Python MCP
  servers fold under Claude and guardian itself can be reniced like any other script.
- macOS decides per program which of your folders it may read, and the background agent is
  a different program from the same command typed in Terminal. On the first real Mac the
  agent was refused Documents, Downloads and Desktop with no prompt anyone saw: its ledger
  read Documents as 0 GB (it held 41) and its archive scan found nothing to move. Guardian
  now treats "refused" as unknown, never as empty. The agent checks its own access when it
  starts, tells you once a week while something is refused, and `guardian.py doctor` prints
  its answer and the steps. What worked on that Mac: macOS never listed the helper under
  Files and Folders, so the grant is Privacy & Security > Full Disk Access, with the real
  Python program dragged into the list. Two things had to be true at once. The program
  allowed must be the real one (`Python.app` inside the Command Line Tools), and the helper
  must be *started* as that program: started through `/usr/bin/python3`, which is a launcher
  stub, the same grant was refused. `guardian.py install` now resolves the stub to the real
  program, and `doctor` warns when the helper is started through a stub. The price: that
  path contains the Python version, so after an Apple tools update run `install` again;
  and the grant covers any background job run by that Python, not Guardian alone.

## Uninstall

**Downloaded app:** in the shield's menu, *This Mac's Guardian → Uninstall Guardian…* removes
both login items, `~/Library/Application Support/Guardian`, `~/.config/guardian`,
`~/Library/Logs/guardian` and any Claude or ChatGPT connection it added, and moves the app to
the Trash. The list of folders it moved to a drive is kept in Documents first.
*Turn Guardian off…* stops it and keeps the settings; opening the app turns it back on.

**From source:**

```bash
python3 guardian.py uninstall      # removes the launchd agent; logs and config stay
```

## Giving it to someone else

The menu bar app is signed ad hoc by default, which is fine on the Mac that built it. A fresh
Mac will refuse an ad hoc app until it is right-clicked and opened once; for a clean first
open, sign it with a Developer ID and notarize it. Both are two environment variables for
the build, read by `menubar/build.sh`:

```bash
xcrun notarytool store-credentials guardian          # once: Apple ID, team, app-specific password
GUARDIAN_SIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)" \
GUARDIAN_NOTARY_PROFILE=guardian python3 guardian.py menu install
```

The helper itself is a Python script run by Apple's own Python and needs no signing.

## License

Copyright (c) 2026 TheaterThink LLC. See [LICENSE](LICENSE).

- **Personal and other noncommercial use is free** under the PolyForm Noncommercial License
  1.0.0: your own Mac, hobby projects, study, and use by schools, charities and government.
  You may change it and share it on the same terms.
- **Use by or for a business needs a commercial license** from TheaterThink LLC, including on
  a work computer for a company's work: <https://imaginationapplied.ai>
- It comes as is, with no warranty.
