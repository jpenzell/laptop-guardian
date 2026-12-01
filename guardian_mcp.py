#!/usr/bin/env python3
"""
guardian_mcp -- Laptop Guardian as an MCP server, so the AI you already talk to can see
what Guardian sees and ask it to act.

Transport: stdio, JSON-RPC 2.0, one JSON message per line (the MCP "stdio" transport).
No dependencies beyond the standard library and guardian.py next to this file.

Register it once with `python3 guardian.py mcp install` (Claude Desktop, Claude Code and the
Codex CLI), then in any conversation: "ask Guardian why this Mac is slow", "have Guardian
refresh ChatGPT at the next quiet moment", "show Guardian's report for the last day".

What a conversation can do through it, and what it cannot:
- Read everything Guardian knows: status, the report, the diary, the disk census, the doctor.
- Act only through the running helper, by the same request files the menu bar app writes,
  so every safeguard applies (an app is never refreshed while its agent works; a stale
  request is dropped; nothing is deleted outside rebuildable caches).
- Change settings the menu bar app can change, and tune thresholds within Guardian's own
  TUNABLE ranges. It cannot change its code, its kill lists, or its protect list.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import guardian as g  # noqa: E402

PROTOCOL_DEFAULT = "2025-06-18"
SERVER_INFO = {"name": "laptop-guardian", "version": g.VERSION}


def _captured(fn) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn()
    return buf.getvalue()


def _helper_running() -> bool:
    age = g.helper_age()
    return age is not None and age < 150


def _request(action: str, **args) -> str:
    """Hand the running helper a request, the way the menu bar app does."""
    if not _helper_running():
        return ("Guardian's helper is not running, so nothing was asked of it. Start it with "
                "`python3 guardian.py install` (or the shield's \"Start it\").")
    g.write_request(action, source="mcp", **args)
    return f"Asked the helper to {action.replace('_', ' ')} ({json.dumps(args) if args else 'no arguments'}). " \
           "It acts within a few seconds and records the outcome in the diary (guardian_diary, kind \"menu\")."


# ---------------------------------------------------------------- tools

def tool_status(args: dict) -> str:
    cfg = g.load_config()
    snap = g.snapshot(cfg)
    out = _captured(lambda: g.print_status(cfg, snap, int(args.get("top", 10))))
    st = {}
    try:
        st = json.loads(g.state_path().read_text())
    except (OSError, ValueError):
        pass
    if st:
        out += (f"\nhelper: last wrote {int(time.time() - st.get('ts', 0))}s ago; headline \"{st.get('headline')}\"; "
                f"issues: {[i['title'] for i in st.get('issues', [])] or 'none'}; busy: {st.get('busy') or 'no'}\n")
    else:
        out += "\nhelper: no state file (not running?)\n"
    return out


def tool_report(args: dict) -> str:
    return g.render_report(float(args.get("hours", 24)))


def tool_diary(args: dict) -> str:
    hours = float(args.get("hours", 24))
    kinds = set(args.get("kinds") or [])
    limit = int(args.get("limit", 200))
    events = [e for e in g.read_events(hours) if not kinds or e.get("kind") in kinds]
    events = events[-limit:]
    lines = []
    for e in events:
        e = dict(e)
        e.pop("host", None)
        if isinstance(e.get("proc"), dict):
            e["proc"] = {k: e["proc"].get(k) for k in ("key", "pid", "rss_mb")}
        lines.append(json.dumps(e, default=str))
    return f"{len(events)} events in the last {hours:g}h" + (f" of kinds {sorted(kinds)}" if kinds else "") + \
        ":\n" + "\n".join(lines)


def tool_doctor(args: dict) -> str:
    cfg = g.load_config()
    return _captured(lambda: g.doctor(cfg, Path(g.__file__)))


def tool_disk(args: dict) -> str:
    import scratch
    cfg = g.load_config()
    running = g.running_apps(g.classify(g.list_processes(), cfg, os.getuid()))
    rows = scratch.census()
    text = scratch.render(rows, scratch.local_snapshots(), g.sample_system().get("disk_free_gb"), running)
    if args.get("free_space", True):
        spec = g.free_space_build(cfg, {}, show=False)
        text += "\n\nWhat \"Free up disk space\" would list:\n" + spec["intro"] + "\n" + \
            "\n".join("  " + i["label"] for i in spec["choices"]["items"])
    return text


def tool_refresh(args: dict) -> str:
    cfg = g.load_config()
    app = str(args.get("app") or "")
    when = str(args.get("when") or "status")
    apps = (cfg.get("refresh") or {}).get("apps") or {}
    if when == "status" or not app:
        ns = type("A", (), {"app": app or None, "mode": None, "now": False, "force": False,
                            "when_quiet": False, "cancel": False})()
        return _captured(lambda: g.refresh_cmd(cfg, ns))
    if app not in apps:
        return f"{app} is not on the list of apps Guardian may refresh ({', '.join(apps) or 'none'}). " \
               "Add it in the config under refresh.apps if that is wanted."
    if when == "now":
        return _request("refresh", app=app, force=False)
    if when == "force":
        return _request("refresh", app=app, force=True)
    if when == "when_quiet":
        return _request("refresh", app=app, when_quiet=True)
    if when == "cancel":
        return _request("refresh_cancel", app=app)
    return "when must be one of: status, now, force, when_quiet, cancel"


def tool_trim(args: dict) -> str:
    cfg = g.load_config()
    app = str(args.get("app") or "ChatGPT")
    if args.get("dry_run", True):
        procs = g.classify(g.list_processes(), cfg, os.getuid())
        track = {}
        g.helper_track(track, procs, cfg, time.time())
        rec = g.trim_app(app, cfg, procs, track, dry_run=True)
        return (f"{app}: {rec['found']} helper programs idle since they started over an hour ago, holding about "
                f"{rec['mb'] / 1024:.1f} GB. Dry run; call again with dry_run=false to close them through the helper.")
    return _request("trim", app=app)


def tool_pause(args: dict) -> str:
    minutes = int(args.get("minutes", 60))
    return _request("pause", minutes=max(1, min(minutes, 24 * 60)))


def tool_resume(args: dict) -> str:
    return _request("resume")


def tool_set(args: dict) -> str:
    key, value = args.get("key"), args.get("value")
    if key == "refresh":
        app = args.get("app")
        if value not in ("ask", "auto", "never") or not app:
            return "refresh needs app and value in ask|auto|never"
        g.apply_config_change({"refresh": {"apps": {app: value}}}, f"mcp: refresh {app}={value}")
        return f"refresh {app} = {value}. The running helper picks it up within a minute."
    if isinstance(value, str) and value.lower() in ("true", "false"):
        value = value.lower() == "true"
    changes = g.MENU_SETTINGS.get(key, {}).get(value) if isinstance(value, (str, bool, int)) else None
    if not changes:
        options = {k: sorted(map(str, v.keys())) for k, v in g.MENU_SETTINGS.items()}
        return "That is not a setting Guardian lets a conversation change. Settings and their values: " + json.dumps(options)
    g.apply_config_change(changes, f"mcp: {key}={value}")
    return f"{key} = {value}: {json.dumps(changes)}. The running helper picks it up within a minute."


def tool_tune(args: dict) -> str:
    changes = args.get("changes") or {}
    if not isinstance(changes, dict) or not changes:
        return "changes must be an object of config keys to values, e.g. {\"notify_cooldown_seconds\": 1800}"
    auto, review = g.split_tuning(changes)
    out = []
    if auto:
        g.apply_config_change(auto, "mcp: tuning")
        out.append("Applied (within Guardian's own ranges): " + json.dumps(auto))
    if review:
        g.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        (g.CONFIG_DIR / "suggested-config.json").write_text(json.dumps(review, indent=2) + "\n")
        out.append("Left for the owner to review (not a tunable threshold, or out of range): " + json.dumps(review)
                   + ". Apply by hand: guardian.py config --apply-suggestion")
    out.append("Undo the last change: guardian.py config --undo. Ranges: " + json.dumps(g.TUNABLE))
    return "\n".join(out)


def tool_config(args: dict) -> str:
    return json.dumps(g.load_config(), indent=1)


def tool_update_check(args: dict) -> str:
    chk = g.update_check(timeout=30)
    v = g.version_string()
    if chk["behind"] is None:
        return f"{v}; could not check: {chk['error']}"
    return f"{v}; " + ("up to date" if chk["behind"] == 0 else
                       f"{chk['behind']} new change(s) published ({chk['remote']}); `python3 guardian.py update` installs them")


TOOLS = [
    {"name": "guardian_status", "fn": tool_status,
     "description": "What Guardian sees right now: memory pressure, swap, lag, disk, the biggest apps by memory "
                    "(helpers folded in), what the helper is doing and what needs a look.",
     "inputSchema": {"type": "object", "properties": {"top": {"type": "integer", "description": "how many apps to list (default 10)"}}}},
    {"name": "guardian_report", "fn": tool_report,
     "description": "Guardian's report for the last N hours: pressure episodes, what it did (refreshes, trims, "
                    "clean-ups, processes slowed), the usual suspects, errors.",
     "inputSchema": {"type": "object", "properties": {"hours": {"type": "number", "description": "default 24"}}}},
    {"name": "guardian_diary", "fn": tool_diary,
     "description": "Raw diary events (JSON lines) for the last N hours, optionally only some kinds: decision, "
                    "refresh, trim, archive, lag, early, menu, ask, hygiene, scratch, free_space, update, wake, error.",
     "inputSchema": {"type": "object", "properties": {"hours": {"type": "number"}, "kinds": {"type": "array", "items": {"type": "string"}},
                                                     "limit": {"type": "integer", "description": "newest N (default 200)"}}}},
    {"name": "guardian_doctor", "fn": tool_doctor,
     "description": "Guardian's check-up: install, permissions, readings, agent, extension link, archive, update.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "guardian_disk", "fn": tool_disk,
     "description": "The disk census by tier (what Guardian clears on its own vs what is the owner's), Time Machine "
                    "snapshots, and the list the shield's \"Free up disk space\" would show.",
     "inputSchema": {"type": "object", "properties": {"free_space": {"type": "boolean", "description": "include the free-space list (default true; takes a minute)"}}}},
    {"name": "guardian_refresh", "fn": tool_refresh,
     "description": "Refresh an AI app (quit cleanly, clear caches, reopen) through the running helper, which refuses "
                    "while the app's agent is working. when: status (default, no action) | now | when_quiet | cancel | "
                    "force (even if the agent looks busy; stops its task).",
     "inputSchema": {"type": "object", "properties": {"app": {"type": "string"}, "when": {"type": "string",
                     "enum": ["status", "now", "when_quiet", "cancel", "force"]}}}},
    {"name": "guardian_trim", "fn": tool_trim,
     "description": "Close an AI app's idle helper programs. dry_run (default true) only counts them; false asks the helper to do it.",
     "inputSchema": {"type": "object", "properties": {"app": {"type": "string", "description": "default ChatGPT"},
                                                     "dry_run": {"type": "boolean"}}}},
    {"name": "guardian_pause", "fn": tool_pause,
     "description": "Hold all of Guardian's notifications and actions for N minutes (e.g. before a talk).",
     "inputSchema": {"type": "object", "properties": {"minutes": {"type": "integer", "description": "default 60, max 1440"}}}},
    {"name": "guardian_resume", "fn": tool_resume, "description": "End a pause.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "guardian_set", "fn": tool_set,
     "description": "Change a setting the menu bar app can change: mode (act|nudge|observe), notifications "
                    "(important|all|none), refresh_auto (true|false), trim_auto (true|false), archive_offer (true|false), "
                    "menu_advanced (true|false), or refresh with app and value ask|auto|never.",
     "inputSchema": {"type": "object", "properties": {"key": {"type": "string"}, "value": {}, "app": {"type": "string"}},
                     "required": ["key", "value"]}},
    {"name": "guardian_tune", "fn": tool_tune,
     "description": "Propose threshold changes from what the diary shows. Numeric thresholds inside Guardian's TUNABLE "
                    "ranges are applied (and undoable); anything else is saved for the owner to review.",
     "inputSchema": {"type": "object", "properties": {"changes": {"type": "object"}}, "required": ["changes"]}},
    {"name": "guardian_config", "fn": tool_config, "description": "The effective configuration (defaults merged with the owner's overrides).",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "guardian_update_check", "fn": tool_update_check,
     "description": "The running version and whether a newer one is published.",
     "inputSchema": {"type": "object", "properties": {}}},
]
BY_NAME = {t["name"]: t for t in TOOLS}


def tools_list() -> list:
    return [{k: v for k, v in t.items() if k != "fn"} for t in TOOLS]


def call_tool(name: str, arguments: dict) -> dict:
    t = BY_NAME.get(name)
    if t is None:
        return {"content": [{"type": "text", "text": f"unknown tool {name}"}], "isError": True}
    try:
        text = t["fn"](arguments or {})
        return {"content": [{"type": "text", "text": text}]}
    except Exception as e:  # a tool that fails must not take the server down
        return {"content": [{"type": "text", "text": f"{name} failed: {e!r}"}], "isError": True}


# ---------------------------------------------------------------- protocol

def handle(msg: dict):
    """One JSON-RPC message in, a response dict out (or None for a notification)."""
    method, params, mid = msg.get("method"), msg.get("params") or {}, msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": params.get("protocolVersion") or PROTOCOL_DEFAULT,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
            "instructions": ("Laptop Guardian watches this Mac's memory, disk and AI apps. Read with guardian_status, "
                             "guardian_report and guardian_diary before suggesting anything; act through "
                             "guardian_refresh, guardian_trim, guardian_pause; tune with guardian_tune.")}}
    if method in ("notifications/initialized", "notifications/cancelled", "notifications/progress"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": tools_list()}}
    if method == "tools/call":
        return {"jsonrpc": "2.0", "id": mid, "result": call_tool(params.get("name", ""), params.get("arguments") or {})}
    if mid is None:
        return None
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def serve(inp=None, out=None):
    inp = inp or sys.stdin
    out = out or sys.stdout
    for line in inp:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            out.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            out.flush()
            continue
        resp = handle(msg)
        if resp is not None:
            out.write(json.dumps(resp, default=str) + "\n")
            out.flush()


if __name__ == "__main__":
    serve()
