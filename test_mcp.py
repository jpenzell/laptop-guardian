#!/usr/bin/env python3
"""The MCP server, driven over stdio exactly as a client would, in a throwaway home."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def talk(messages, home):
    env = dict(os.environ, HOME=str(home))
    r = subprocess.run([sys.executable, str(HERE / "guardian_mcp.py")], input="\n".join(json.dumps(m) for m in messages) + "\n",
                       capture_output=True, text=True, timeout=120, env=env, cwd=str(home))
    return [json.loads(line) for line in r.stdout.splitlines() if line.strip()], r.stderr


class McpServerTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="guardian-mcp-"))

    def call(self, name, arguments=None, mid=9):
        return {"jsonrpc": "2.0", "id": mid, "method": "tools/call", "params": {"name": name, "arguments": arguments or {}}}

    def test_handshake_list_and_unknowns(self):
        out, err = talk([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                                                                         "clientInfo": {"name": "t", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 4, "method": "resources/list"},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "nope", "arguments": {}}},
        ], self.home)
        self.assertEqual([m["id"] for m in out], [1, 2, 3, 4, 5], "one answer per request, none for the notification")
        init = out[0]["result"]
        self.assertEqual(init["protocolVersion"], "2025-03-26", "echoes the client's version")
        self.assertEqual(init["serverInfo"]["name"], "laptop-guardian")
        self.assertIn("tools", init["capabilities"])
        self.assertEqual(out[1]["result"], {})
        names = [t["name"] for t in out[2]["result"]["tools"]]
        self.assertIn("guardian_status", names)
        self.assertIn("guardian_tune", names)
        self.assertTrue(all("inputSchema" in t and "description" in t for t in out[2]["result"]["tools"]))
        self.assertEqual(out[3]["error"]["code"], -32601)
        self.assertTrue(out[4]["result"]["isError"])

    def test_reads_work_in_an_empty_home_and_writes_stay_bounded(self):
        out, err = talk([
            self.call("guardian_status", {"top": 3}, 1),
            self.call("guardian_report", {"hours": 1}, 2),
            self.call("guardian_diary", {"hours": 1}, 3),
            self.call("guardian_config", {}, 4),
            self.call("guardian_set", {"key": "mode", "value": "act"}, 5),
            self.call("guardian_set", {"key": "refresh", "value": "auto", "app": "Claude"}, 6),
            self.call("guardian_set", {"key": "protect", "value": []}, 7),
            self.call("guardian_tune", {"changes": {"notify_cooldown_seconds": 1800, "cpu": {"renice_to": 1}, "mode": "observe"}}, 8),
            self.call("guardian_refresh", {"app": "ChatGPT", "when": "now"}, 9),
            self.call("guardian_pause", {"minutes": 30}, 10),
            self.call("guardian_refresh", {}, 11),
        ], self.home)
        texts = {m["id"]: m["result"]["content"][0]["text"] for m in out}
        errs = {m["id"]: m["result"].get("isError", False) for m in out}
        self.assertFalse(any(errs.values()), f"no tool may fail on an empty home: {errs} {err[-500:]}")
        self.assertIn("memory pressure", texts[1])
        self.assertIn("Guardian report", texts[2])
        self.assertTrue(texts[3].startswith("0 events"))
        self.assertIn('"interval_seconds"', texts[4])
        cfg = json.loads((self.home / ".config/guardian/config.json").read_text())
        self.assertEqual((cfg["mode"], cfg["autopilot"]), ("act", True))
        self.assertEqual(cfg["refresh"]["apps"]["Claude"], "auto")
        self.assertIn("not a setting", texts[7], "the protect list cannot be changed from a conversation")
        self.assertNotIn("protect", cfg)
        self.assertEqual(cfg["notify_cooldown_seconds"], 1800, "an in-range threshold is applied")
        self.assertNotIn("cpu", cfg, "renice_to is not tunable")
        suggested = json.loads((self.home / ".config/guardian/suggested-config.json").read_text())
        self.assertEqual(suggested, {"cpu": {"renice_to": 1}, "mode": "observe"})
        self.assertIn("helper is not running", texts[9], "actions go through the helper, which is not running here")
        self.assertIn("helper is not running", texts[10])
        self.assertFalse(list((self.home / ".config/guardian").glob("requests/*")), "no request file without a helper")
        self.assertIn("Refresh when idle", texts[11])

    def test_actions_become_request_files_when_the_helper_is_alive(self):
        logs = self.home / ("Library/Logs/guardian" if sys.platform == "darwin" else ".local/state/guardian/logs")
        logs.mkdir(parents=True)
        (logs / "state.json").write_text(json.dumps({"ts": 0}))          # fresh mtime = a live helper
        out, err = talk([self.call("guardian_refresh", {"app": "ChatGPT", "when": "when_quiet"}, 1),
                         self.call("guardian_trim", {"app": "ChatGPT", "dry_run": False}, 2),
                         self.call("guardian_resume", {}, 3)], self.home)
        reqs = sorted((self.home / ".config/guardian/requests").glob("*.json"))
        bodies = [json.loads(p.read_text()) for p in reqs]
        self.assertEqual(sorted(b["action"] for b in bodies), ["refresh", "resume", "trim"])
        bodies.sort(key=lambda b: b["action"] != "refresh")
        self.assertEqual(bodies[0]["app"], "ChatGPT")
        self.assertTrue(bodies[0]["when_quiet"])
        self.assertEqual(bodies[0]["source"], "mcp")
        self.assertTrue(all("Asked the helper" in m["result"]["content"][0]["text"] for m in out))


if __name__ == "__main__":
    unittest.main(verbosity=1)
