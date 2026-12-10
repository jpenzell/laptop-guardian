// node server/test.mjs: the worker against a real SQLite database (node:sqlite stands in for D1).
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import assert from "node:assert/strict";
import { handle, summarize, cleanHealth } from "./worker.js";

const dir = new URL(".", import.meta.url);
const db = new DatabaseSync(":memory:");
db.exec(readFileSync(new URL("schema.sql", dir), "utf8"));
const D1 = {
  prepare(sql) {
    let args = [];
    const st = {
      bind(...a) { args = a; return st; },
      async run() { const r = db.prepare(sql).run(...args); return { meta: { last_row_id: Number(r.lastInsertRowid), changes: r.changes } }; },
      async all() { return { results: db.prepare(sql).all(...args) }; },
      async first() { return db.prepare(sql).get(...args) ?? null; },
    };
    return st;
  },
};
const PASSWORD = "correct horse";
const env = { DB: D1, ADMIN_SHA256: createHash("sha256").update(PASSWORD).digest("hex") };
const ID = "0f8e2b1c-1111-4abc-8def-1234567890ab";
const BASE = "https://beta.example";
const post = (path, body, now) => handle(new Request(BASE + path, { method: "POST", body: typeof body === "string" ? body : JSON.stringify(body),
  headers: { "content-type": "application/json" } }), env, now);
const get = (path, pass) => handle(new Request(BASE + path, pass === undefined ? {} :
  { headers: { authorization: "Basic " + btoa("josh:" + pass) } }), env, new Date("2026-12-10T12:00:00Z"));

const health = { install: ID, version: "1.4.0", kind: "app", macos: "15.2", model: "Mac14,2", ram_gb: 8, mode: "act", autopilot: true,
  day: { day: "2026-12-09", samples: 2800, tight: 1876, slow: 5, refreshes: 1, trims: 2, tabs_slept: 3, freed_mb: 512, moved_mb: 0, errors: 0 },
  disk_free_gb: 13.9, disk_floor_gb: 20, top: [["ChatGPT", 3.6], ["Microsoft Teams", 2.4], ["Claude", 1.7]], errors: [] };
const day1 = new Date("2026-12-10T08:00:00Z");

let r = await post("/v1/checkin", health, day1);
assert.equal(r.status, 200);
r = await post("/v1/checkin", { ...health, version: "1.4.1" }, new Date("2026-12-10T09:00:00Z"));
assert.equal(r.status, 200);
let rows = db.prepare("SELECT * FROM checkins").all();
assert.equal(rows.length, 1, "one check-in per Mac per day: the later one replaces the earlier");
assert.equal(rows[0].version, "1.4.1");
await post("/v1/checkin", health, new Date("2026-12-11T08:00:00Z"));
assert.equal(db.prepare("SELECT COUNT(*) AS n FROM checkins").get().n, 2, "a new day is a new row");

assert.equal((await post("/v1/checkin", { ...health, install: "../etc" }, day1)).status, 400);
assert.equal((await post("/v1/checkin", "not json", day1)).status, 400);
assert.equal((await post("/v1/checkin", { ...health, pad: "x".repeat(70000) }, day1)).status, 413);

r = await post("/v1/feedback", { install: ID, version: "1.4.0", note: "  <script>alert(1)</script> it was slow  ",
  contact: "someone@example.com", health }, day1);
assert.equal(r.status, 200);
const fid = (await r.json()).id;
assert.ok(fid > 0);
assert.equal((await post("/v1/feedback", { install: ID, note: "   " }, day1)).status, 400);
for (let i = 0; i < 9; i++) assert.equal((await post("/v1/feedback", { install: ID, note: "n" + i }, day1)).status, 200);
assert.equal((await post("/v1/feedback", { install: ID, note: "eleventh" }, day1)).status, 429, "ten a day per Mac");
assert.equal((await post("/v1/feedback", { install: ID, note: "next day" }, new Date("2026-12-11T09:00:00Z"))).status, 200);

assert.equal((await get("/admin")).status, 401);
assert.equal((await get("/admin", "wrong")).status, 401);
r = await get("/admin", PASSWORD);
assert.equal(r.status, 200);
let html = await r.text();
assert.ok(html.includes("&lt;script&gt;alert(1)&lt;/script&gt;"), "notes are escaped");
assert.ok(!html.includes("<script>alert"), "never raw");
assert.ok(html.includes("0f8e2b1c"));
assert.ok(html.includes("someone@example.com"));
r = await get(`/admin/feedback/${fid}`, PASSWORD);
assert.equal(r.status, 200);
assert.ok((await r.text()).includes("Microsoft Teams"));
r = await get(`/admin/install/${ID}`, PASSWORD);
assert.equal(r.status, 200);
assert.ok((await r.text()).includes("Mac14,2"));
assert.equal((await get("/admin/feedback/99999", PASSWORD)).status, 404);

// Anyone can post a check-in: text where a number belongs must never reach a page as markup.
const EVIL = "8a1d0c2e-1111-4222-8333-944455556666";
const bad = "<img src=x onerror=alert(1)>";
assert.equal((await post("/v1/checkin", { install: EVIL, version: "1", day: { slow: bad, errors: bad, refreshes: bad, samples: bad },
  top: [[bad, bad]], errors: { job: bad } }, day1)).status, 200);
for (const path of ["/admin", `/admin/install/${EVIL}`]) {
  r = await get(path, PASSWORD);
  assert.equal(r.status, 200, path);
  assert.match(r.headers.get("content-security-policy") || "", /default-src 'none'/, "no scripts can run on admin pages");
  assert.ok(!(await r.text()).includes("<img src=x"), `${path} shows posted text escaped`);
}
assert.equal((await get("/nope")).status, 404);
assert.equal((await get("/health")).status, 200);

// Only known fields are stored, whatever a client sends.
const kept = cleanHealth({ install: "x", version: "1", note: "not kept", home: "/Users/dana", day: { slow: 2, path: "/Users/dana" },
  refresh: { ChatGPT: "ask" }, top: [["ChatGPT", 3.1, "/Users/dana"]], errors: [{ job: "dialog", error: "OSError", extra: "/Users/dana" }] });
assert.ok(!JSON.stringify(kept).includes("dana"), "nothing outside the known fields is kept");
assert.equal(kept.day.slow, 2);
assert.deepEqual(kept.top, [["ChatGPT", 3.1]]);
assert.equal(cleanHealth("nope"), null);

const s = summarize(health);
assert.equal(s.tight, 67);
assert.equal(s.did, 6);
assert.equal(s.freed_gb, "0.5");
console.log("server tests: all passed");
