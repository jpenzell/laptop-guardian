// Guardian for Chrome -- content script, on every http/https page and in every frame of it
// (an editor embedded in an iframe is a frame of its own, about:blank and srcdoc ones included).
//
// Putting a tab to sleep (chrome.tabs.discard) throws away anything typed into a form that was
// not sent; parking closes it. So this script tells the background worker:
//   {type: "hello", dirty}      the page has this script running (the top frame says so when it
//                               starts and again whenever you leave the tab). A tab that never
//                               said hello (open before the extension was added, or on a site
//                               whose access you withheld) is left alone: nobody is watching it.
//   {type: "dirty", dirty}      this frame has unsaved text, or no longer has.
// Only those bits leave the page: never what was typed, nor where.
//
// Unsaved text is kept per form: sending one form (a search box, say) clears only what was typed
// into that form, not a half-written message in another. Text typed outside any form (most chat
// boxes and rich editors) only counts as gone when the page itself goes away.
(() => {
  const TOP = window === window.top;
  const pending = new Set();   // forms with unsent text in them; `null` stands for "outside any form"
  let dirty = false;
  function post(m) {
    // The worker may be asleep (this wakes it) or the extension reloaded (then this throws).
    try { const p = chrome.runtime.sendMessage(m); if (p && p.catch) p.catch(() => {}); } catch (e) {}
  }
  function tell() {
    const d = pending.size > 0;
    if (d === dirty) return;
    dirty = d;
    post({ type: "dirty", dirty: d });
  }
  const NOT_TEXT = ["checkbox", "radio", "button", "submit", "reset", "file", "hidden", "range", "color", "image"];
  function typedInto(el) {
    if (!el || !el.tagName) return false;
    const tag = el.tagName.toLowerCase();
    if (tag === "textarea") return true;
    if (tag === "input") return !NOT_TEXT.includes(String(el.type || "text").toLowerCase());
    return !!el.isContentEditable;
  }
  // Capture phase: an `input` event is seen even if the page stops it from bubbling.
  document.addEventListener("input", e => {
    if (!typedInto(e.target)) return;
    pending.add(e.target.form || null);
    tell();
  }, true);
  const formDone = e => { if (e.target && pending.delete(e.target)) tell(); };
  document.addEventListener("submit", formDone, true);
  document.addEventListener("reset", formDone, true);
  window.addEventListener("pagehide", () => { pending.clear(); tell(); });
  if (TOP) {
    post({ type: "hello" });
    // Leaving the tab is when a sweep could next look at it: say hello again, so a page that
    // changed itself without a reload (most web apps) is still known to be watched.
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") post({ type: "hello" }); });
  }
})();
