# Update Laptop Guardian on the MacBook Air to 1.0.0 and register the MCP server

Repository: https://github.com/jpenzell/laptop-guardian, main at 57d4239 (tag v1.0.0). On this
Mac Guardian runs from `~/laptop-guardian` (switched there 2026-11-23 at 457a12a; launchd agent
`local.guardian` and `~/Applications/Guardian.app` installed from that folder). Read
`CHANGELOG.md` section 1.0.0 and README sections "Keeping it up to date", "Talk to it from
Claude or ChatGPT (MCP)", "Basic and advanced", "Claude, the Cowork machine" first. The owner
asked for these steps to be executed. Run as the owner, never sudo. Nothing here deletes data.

## Steps

1. `cd ~/laptop-guardian && git status --short && git pull --ff-only` (expect 457a12a to 57d4239).
   Local edits: stop and show them.
2. `python3 test_guardian.py && python3 test_scratch.py && python3 test_archive.py && python3 test_mcp.py`
   (expect 157 + 17 + 20 + 3 OK). Extension logic: `node chrome-extension/test_logic_jsc.js` if
   node exists, else `/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc
   chrome-extension/test_logic_jsc.js` (81 cases). A macOS-specific failure: fix minimally, add a
   test if testable without a Mac, commit (no AI model names in the message), push to main.
3. **First compile of the new Swift code:** `python3 guardian.py menu install` builds
   `menubar/main.swift` with about 130 never-compiled lines (UserNotifications import,
   Basic/Advanced gating, "Update Guardian" row, version row, "Free up disk space" item, the
   refresh switch). On swiftc errors: fix minimally keeping the README behavior, rebuild, commit,
   push. Then `python3 guardian.py menu status`; `kill -USR1 $(pgrep -x Guardian)` writes
   `~/Library/Logs/guardian/menubar-check.txt`, read it.
   `~/Applications/Guardian.app/Contents/MacOS/Guardian --menu` prints the menu as text: Basic
   mode should show the short menu with "Free up disk space" and Settings with "When Claude or
   ChatGPT has grown and sits idle" and "Show advanced settings and tools". Then
   `python3 guardian.py config --set menu.advanced=true`, wait 60 s, `--menu` again (long menu),
   then set it back to false.
4. `python3 guardian.py install` (rewrites the plist for the real Python, restarts the helper on
   the new code). Then `doctor` and `--version` (expect 1.0.0, 57d4239).
   `tail -20 ~/Library/Logs/guardian/events.jsonl`: a `start` with version 1.0.0, no `error`.
   After two minutes `tail -5 ~/Library/Logs/guardian/samples.tsv`: 30 s apart.
5. `python3 guardian.py test-notify`. The new app posts notifications itself; macOS asks once to
   allow "Guardian": the owner clicks Allow. 30 s later `ls ~/Library/Logs/guardian/notify/`
   should be empty.
6. **MCP:** `python3 guardian.py mcp install` then `mcp status`. It edits
   `~/Library/Application Support/Claude/claude_desktop_config.json` (adds mcpServers.guardian,
   keeps the rest), `~/.codex/config.toml` (adds [mcp_servers.guardian]) and runs
   `claude mcp add` if the claude command exists. Show before/after diffs. Then quit and reopen
   Claude Desktop and try "ask Guardian for its status" in a chat. Smoke test:
   `echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | /usr/bin/python3 ~/laptop-guardian/guardian_mcp.py | head -c 400`.
7. Chrome still loads the extension from the OLD folder
   `~/guardian-src/tools/laptop-guardian/chrome-extension` (0.3.4). The steps for the owner (an
   assistant does not change Chrome settings): chrome://extensions, remove Guardian, Load
   unpacked, `~/laptop-guardian/chrome-extension` (0.4.0). After that, `rm -rf ~/guardian-src`
   with the owner's yes.
8. `python3 guardian.py refresh`: confirm Claude appears with mode ask and the 4 GB floor. Do not
   change consent; the owner decides via the shield's Basic settings switch.

## Report

Final message: what was pulled, every test count, whether Swift compiled first time (fixes with
SHAs), the shield's self-check, doctor's non-OK lines, MCP status per client, anything not
verified. Then, where a shared worklist exists (the owner's josh-content connector, loop 199):
a session log entry and a dated block prepended to the loop body (re-read first; preserve it)
with the same facts and the next step (OldBoy).

## Rules

No PR. No `--force`. Nothing deleted without the owner's yes in this session. Do not change
Chrome settings. If a step cannot be verified, say so.
