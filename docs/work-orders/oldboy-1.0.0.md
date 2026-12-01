# Switch OldBoy to the new Laptop Guardian repository and update to 1.0.0

This Mac is OldBoy: macOS 12.7.6 Monterey, Intel Core i5, 8 GB, Python 3.9.6 from Apple's
Command Line Tools, swiftc 5.7.2, Chrome 150, no ChatGPT app, no Codex, no `claude` or `codex`
command on PATH. Guardian was installed here on 2026-11-23 from the OLD location
`~/guardian-src/tools/laptop-guardian` (a clone of `jpenzell/imagination-applied`, fc7d36f).
Guardian now lives at https://github.com/jpenzell/laptop-guardian, main at 57d4239 (tag v1.0.0).
The owner asked for the switch to be executed. Run as the owner, never sudo. Read README
("Install", "Keeping it up to date", "Basic and advanced") and CHANGELOG 1.0.0 after cloning.

## Steps

1. Record the current state: `launchctl list | grep local.guardian`,
   `python3 ~/guardian-src/tools/laptop-guardian/guardian.py doctor | head -20`,
   `cat ~/.config/guardian/config.json`. Config, diary and state live in `~/.config/guardian` and
   `~/Library/Logs/guardian` and are NOT moved; the switch only changes where the code runs from.
2. `git clone https://github.com/jpenzell/laptop-guardian.git ~/laptop-guardian && cd ~/laptop-guardian && git log --oneline -1`
   (expect 57d4239).
3. Tests on 3.9.6: `python3 test_guardian.py && python3 test_scratch.py && python3 test_archive.py && python3 test_mcp.py`
   (expect 157 + 17 + 20 + 3). Extension logic:
   `/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc chrome-extension/test_logic_jsc.js`
   (81 cases; the file was made to run under jsc and Node but only Node was exercised; a jsc
   syntax failure is a real bug: fix minimally, commit, push to main). Python 3.9 is the oldest
   Python this code runs on: a `SyntaxError` or `AttributeError` from a newer-Python feature is a
   real bug; fix minimally, add a test if possible, commit (no AI model names), push.
4. `python3 guardian.py install` from the NEW folder: the launchd agent now runs
   `~/laptop-guardian/guardian.py watch` as the real Python.app (Full Disk Access granted to that
   Python on 23 Nov carries over). Confirm with `launchctl list local.guardian`,
   `ps -o pid=,etime=,args= -p $(pgrep -f 'laptop-guardian/guardian.py watch')`, and that nothing
   runs from the old path (`pgrep -fl guardian-src` prints nothing).
5. `python3 guardian.py menu install`: rebuilds the menu bar app with Swift 5.7.2 on Intel. The
   new Swift code has never been compiled on this toolchain. If it fails: fix minimally in
   `menubar/main.swift` (older Swift may need `#if compiler(...)` guards like the existing ones),
   rebuild, commit, push. Then `kill -USR1 $(pgrep -x Guardian)` and read
   `~/Library/Logs/guardian/menubar-check.txt`; `~/Applications/Guardian.app/Contents/MacOS/Guardian --menu`
   prints the menu as text.
6. `python3 guardian.py doctor`, `--version`, `update --check` (expect up to date). After two
   minutes `tail -5 ~/Library/Logs/guardian/samples.tsv`: 30 s apart (they were 32 to 45 s).
   `events.jsonl`: `start` with version 1.0.0, no `error`.
7. This Mac has no AI command, so the daily diagnosis is now skipped with one diary line
   `ask result: skipped` per day instead of failing; confirm doctor's "AI CLI for ask" line and
   say so. `mcp install` is not useful here unless the owner wants it; run `mcp status` and report.
8. Do NOT load the Chrome extension here (the owner's choice: OldBoy is the always-on browser
   machine). Leave refresh consent at ask. With the owner's yes in this session, remove the old
   clone: `rm -rf ~/guardian-src`.

## Report

Final message: every test count on 3.9.6, whether Swift compiled on 5.7.2 (fixes with SHAs),
doctor's non-OK lines, the sample spacing observed, what was removed. Then, where a shared
worklist exists (the owner's josh-content connector, loop 199): a session log entry and a dated
block prepended to the loop body (re-read first; preserve it).

## Rules

No PR. No `--force`. Nothing deleted without the owner's yes except the build folder. If a
step cannot be verified, say so.
