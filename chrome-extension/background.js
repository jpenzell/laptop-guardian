// Guardian for Chrome -- background service worker.
//
// Every few minutes: look at every tab, and
//   * SLEEP  tabs idle longer than `sleepAfterMin`  (chrome.tabs.discard: the tab stays in
//            the strip, memory is freed, it reloads when you click it)
//   * PARK   tabs idle longer than `parkAfterHours` (bookmark it under
//            "Guardian Parked / <date>", then close it). Off unless you turn it on.
// Never: the active tab in each window, pinned tabs, tabs playing sound, tabs on the
// never-touch list (claude.ai and chatgpt.com by default: a conversation may be mid-run),
// a tab where something was typed into a form and not sent (content.js reports those, from
// every frame), or a tab content.js has never reported from at all ("unwatched": open since
// before the extension was added, or on a site whose access you withheld), since nobody could
// tell whether something typed there would be lost.
//
// Idle = time since the tab was last in front: the later of Chrome's tab.lastAccessed (when
// it was last switched TO, Chrome 121+) and the last sweep that saw it active.

const DEFAULTS = {
  enabled: true,
  level: "normal",            // basic mode: gentle | normal | aggressive
  sleepAfterMin: 60,          // advanced overrides
  parkAfterHours: 72,
  parkEnabled: false,         // closing tabs (into bookmarks) only when you turn it on
  neverTouch: ["claude.ai", "chatgpt.com", "chat.openai.com", "meet.google.com", "zoom.us", "mail.google.com", "calendar.google.com"],
  parkFolderName: "Guardian Parked",
  advanced: false,
  stepAside: true,            // when Guardian says the Mac is struggling and Chrome is not in front,
  stepAsideIdleMin: 5,        // sleep background tabs idle this long, at once
  guardianPort: 47613,        // Guardian's status page, on this Mac only (127.0.0.1)
};

const STEP_ASIDE_EVERY_MIN = 5;

// Relief: Guardian (with the owner's yes, or their standing permission) asks for a few unused
// tabs to sleep while it is slow during AI work, Chrome in front or not. It is asked for by
// number only ("up to 5, idle 10 minutes"); which tabs is decided here, and more carefully than
// anywhere else, because the owner is working at this moment.
const RELIEF_MAX = 8;               // never more tabs than this for one request, whatever is asked
const RELIEF_MIN_IDLE = 10;         // minutes; a request may ask for longer, never shorter
// Never for relief, whatever the never-touch list says: a conversation, an agent run or a call
// may be going on in these even when the tab has not been looked at for a while.
const RELIEF_NEVER = ["claude.ai", "chatgpt.com", "chat.openai.com", "gemini.google.com", "copilot.microsoft.com",
                      "perplexity.ai", "meet.google.com", "zoom.us", "teams.microsoft.com", "teams.live.com",
                      "mail.google.com", "calendar.google.com"];
// Where "the tab in front is an AI conversation" is true. Guardian is told yes or no, never which.
const AI_SITES = ["claude.ai", "chatgpt.com", "chat.openai.com", "gemini.google.com", "copilot.microsoft.com", "perplexity.ai"];
const onSite = (host, sites) => sites.some(e => { const d = siteOf(e); return !!d && (host === d || host.endsWith("." + d)); });

const LEVELS = {
  gentle:     { sleepAfterMin: 180, parkAfterHours: 168 },
  normal:     { sleepAfterMin: 60,  parkAfterHours: 72 },
  aggressive: { sleepAfterMin: 20,  parkAfterHours: 24 },
};

async function getSettings() {
  const stored = await chrome.storage.sync.get(DEFAULTS);
  const s = { ...DEFAULTS, ...stored };
  if (!s.advanced) Object.assign(s, LEVELS[s.level] || LEVELS.normal);
  // An emptied list (or one of blank lines) means the standard list, not "touch everything".
  if (!Array.isArray(s.neverTouch) || !s.neverTouch.some(e => siteOf(e))) s.neverTouch = DEFAULTS.neverTouch;
  return s;
}

function hostOf(url) {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return ""; }
}

// A never-touch entry as a bare host: "www.Example.com", "https://example.com/page" and
// "example.com:8080" all mean example.com.
function siteOf(entry) {
  return String(entry).trim().toLowerCase().replace(/^[a-z][a-z0-9+.-]*:\/\//, "")
    .replace(/[\/?#].*$/, "").replace(/:\d+$/, "").replace(/^(\*\.|www\.)/, "");
}

// Local calendar day. (toISOString() is UTC: west of Greenwich "today" would end mid-evening.)
function dayKey(d = new Date()) {
  const p = n => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

// `watched` is { [tabId]: true } for tabs content.js said hello from; null skips that rule.
function untouchable(tab, settings, dirty = {}, watched = null) {
  if (!tab.url || !/^https?:/.test(tab.url)) return "internal";
  if (tab.active) return "active";
  if (tab.incognito) return "private";   // a private tab's address must never end up in bookmarks
  if (tab.pinned) return "pinned";
  if (tab.audible) return "audible";
  const h = hostOf(tab.url);
  if (settings.neverTouch.some(e => { const d = siteOf(e); return d && (h === d || h.endsWith("." + d)); })) return "never-touch";
  if (isDirty(dirty[tab.id])) return "unsaved-form";   // sleeping or parking it would throw the typed text away
  // A tab already asleep holds nothing typed (it reloads from scratch); any other tab must have
  // been seen by content.js, or nobody knows whether it holds a draft.
  if (watched && !tab.discarded && !watched[tab.id]) return "unwatched";
  return null;
}

// What content.js reported, in session storage like seenActive: it survives worker restarts and
// is dropped, with the tab ids, when Chrome quits. Writes are queued so two tabs (or two frames)
// reporting at once cannot lose one.
//   dirtyTabs:   { [tabId]: { [frameId]: true } }  frames with text typed and not sent
//   watchedTabs: { [tabId]: true }                 tabs whose page content.js runs in
let sessionWriting = Promise.resolve();
function sessionUpdate(key, change) {
  const run = sessionWriting.then(async () => {
    const got = await chrome.storage.session.get(key);
    const v = got[key] || {};
    change(v);
    await chrome.storage.session.set({ [key]: v });
  });
  sessionWriting = run.catch(() => {});
  return run;
}
const isDirty = frames => !!frames && (frames === true || Object.keys(frames).length > 0);
function setDirty(tabId, dirty, frameId = 0) {
  return sessionUpdate("dirtyTabs", d => {
    const frames = d[tabId] && d[tabId] !== true ? d[tabId] : {};
    if (dirty) frames[frameId] = true; else delete frames[frameId];
    if (Object.keys(frames).length) d[tabId] = frames; else delete d[tabId];
  });
}
function forgetTab(tabId) {   // closed, or loading a new page: nothing typed, and not yet watched
  return Promise.all([sessionUpdate("dirtyTabs", d => { delete d[tabId]; }),
                      sessionUpdate("watchedTabs", w => { delete w[tabId]; })]);
}
function setWatched(tabId) { return sessionUpdate("watchedTabs", w => { w[tabId] = true; }); }
async function dirtyTabs() {
  const { dirtyTabs = {} } = await chrome.storage.session.get("dirtyTabs");
  return dirtyTabs;
}
async function watchedTabs() {
  const { watchedTabs = {} } = await chrome.storage.session.get("watchedTabs");
  return watchedTabs;
}

// bookmarks.search() returns bookmarks as well as folders: a plain bookmark the user titled
// "Guardian Parked" is not the folder. Only a node with no url is.
async function parkFolder(settings) {
  const today = dayKey();
  const root = (await chrome.bookmarks.search({ title: settings.parkFolderName })).find(b => !b.url);
  const rootId = root ? root.id : (await chrome.bookmarks.create({ title: settings.parkFolderName })).id;
  const kids = await chrome.bookmarks.getChildren(rootId);
  const day = kids.find(k => k.title === today && !k.url);
  return day ? day.id : (await chrome.bookmarks.create({ parentId: rootId, title: today })).id;
}

// Exposed for tests and the popup: runSweep({now, sleepAfterMin, parkAfterHours}) -> stats
// One sweep at a time: a double click on "Tidy up now", or a click during the timed sweep,
// must not bookmark the same tab twice or lose a count.
let sweeping = Promise.resolve();
function runSweep(overrides = {}) {
  const run = sweeping.then(() => sweepOnce(overrides));
  sweeping = run.catch(() => {});
  return run;
}

// Ask Guardian (the helper that watches this Mac) how hard the Mac is struggling. It answers on
// 127.0.0.1 only. No answer means it is not running: carry on exactly as before.
const VERSION = (() => { try { return chrome.runtime.getManifest().version; } catch (e) { return "0"; } })();

// What stepping aside would find if it ran this minute, as counts and nothing else: no address
// or title ever leaves Chrome. On the first evening seven slow spells in a row ended "0 tabs put
// to sleep" and there was no way to tell why; now Guardian's diary says how many tabs were
// asleep already, in a group, on the never-touch list, too recently used, and so on.
async function census(settings, now) {
  const tabs = await chrome.tabs.query({});
  const { seenActive = {} } = await chrome.storage.session.get("seenActive");
  const dirty = await dirtyTabs(), watched = await watchedTabs();
  const c = { tabs: tabs.length };
  for (const tab of tabs) {
    let why = tab.discarded ? "asleep" : untouchable(tab, settings, dirty, watched);
    if (!why && tab.groupId !== undefined && tab.groupId !== -1) why = "grouped";
    if (!why && tab.status === "loading") why = "loading";
    if (!why) {
      const idleMin = (now - Math.max(tab.lastAccessed || now, seenActive[tab.id] || 0)) / 60000;
      why = idleMin >= settings.stepAsideIdleMin ? "ready" : "recent";
    }
    c[why] = (c[why] || 0) + 1;
  }
  return c;
}

// "active.1_grouped.4_tabs.13": letters, digits, dots, dashes and underscores only.
function censusText(c) {
  return Object.keys(c).sort().map(k => `${k}.${c[k]}`).join("_");
}

async function askGuardian(settings, why = "", more = "") {
  try {
    const signal = (typeof AbortSignal !== "undefined" && AbortSignal.timeout) ? AbortSignal.timeout(2500) : undefined;
    // Say which copy of the extension is asking, so Guardian can tell you when Chrome is still
    // running an old one (Chrome only loads a new copy when its reload arrow is clicked).
    const r = await fetch(`http://127.0.0.1:${settings.guardianPort}/status?v=${VERSION}${more}${why ? "&why=" + why : ""}`, { signal, cache: "no-store" });
    if (!r.ok) return null;
    const s = await r.json();
    return s && typeof s.lag === "string" ? s : null;
  } catch (e) { return null; }
}

// Is version a newer than version b? Numbers, not text ("0.10.0" is newer than "0.9.0").
function newer(a, b) {
  const pa = String(a).split(".").map(Number), pb = String(b).split(".").map(Number);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const d = (pa[i] || 0) - (pb[i] || 0);
    if (d) return d > 0;
  }
  return false;
}

// Guardian says which version of this extension is in its folder on this Mac. When that is
// newer than the copy Chrome is running, reload: the same thing as clicking the round arrow on
// chrome://extensions, which nobody remembers to do. Once per version, so a folder that does
// not match (Chrome loaded a different one) can never cause a loop.
async function reloadIfNewerHere(status) {
  const here = status && status.ext;
  if (typeof here !== "string" || !/^\d{1,3}(\.\d{1,3}){1,3}$/.test(here) || !newer(here, VERSION)) return false;
  const { reloadTried } = await chrome.storage.local.get("reloadTried");
  if (reloadTried === here) return false;
  await chrome.storage.local.set({ reloadTried: here });
  try { chrome.runtime.reload(); } catch (e) { return false; }
  return true;
}

async function chromeInFront() {
  try { const w = await chrome.windows.getLastFocused(); return !!(w && w.focused); }
  catch (e) { return true; }      // cannot tell: assume you are here, and do nothing
}

// Is the tab in front, in the window in front, an AI conversation? Yes or no is all that is
// ever said. Cannot tell: no.
async function aiInFront() {
  try {
    const w = await chrome.windows.getLastFocused();
    const tabs = await chrome.tabs.query({});
    const t = tabs.find(x => x.active && (!w || x.windowId === undefined || w.id === undefined || x.windowId === w.id));
    return !!t && onSite(hostOf(t.url), AI_SITES);
  } catch (e) { return false; }
}

// Why relief leaves this tab alone, or null. Everything a timed sweep refuses, plus: a tab in a
// group (an agent may be working there), a tab still loading, the sites in RELIEF_NEVER, any
// tab on the same site as a tab in front (it may be the other half of what you are doing), and
// a tab opened from, or the opener of, a tab in front.
function reliefSkip(tab, settings, dirty, watched, fronts) {
  if (tab.discarded) return "asleep";
  const why = untouchable(tab, settings, dirty, watched);
  if (why) return why;
  if (tab.groupId !== undefined && tab.groupId !== -1) return "grouped";
  if (tab.status === "loading") return "loading";
  const h = hostOf(tab.url);
  if (!h) return "internal";
  if (onSite(h, RELIEF_NEVER)) return "never-touch";
  if (fronts.some(f => hostOf(f.url) === h)) return "same-site";
  if (fronts.some(f => f.id === tab.openerTabId || f.openerTabId === tab.id)) return "related";
  return null;
}

// Minutes since the tab was last in front; null when nobody knows (then it is left alone:
// "unknown" must never read as "idle").
function idleMinutes(tab, seenActive, now) {
  const last = Math.max(tab.lastAccessed || 0, seenActive[tab.id] || 0);
  return last ? (now - last) / 60000 : null;
}

// One relief request: up to request.n tabs, the longest unused first, each one looked at again
// (the tab itself, what is in front, what was typed) the moment before it sleeps. Runs in the
// same queue as the sweeps, so two things never work on the tab strip at once.
function runRelief(request = {}, overrides = {}) {
  const run = sweeping.then(() => reliefOnce(request, overrides));
  sweeping = run.catch(() => {});
  return run;
}

async function reliefOnce(request, overrides) {
  const settings = { ...(await getSettings()), ...overrides };
  const stats = { looked: 0, slept: 0, skipped: {} };
  const skip = why => { stats.skipped[why] = (stats.skipped[why] || 0) + 1; };
  if (!settings.enabled || !settings.stepAside) return stats;      // switched off here: off for Guardian too
  const now = overrides.now || Date.now();
  const n = Math.max(1, Math.min(RELIEF_MAX, Math.floor(Number(request.n)) || 1));
  const idleNeed = Math.max(RELIEF_MIN_IDLE, settings.stepAsideIdleMin, Math.min(Number(request.idle) || 0, 24 * 60));
  const tabs = await chrome.tabs.query({});
  const { seenActive = {} } = await chrome.storage.session.get("seenActive");
  const dirty = await dirtyTabs(), watched = await watchedTabs();
  const fronts = tabs.filter(t => t.active);
  const ready = [];
  for (const tab of tabs) {
    stats.looked++;
    let why = reliefSkip(tab, settings, dirty, watched, fronts);
    const idle = why ? null : idleMinutes(tab, seenActive, now);
    if (!why && idle === null) why = "unknown-idle";
    if (!why && idle < idleNeed) why = "recent";
    if (why) skip(why); else ready.push({ id: tab.id, idle });
  }
  ready.sort((a, b) => b.idle - a.idle);
  for (const pick of ready.slice(0, n)) {
    // Look again: seconds have passed, and the owner is at the keyboard.
    try {
      const tab = await chrome.tabs.get(pick.id);
      const all = await chrome.tabs.query({});
      const seenNow = (await chrome.storage.session.get("seenActive")).seenActive || {};
      const idle = idleMinutes(tab, seenNow, overrides.now || Date.now());
      const why = reliefSkip(tab, settings, await dirtyTabs(), await watchedTabs(), all.filter(t => t.active))
        || (idle === null || idle < idleNeed ? "recent" : null);
      if (why) { skip("changed"); continue; }
      await chrome.tabs.discard(tab.id);
      stats.slept++;
    } catch (e) { skip("error"); }
  }
  if (ready.length > n) stats.skipped.over = ready.length - n;      // safe to sleep, and more than was asked for
  if (stats.slept) {
    const day = dayKey();
    const { daily = {} } = await chrome.storage.local.get("daily");
    const d = daily[day] || { slept: 0, parked: 0 };
    d.slept += stats.slept; d.relief = (d.relief || 0) + stats.slept;
    daily[day] = d;
    await chrome.storage.local.set({ daily });
  }
  await updateBadge();
  return stats;
}

// Once a minute. If the Mac is struggling and you are not in Chrome, Chrome steps aside: the
// background tabs go to sleep now instead of after an hour. Nothing is closed or parked.
async function pulse(overrides = {}) {
  const settings = { ...(await getSettings()), ...overrides };
  const now = overrides.now || Date.now();
  let why = "";
  if (settings.enabled && settings.stepAside) {
    try { why = censusText(await census(settings, now)); } catch (e) { why = ""; }
  }
  // Stepping aside asks every minute. Otherwise (turned off, or the extension paused) it still
  // says hello every ten minutes, so Guardian knows it is installed and does not offer to add it.
  const acting = settings.enabled && settings.stepAside;
  let due = acting;
  if (!acting) {
    const { lastHello = 0 } = await chrome.storage.session.get("lastHello");
    due = now - lastHello >= 10 * 60000;
    if (due) await chrome.storage.session.set({ lastHello: now });
  }
  // A Guardian that said it speaks version 2 is also told whether the tab in front is an AI
  // conversation (yes or no). An older one would drop the whole question over a word it does
  // not know, so it is never sent that word.
  const { guardianSpeaks = 0 } = await chrome.storage.session.get("guardianSpeaks");
  const more = due && acting && guardianSpeaks >= 2 ? `&ai=${(await aiInFront()) ? 1 : 0}` : "";
  const status = due ? await askGuardian(settings, why, more) : null;
  const link = { at: now, ok: !!status, lag: status ? status.lag : null };
  let stats = null;
  if (await reloadIfNewerHere(status)) {
    await chrome.storage.local.set({ guardian: link });
    return { link, stats, reloading: status.ext };
  }
  const speaks = status && Number.isInteger(status.v) ? status.v : 0;
  if (status && speaks !== guardianSpeaks) await chrome.storage.session.set({ guardianSpeaks: speaks });
  // Guardian was put back to an older version since the last question: it dropped this one over
  // the word it does not know. Ask again without it, so it still hears which copy is running.
  if (status && more && speaks < 2) await askGuardian(settings, why);
  const slow = !!status && (status.lag === "slow" || status.lag === "severe");
  // A relief request: carried out once (its number is remembered), only while it is still slow,
  // and answered with two counts even when nothing was safe to sleep.
  const want = status && status.relief;
  if (speaks >= 2 && want && Number.isInteger(want.id) && want.id > 0 && slow) {
    const { reliefDone = 0 } = await chrome.storage.session.get("reliefDone");
    if (want.id !== reliefDone) {
      await chrome.storage.session.set({ reliefDone: want.id });
      const relief = await runRelief(want, overrides);
      link.relief = relief.slept;
      try { await fetch(`http://127.0.0.1:${settings.guardianPort}/status?v=${VERSION}&relief=${want.id}&slept=${relief.slept}&looked=${relief.looked}`, { cache: "no-store" }); }
      catch (e) {}
      await chrome.storage.local.set({ guardian: link });
      return { link, stats, relief };          // one thing at a time: no stepping aside in the same minute
    }
  }
  // Guardian measured that stepping aside did not help the last times: it asks for a rest.
  if (acting && slow && !(status.hold_aside === true) && !(await chromeInFront())) {
    const { lastAside = 0 } = await chrome.storage.session.get("lastAside");
    if (now - lastAside >= STEP_ASIDE_EVERY_MIN * 60000) {
      await chrome.storage.session.set({ lastAside: now });
      stats = await runSweep({ ...overrides, stepAside: true });
      link.steppedAside = stats.slept;
      // Tell Guardian what was just done (two small numbers), so its diary shows Chrome stepping aside.
      try { await fetch(`http://127.0.0.1:${settings.guardianPort}/status?v=${VERSION}&aside=${stats.slept}&looked=${stats.looked}${why ? "&why=" + why : ""}`, { cache: "no-store" }); }
      catch (e) {}
    }
  }
  await chrome.storage.local.set({ guardian: link });
  return { link, stats };
}

async function sweepOnce(overrides) {
  const settings = { ...(await getSettings()), ...overrides };
  const aside = !!overrides.stepAside;
  const stats = { looked: 0, slept: 0, parked: 0, skipped: {} };
  if (!settings.enabled) return stats;
  const now = overrides.now || Date.now();
  const tabs = await chrome.tabs.query({});
  // tab.lastAccessed is when a tab was last switched TO, not when you left it. Remember when
  // each tab was last seen active, so a tab you just left starts its idle clock from then.
  // (Session storage survives worker restarts and is dropped, like tab ids, when Chrome quits.)
  const { seenActive = {} } = await chrome.storage.session.get("seenActive");
  const seen = {};
  for (const tab of tabs) {
    if (tab.active) seen[tab.id] = now;
    else if (seenActive[tab.id]) seen[tab.id] = seenActive[tab.id];
  }
  await chrome.storage.session.set({ seenActive: seen });
  const dirty = await dirtyTabs(), watched = await watchedTabs();
  let folderId = null;
  for (const tab of tabs) {
    stats.looked++;
    let why = untouchable(tab, settings, dirty, watched);
    // Stepping aside is done in a hurry, so it is more careful: a tab in a group was put there
    // by you or by an agent that may be working in it, and a tab still loading is in use.
    if (!why && aside && tab.groupId !== undefined && tab.groupId !== -1) why = "grouped";
    if (!why && aside && tab.status === "loading") why = "loading";
    if (why) { stats.skipped[why] = (stats.skipped[why] || 0) + 1; continue; }
    const idleMin = (now - Math.max(tab.lastAccessed || now, seen[tab.id] || 0)) / 60000;
    if (!aside && settings.parkEnabled && idleMin >= settings.parkAfterHours * 60) {
      try {
        folderId = folderId || await parkFolder(settings);
        await chrome.bookmarks.create({ parentId: folderId, title: tab.title || tab.url, url: tab.url });
        await chrome.tabs.remove(tab.id);
        stats.parked++;
      } catch (e) { stats.skipped.error = (stats.skipped.error || 0) + 1; }
    } else if (idleMin >= (aside ? settings.stepAsideIdleMin : settings.sleepAfterMin) && !tab.discarded) {
      try { await chrome.tabs.discard(tab.id); stats.slept++; }
      catch (e) { stats.skipped.error = (stats.skipped.error || 0) + 1; }
    }
  }
  const day = dayKey();
  const { daily = {} } = await chrome.storage.local.get("daily");
  const d = daily[day] || { slept: 0, parked: 0 };
  d.slept += stats.slept; d.parked += stats.parked;
  if (aside) d.aside = (d.aside || 0) + stats.slept;
  daily[day] = d;
  for (const k of Object.keys(daily)) if (k < dayKey(new Date(Date.now() - 14 * 86400000))) delete daily[k];
  await chrome.storage.local.set({ daily, lastSweep: { at: Date.now(), ...stats, aside } });
  await updateBadge();
  return stats;
}

async function updateBadge() {
  const tabs = await chrome.tabs.query({});
  const awake = tabs.filter(t => !t.discarded).length;
  await chrome.action.setBadgeText({ text: String(tabs.length) });
  await chrome.action.setBadgeBackgroundColor({ color: awake > 60 ? "#c0392b" : awake > 30 ? "#e67e22" : "#2c7a4b" });
}

function ensureAlarms() {
  chrome.alarms.create("sweep", { periodInMinutes: 5 });
  chrome.alarms.create("pulse", { periodInMinutes: 1 });
}
chrome.runtime.onInstalled.addListener(() => { ensureAlarms(); updateBadge(); });
chrome.runtime.onStartup.addListener(ensureAlarms);
// Chrome can lose an extension's alarms (a crash, a restored session, a profile that was open
// before Chrome restarted) without sending either event above. Then nothing ever wakes this
// worker on a schedule again: the badge still counts tabs, so it looks alive, but no tab is put
// to sleep and Guardian never hears from it. So every time the worker starts, for any reason,
// put back whichever alarm is missing. One that exists is left alone, so its clock is not reset.
async function restoreAlarms() {
  try {
    for (const [name, minutes] of [["sweep", 5], ["pulse", 1]]) {
      if (!(await chrome.alarms.get(name))) chrome.alarms.create(name, { periodInMinutes: minutes });
    }
  } catch (e) {}
}
restoreAlarms();
chrome.alarms.onAlarm.addListener(a => {
  if (a.name === "sweep") runSweep();
  else if (a.name === "pulse") pulse();
});
chrome.tabs.onCreated.addListener(updateBadge);
chrome.tabs.onRemoved.addListener(updateBadge);
// A closed tab, or one navigating to a new page, has no unsaved text any more; the new page
// says hello again once content.js runs in it (and never does where it cannot run).
chrome.tabs.onRemoved.addListener(tabId => { forgetTab(tabId); });
chrome.tabs.onUpdated.addListener((tabId, info) => { if (info && info.status === "loading") forgetTab(tabId); });
// Every message gets an answer, {error} included: a popup waiting on one must never hang.
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  const answer = p => { p.then(reply, e => reply({ error: (e && e.message) || String(e) })); return true; };
  if (msg && msg.type === "sweep") return answer(runSweep(msg.overrides || {}));
  if (msg && msg.type === "badge") return answer(updateBadge().then(() => true));
  if (msg && msg.type === "pulse") return answer(pulse(msg.overrides || {}));
  if (msg && msg.type === "dirty" && sender && sender.tab) return answer(setDirty(sender.tab.id, !!msg.dirty, sender.frameId || 0).then(() => true));
  // Only the page itself (frame 0) vouches for the tab: an iframe running is not the page running.
  if (msg && msg.type === "hello" && sender && sender.tab && !sender.frameId) return answer(setWatched(sender.tab.id).then(() => true));
});

self.runSweep = runSweep;
self.runRelief = runRelief;
self.pulse = pulse;
self.getSettings = getSettings;
