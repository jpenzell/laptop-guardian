# Guardian for Chrome on the Chrome Web Store

The plan is an **unlisted** listing: only people with the link can find it. It makes installing a
single click ("Add to Chrome") instead of Developer mode and Load unpacked, and Chrome keeps it up
to date by itself. Google reviews every submission. Approval and how long it takes are Google's
decisions.

## What the owner does (once)

1. Register as a Chrome Web Store developer with a Google account (a one-time fee). See
   [developer.chrome.com/docs/webstore/register](https://developer.chrome.com/docs/webstore/register).
2. Upload the package (below) as a new item, fill in the listing from this page, set **Visibility:
   Unlisted**, and submit for review.
3. Once it is approved, send the listing's link (it ends in the item's 32-letter ID). The menu's
   "Add the Chrome extension…" can then open that page instead of the folder steps.

## The package

Only the files Chrome runs, and none of the tests:

```
cd chrome-extension
zip -r ../guardian-for-chrome-$(python3 -c "import json;print(json.load(open('manifest.json'))['version'])").zip \
  manifest.json background.js content.js popup.html popup.js options.html options.js icons
```

## Listing text

**Name:** Guardian for Chrome

**Summary (132 characters at most, the manifest's description):** Puts tabs you are done with to
sleep, never one with unsent typing, and steps aside when Guardian says the Mac is struggling.

**Description:**

> Guardian for Chrome is the browser half of Guardian, a small Mac helper that keeps an older or
> busy Mac responsive.
>
> It puts tabs you have not looked at for a while to sleep. They stay in your tab strip and reload
> when you click them. It never touches the tab in front, pinned tabs, tabs playing sound, sites on
> your never-touch list (Claude, ChatGPT, Gmail, Calendar, Meet and Zoom to start with), or any tab
> where you have typed something and not sent it.
>
> If Guardian is running on your Mac and says memory is very tight while you are working in another
> app, background tabs go to sleep at once instead of after an hour.
>
> Optional, off unless you turn it on: tabs untouched for days are saved into a "Guardian Parked"
> bookmark folder, then closed.
>
> Nothing you type and no address you visit leaves your Mac. The extension talks only to Guardian
> on your own Mac (127.0.0.1), and only in numbers.

**Category:** Productivity (Workflow & Planning).

## Single purpose

Manage idle tabs to keep the Mac responsive: put them to sleep, and (only when turned on) park
them into bookmarks.

## Why each permission

| Permission | Why |
|---|---|
| `tabs` | To see each tab's last use, address and title. The address is checked against the never-touch list. The title and address are saved as a bookmark only when parking is on. |
| `storage` | Settings (sleep after how long, the never-touch list, parking on or off), today's counts, and which tabs have unsent typing. |
| `alarms` | Runs the check every five minutes and the check-in with Guardian every minute. |
| `bookmarks` | Parking only: saves a parked tab into the "Guardian Parked" folder before closing it. Unused while parking is off (the default). |
| Content script on `http://*/*` and `https://*/*`, all frames | Detects that something was typed into a page and not sent, so that tab is never put to sleep or closed. It sends a yes or no and nothing else: never what was typed, never the address. All frames, because editors are often inside an iframe. |
| Host `http://127.0.0.1:47613/*` | Guardian's status page on this Mac only. The extension sends its version and counts of tabs (how many are asleep, in front, pinned, and so on). Guardian answers with how tight memory is. |

No remote code is loaded. The extension makes no requests to any server on the internet.

## Privacy answers (the store's privacy tab)

- **Data collected:** none sent anywhere. Everything stays in Chrome on this Mac, or goes to
  Guardian on the same Mac as counts.
- **Chrome Sync:** settings are kept in `chrome.storage.sync`, so if the user has Chrome Sync on
  they follow the user to their other computers. Parked tabs are ordinary bookmarks, so with
  bookmark sync on they sync too. Both are Chrome's own sync, not ours.
- **Guardian's beta summaries** (the Mac app's optional daily summary and "Send feedback") are sent
  by the Mac app, not by this extension, and only if the user agrees. See
  [PRIVACY.md](PRIVACY.md).
- Certify: not sold, not used for anything but the single purpose, not used for credit.

## For the reviewer

Without Guardian on the Mac the extension still works: idle tabs go to sleep after the chosen time
(Settings: Gentle, Normal or Aggressive). To see it act quickly: Settings > Show advanced > Sleep
after 5 minutes, open a few tabs, switch away for five minutes, and they show as asleep (their
icons dim). The popup shows the counts. Typing into a text box on a tab (without sending) keeps
that tab awake.
