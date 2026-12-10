# What Guardian sends, and when

Guardian runs on your Mac and keeps its diary there. Only two things ever leave the Mac for
Guardian's own server, and both are your choice:

1. **Send feedback…** (under *This Mac's Guardian* in the shield's menu). You type a note and,
   if you want a reply, your email address. Before anything is sent Guardian shows you, word for
   word, what it will send (the **Show what is sent** button). It goes only when you click **Send**.
   A note always carries the same summary described below, so the maker can see what your Mac was
   doing, even if you said no to the daily summary.
2. **A daily health summary**, only if you said yes when Guardian asked, or ticked *Share an
   anonymous daily health summary* in the same menu. Untick it and nothing more is sent.

## What is in a summary

- A random id made on your Mac the first time (`~/.config/guardian/install-id`). It is not
  derived from anything about you or your Mac; it only tells one Mac's days from another's.
- Guardian's version, whether it was installed from the app or from source, your Mac's model
  identifier (for example `Mac14,2`), macOS version, processor type and memory size.
- Guardian's settings: its mode, autopilot, and how each AI app may be refreshed.
- Yesterday's numbers: how often Guardian looked, how much of the day memory was tight, slow
  spells, refreshes, trims, tabs put to sleep, disk space freed or moved, notifications, restarts
  and errors.
- Free disk space and swap, the five biggest apps **by name and size** (for example
  "ChatGPT 3.6 GB"), the apps most often named as using the most memory, the kinds of items
  under "Needs a look" (for example "disk-low", never their titles, which can name a drive or
  folder), and why an AI app was last not refreshed.
- The kind of each recent error and which part of Guardian it came from (for example
  "archive: CalledProcessError"), never the error's message, which can hold file names.

## What is never sent

File names, folder contents, documents, browser tabs or history, conversation text from any AI
app, your account name, your Mac's name, your location or IP-based identity beyond what any web
request carries. Guardian does not track you across Macs and has no account system.

"Anonymous" has one limit: if you add your email address to a feedback note, the maker can link
that note, and your Mac's random id with its other summaries, to you.

## Where it goes

To a small server Guardian's maker runs on Cloudflare (`server/` in this repository holds its
whole code). Only the maker can read it. To have your Mac's data removed, send feedback asking
for it (the id is included automatically) or email the address on the Guardian release page.
Summaries are kept for the length of the beta and deleted when it ends.
