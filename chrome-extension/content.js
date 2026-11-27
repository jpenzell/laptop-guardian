// Guardian for Chrome -- content script, on every http/https page (top frame only).
//
// Putting a tab to sleep (chrome.tabs.discard) throws away anything typed into a form that was
// not sent; parking closes it. So this script tells the background worker when the page has
// unsaved text ({type: "dirty", dirty: true}) and when it no longer does (the form was sent, or
// the page is going away). Only that one bit leaves the page: never what was typed, nor where.
(() => {
  let dirty = false;
  function tell(d) {
    if (d === dirty) return;
    dirty = d;
    // The worker may be asleep (this wakes it) or the extension reloaded (then this throws).
    try { const p = chrome.runtime.sendMessage({ type: "dirty", dirty: d }); if (p && p.catch) p.catch(() => {}); } catch (e) {}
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
  document.addEventListener("input", e => { if (typedInto(e.target)) tell(true); }, true);
  document.addEventListener("submit", () => tell(false), true);
  window.addEventListener("pagehide", () => tell(false));
})();
