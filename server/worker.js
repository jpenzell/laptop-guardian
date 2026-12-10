// Guardian beta server (Cloudflare Worker + D1).
//
// POST /v1/checkin   one anonymous health summary per Mac per day (opt-in on the Mac)
// POST /v1/feedback  a note the owner typed in "Send feedback...", with the same summary
// GET  /admin        the dashboard, behind a password (its SHA-256 is ADMIN_SHA256)
//
// What a Mac sends is listed in docs/PRIVACY.md. Nothing here identifies a person: an install
// is a random id made on the Mac, and the helper strips file paths before anything leaves it.

const MAX_BODY = 64 * 1024;
const MAX_FEEDBACK_PER_DAY = 10;
const ID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

export default {
  async fetch(request, env) {
    try {
      return await handle(request, env);
    } catch (e) {
      return json({ ok: false, error: "server error" }, 500);
    }
  },
};

export async function handle(request, env, now = new Date()) {
  const url = new URL(request.url);
  const path = url.pathname.replace(/\/+$/, "") || "/";
  if (request.method === "POST" && (path === "/v1/checkin" || path === "/v1/feedback")) {
    const body = await readJson(request);
    if (body.error) return json({ ok: false, error: body.error }, body.status);
    const data = body.data;
    if (!ID_RE.test(String(data.install || ""))) return json({ ok: false, error: "bad install id" }, 400);
    return path === "/v1/checkin" ? checkin(env, data, now) : feedback(env, data, now);
  }
  if (request.method === "GET" && (path === "/" || path === "/health")) {
    return new Response("Guardian beta server\n", { headers: { "content-type": "text/plain" } });
  }
  if (request.method === "GET" && path.startsWith("/admin")) {
    if (!(await authorized(request, env))) {
      return new Response("Password needed\n", {
        status: 401,
        headers: { "www-authenticate": 'Basic realm="Guardian beta", charset="UTF-8"' },
      });
    }
    let m;
    if ((m = path.match(/^\/admin\/feedback\/(\d+)$/))) return feedbackPage(env, Number(m[1]));
    if ((m = path.match(/^\/admin\/install\/([0-9a-f-]{36})$/))) return installPage(env, m[1]);
    if (path === "/admin") return dashboard(env, now);
  }
  return new Response("Not found\n", { status: 404 });
}

async function readJson(request) {
  const len = Number(request.headers.get("content-length") || 0);
  if (len > MAX_BODY) return { error: "too large", status: 413 };
  const text = await request.text();
  if (text.length > MAX_BODY) return { error: "too large", status: 413 };
  try {
    const data = JSON.parse(text);
    if (!data || typeof data !== "object" || Array.isArray(data)) return { error: "not an object", status: 400 };
    return { data };
  } catch {
    return { error: "not JSON", status: 400 };
  }
}

const short = (v, n) => (v == null ? null : String(v).slice(0, n));

// What is kept of a health summary: only the fields Guardian sends, each cut to its expected shape,
// so a changed or hostile client cannot make the server store anything else.
const DAY_KEYS = ["day", "samples", "tight", "slow", "refreshes", "trims", "freed_mb", "notes", "errors",
                  "starts", "moved_mb", "tabs_slept"];
const label = (v) => short(v, 40);
const num = (v) => (Number.isFinite(Number(v)) ? Number(v) : null);
const pairs = (v, max) => (Array.isArray(v) ? v.slice(0, max).map((t) => (Array.isArray(t) ? [label(t[0]), num(t[1])] : [null, null])) : []);
const smallMap = (v, max, val) => {
  const out = {};
  if (v && typeof v === "object" && !Array.isArray(v)) {
    for (const [k, x] of Object.entries(v).slice(0, max)) out[label(k)] = val(x);
  }
  return out;
};
export function cleanHealth(d) {
  if (!d || typeof d !== "object" || Array.isArray(d)) return null;
  const day = {};
  if (d.day && typeof d.day === "object") for (const k of DAY_KEYS) if (k in d.day) day[k] = k === "day" ? short(d.day[k], 10) : num(d.day[k]);
  return {
    install: short(d.install, 64), version: short(d.version, 20), kind: short(d.kind, 10),
    macos: short(d.macos, 20), model: short(d.model, 40), arch: short(d.arch, 12), ram_gb: num(d.ram_gb),
    mode: short(d.mode, 12), autopilot: d.autopilot === true,
    refresh: smallMap(d.refresh, 12, (x) => short(x, 8)),
    refresh_why: smallMap(d.refresh_why, 12, (x) => short(x, 120)),
    day, disk_free_gb: num(d.disk_free_gb), disk_floor_gb: num(d.disk_floor_gb), swap_gb: num(d.swap_gb),
    top: pairs(d.top, 5), offenders: pairs(d.offenders, 5),
    issues: (Array.isArray(d.issues) ? d.issues : []).slice(0, 6).map(label),
    errors: (Array.isArray(d.errors) ? d.errors : []).slice(0, 5).map((e) => ({
      job: label(e && e.job), error: label(e && e.error) })),
  };
}

async function checkin(env, d, now) {
  const day = now.toISOString().slice(0, 10);
  await env.DB.prepare(
    `INSERT INTO checkins (install, day, ts, version, macos, model, ram_gb, kind, payload)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
     ON CONFLICT (install, day) DO UPDATE SET ts = excluded.ts, version = excluded.version,
       macos = excluded.macos, model = excluded.model, ram_gb = excluded.ram_gb, kind = excluded.kind,
       payload = excluded.payload`
  ).bind(d.install, day, now.toISOString(), short(d.version, 20), short(d.macos, 20), short(d.model, 40),
         Number(d.ram_gb) || null, short(d.kind, 10), JSON.stringify(cleanHealth(d))).run();
  return json({ ok: true });
}

async function feedback(env, d, now) {
  const note = String(d.note || "").trim();
  if (!note) return json({ ok: false, error: "empty note" }, 400);
  const since = new Date(now.getTime() - 86400 * 1000).toISOString();
  const row = await env.DB.prepare("SELECT COUNT(*) AS n FROM feedback WHERE install = ? AND ts >= ?")
    .bind(d.install, since).first();
  if (row && row.n >= MAX_FEEDBACK_PER_DAY) return json({ ok: false, error: "too many today" }, 429);
  const r = await env.DB.prepare(
    "INSERT INTO feedback (install, ts, version, note, contact, payload) VALUES (?, ?, ?, ?, ?, ?)"
  ).bind(d.install, now.toISOString(), short(d.version, 20), note.slice(0, 4000), short(d.contact, 200),
         d.health ? JSON.stringify(cleanHealth(d.health)) : null).run();
  return json({ ok: true, id: r && r.meta ? r.meta.last_row_id : null });
}

async function authorized(request, env) {
  const h = request.headers.get("authorization") || "";
  if (!h.startsWith("Basic ") || !env.ADMIN_SHA256) return false;
  let pass;
  try {
    const decoded = atob(h.slice(6));
    pass = decoded.slice(decoded.indexOf(":") + 1);
  } catch {
    return false;
  }
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(pass));
  const hex = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
  const want = String(env.ADMIN_SHA256).toLowerCase();
  let diff = hex.length ^ want.length;
  for (let i = 0; i < Math.min(hex.length, want.length); i++) diff |= hex.charCodeAt(i) ^ want.charCodeAt(i);
  return diff === 0;
}

// ---------------------------------------------------------------- dashboard

const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function parse(text) {
  try { return JSON.parse(text) || {}; } catch { return {}; }
}

// What Guardian did that day, in one number: refreshes, trims, tabs slept, disk freed or moved.
// Anyone can post a check-in, so every number here is forced to be a number before it reaches a page.
const n = (v) => (Number.isFinite(Number(v)) ? Number(v) : 0);

export function summarize(p) {
  const day = p.day && typeof p.day === "object" ? p.day : {};
  const tight = n(day.samples) > 0 ? Math.round((100 * n(day.tight)) / n(day.samples)) : null;
  return {
    tight,
    slow: n(day.slow),
    did: n(day.refreshes) + n(day.trims) + n(day.tabs_slept),
    freed_gb: ((n(day.freed_mb) + n(day.moved_mb)) / 1024).toFixed(1),
    errors: n(day.errors),
    disk: p.disk_free_gb,
    floor: p.disk_floor_gb,
    top: (Array.isArray(p.top) ? p.top : []).slice(0, 3).map((t) => `${Array.isArray(t) ? t[0] : ""} ${Array.isArray(t) ? n(t[1]) : 0} GB`).join(", "),
  };
}

function page(title, body) {
  return new Response(`<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>${esc(title)}</title>
<style>
:root{--bg:#fff;--fg:#1d1d1f;--mute:#6e6e73;--line:#e5e5ea;--warn:#b25000;--card:#f5f5f7}
@media (prefers-color-scheme:dark){:root{--bg:#1c1c1e;--fg:#f2f2f7;--mute:#a1a1a6;--line:#38383a;--warn:#ff9f0a;--card:#2c2c2e}}
body{font:14px/1.45 -apple-system,system-ui,sans-serif;margin:0 auto;max-width:1100px;padding:16px;background:var(--bg);color:var(--fg)}
h1{font-size:22px;margin:4px 0 12px}h2{font-size:16px;margin:24px 0 8px}
.cards{display:flex;gap:10px;flex-wrap:wrap}.card{background:var(--card);border-radius:10px;padding:10px 14px;min-width:120px}
.card b{display:block;font-size:22px}.mute{color:var(--mute)}.warn{color:var(--warn)}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:600;color:var(--mute);font-size:12px}a{color:inherit}pre{white-space:pre-wrap;background:var(--card);padding:10px;border-radius:8px}
</style></head><body>${body}</body></html>`, { headers: {
    "content-type": "text/html; charset=utf-8",
    // No scripts at all on these pages: even if something unescaped slipped through, it could not run.
    "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "cache-control": "no-store",
  } });
}

async function dashboard(env, now) {
  const since30 = new Date(now.getTime() - 30 * 86400e3).toISOString().slice(0, 10);
  const since7 = new Date(now.getTime() - 7 * 86400e3).toISOString().slice(0, 10);
  const latest = (await env.DB.prepare(
    `SELECT c.* FROM checkins c JOIN (SELECT install, MAX(day) AS day FROM checkins WHERE day >= ? GROUP BY install) l
       ON c.install = l.install AND c.day = l.day ORDER BY c.ts DESC LIMIT 500`
  ).bind(since30).all()).results || [];
  const fb = (await env.DB.prepare("SELECT id, install, ts, version, note, contact FROM feedback ORDER BY ts DESC LIMIT 100")
    .all()).results || [];
  const active7 = latest.filter((r) => r.day >= since7).length;
  const fb7 = fb.filter((f) => f.ts.slice(0, 10) >= since7).length;
  const versions = {};
  for (const r of latest) versions[r.version || "?"] = (versions[r.version || "?"] || 0) + 1;

  let rows = "";
  for (const r of latest) {
    const s = summarize(parse(r.payload));
    const low = s.disk != null && s.floor != null && s.disk < s.floor;
    rows += `<tr><td><a href="/admin/install/${esc(r.install)}">${esc(r.install.slice(0, 8))}</a></td>
<td>${esc(r.day)}</td><td>${esc(r.version)}</td><td>${esc(r.model)}<br><span class="mute">macOS ${esc(r.macos)}, ${esc(r.ram_gb)} GB</span></td>
<td>${s.tight == null ? "-" : esc(s.tight) + "%"}</td><td>${esc(s.slow)}</td><td>${esc(s.did)}${s.freed_gb !== "0.0" ? `<br><span class="mute">${esc(s.freed_gb)} GB disk</span>` : ""}</td>
<td class="${s.errors ? "warn" : ""}">${esc(s.errors)}</td><td class="${low ? "warn" : ""}">${esc(s.disk)} GB</td><td>${esc(s.top)}</td></tr>`;
  }
  let notes = "";
  for (const f of fb) {
    notes += `<tr><td><a href="/admin/feedback/${f.id}">${esc(f.ts.slice(0, 16).replace("T", " "))}</a></td>
<td><a href="/admin/install/${esc(f.install)}">${esc(f.install.slice(0, 8))}</a></td><td>${esc(f.version)}</td>
<td>${esc(f.note.length > 300 ? f.note.slice(0, 300) + "…" : f.note)}${f.contact ? `<br><span class="mute">reply to: ${esc(f.contact)}</span>` : ""}</td></tr>`;
  }
  return page("Guardian beta", `<h1>Guardian beta</h1>
<div class="cards"><div class="card"><b>${latest.length}</b><span class="mute">Macs, last 30 days</span></div>
<div class="card"><b>${active7}</b><span class="mute">checked in, last 7 days</span></div>
<div class="card"><b>${fb7}</b><span class="mute">feedback, last 7 days</span></div>
<div class="card"><b>${Object.entries(versions).map(([v, n]) => `${esc(v)}&nbsp;×${n}`).join(" ") || "-"}</b><span class="mute">versions</span></div></div>
<h2>Feedback</h2><div class="wrap"><table><tr><th>When (UTC)</th><th>Mac</th><th>Version</th><th>Note</th></tr>${notes || '<tr><td colspan="4" class="mute">None yet</td></tr>'}</table></div>
<h2>Each Mac's latest day</h2><div class="wrap"><table><tr><th>Mac</th><th>Day</th><th>Version</th><th>Model</th><th>Tight</th><th>Slow spells</th><th>Guardian acted</th><th>Errors</th><th>Disk free</th><th>Biggest apps</th></tr>
${rows || '<tr><td colspan="10" class="mute">No check-ins yet</td></tr>'}</table></div>
<p class="mute">"Tight": share of the day under memory pressure. "Guardian acted": refreshes, trims and tabs put to sleep.</p>`);
}

async function installPage(env, install) {
  const days = (await env.DB.prepare("SELECT * FROM checkins WHERE install = ? ORDER BY day DESC LIMIT 60")
    .bind(install).all()).results || [];
  const fb = (await env.DB.prepare("SELECT id, ts, note FROM feedback WHERE install = ? ORDER BY ts DESC LIMIT 50")
    .bind(install).all()).results || [];
  let rows = "";
  for (const r of days) {
    const p = parse(r.payload);
    const s = summarize(p);
    const errs = (Array.isArray(p.errors) ? p.errors : []).map((e) => `${esc((e && e.job) || "")} ${esc((e && e.error) || "")}`).join("<br>");
    rows += `<tr><td>${esc(r.day)}</td><td>${esc(r.version)}</td><td>${s.tight == null ? "-" : esc(s.tight) + "%"}</td><td>${esc(s.slow)}</td>
<td>${esc(s.did)}</td><td>${esc(s.disk)} GB</td><td>${esc(s.top)}</td><td class="mute">${errs}</td></tr>`;
  }
  const last = days[0] ? parse(days[0].payload) : {};
  return page(`Mac ${install.slice(0, 8)}`, `<p><a href="/admin">← All Macs</a></p><h1>Mac ${esc(install.slice(0, 8))}</h1>
<p class="mute">${esc(last.model)} · macOS ${esc(last.macos)} · ${esc(last.ram_gb)} GB · ${esc(last.kind)} install · mode ${esc(last.mode)}${last.autopilot ? ", autopilot" : ""}</p>
<h2>Feedback</h2><ul>${fb.map((f) => `<li><a href="/admin/feedback/${f.id}">${esc(f.ts.slice(0, 16).replace("T", " "))}</a> ${esc(f.note.slice(0, 200))}</li>`).join("") || '<li class="mute">None</li>'}</ul>
<h2>Days</h2><div class="wrap"><table><tr><th>Day</th><th>Version</th><th>Tight</th><th>Slow</th><th>Acted</th><th>Disk free</th><th>Biggest apps</th><th>Errors</th></tr>${rows}</table></div>
<h2>Latest summary as sent</h2><pre>${esc(JSON.stringify(last, null, 2))}</pre>`);
}

async function feedbackPage(env, id) {
  const f = await env.DB.prepare("SELECT * FROM feedback WHERE id = ?").bind(id).first();
  if (!f) return new Response("Not found\n", { status: 404 });
  return page(`Feedback ${id}`, `<p><a href="/admin">← All feedback</a></p><h1>Feedback from Mac
<a href="/admin/install/${esc(f.install)}">${esc(f.install.slice(0, 8))}</a></h1>
<p class="mute">${esc(f.ts)} · version ${esc(f.version)}${f.contact ? ` · reply to ${esc(f.contact)}` : ""}</p>
<pre>${esc(f.note)}</pre><h2>Health summary sent with it</h2><pre>${esc(JSON.stringify(parse(f.payload), null, 2))}</pre>`);
}

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json" } });
}
