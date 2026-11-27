async function refresh() {
  const tabs = await chrome.tabs.query({});
  document.getElementById("total").textContent = tabs.length;
  document.getElementById("awake").textContent = tabs.filter(t => !t.discarded).length;
  const now = new Date(), p = n => String(n).padStart(2, "0");   // local day, same key as background.js dayKey()
  const day = `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`;
  const { daily = {}, lastSweep } = await chrome.storage.local.get(["daily", "lastSweep"]);
  const d = daily[day] || { slept: 0, parked: 0 };
  document.getElementById("slept").textContent = d.slept;
  document.getElementById("parked").textContent = d.parked;
  document.getElementById("aside").textContent = d.aside || 0;
  const { guardian } = await chrome.storage.local.get("guardian");
  const fresh = guardian && Date.now() - guardian.at < 3 * 60000;
  document.getElementById("link").textContent =
    !fresh || !guardian.ok ? "Guardian is not answering. Tabs are still tidied on the usual schedule."
    : guardian.lag === "none" ? "Guardian says the Mac is coping. Nothing extra to do."
    : "Guardian says the Mac is struggling. Background tabs go to sleep at once while you are elsewhere.";
  if (lastSweep) {
    const mins = Math.round((Date.now() - lastSweep.at) / 60000);
    document.getElementById("last").textContent = `Last check ${mins} min ago: ${lastSweep.looked} tabs looked at.`;
  }
  const { enabled = true } = await chrome.storage.sync.get("enabled");
  document.getElementById("enabled").checked = enabled;
}

// Whatever the sweep does (throws, answers {error}, or never answers), the button comes back and
// one short line says what went wrong: it must not stay on "Tidying…" for good.
document.getElementById("sweep").addEventListener("click", async () => {
  const b = document.getElementById("sweep"), err = document.getElementById("error");
  b.textContent = "Tidying…"; b.disabled = true; err.textContent = "";
  let timer = null;
  try {
    const s = await Promise.race([
      chrome.runtime.sendMessage({ type: "sweep" }),
      new Promise((_, rej) => { timer = setTimeout(() => rej(new Error("no answer after 20 seconds")), 20000); }),
    ]);
    if (!s) throw new Error("no answer from the extension");
    if (s.error) throw new Error(s.error);
    b.textContent = `Done: ${s.slept} to sleep, ${s.parked} parked`;
  } catch (e) {
    b.textContent = "Tidy up now";
    err.textContent = `Could not tidy up: ${(e && e.message) || e}`;
  } finally {
    if (timer !== null) clearTimeout(timer);
    b.disabled = false;
    refresh();
  }
});
document.getElementById("parked-open").addEventListener("click", async () => {
  // search() returns bookmarks too; the folder is the one without a url
  const root = (await chrome.bookmarks.search({ title: "Guardian Parked" })).find(b => !b.url);
  chrome.tabs.create({ url: root ? `chrome://bookmarks/?id=${root.id}` : "chrome://bookmarks" });
});
document.getElementById("enabled").addEventListener("change", e => chrome.storage.sync.set({ enabled: e.target.checked }));
document.getElementById("options").addEventListener("click", e => { e.preventDefault(); chrome.runtime.openOptionsPage(); });
refresh();
