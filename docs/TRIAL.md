# The slowdown trial

Does Guardian's relief around AI work make an 8 GB Mac stall less while you use ChatGPT,
Claude or Codex? This page says how that is tested. Everything on it was fixed before the
first day, so the numbers cannot be chosen after the fact.

## What is compared

The same Mac, the same Guardian, the same settings. The only thing that changes is whether
**relief** is on:

| | relief off (baseline) | relief on |
|---|---|---|
| Measuring, "It felt slow just now", follow-ups | yes | yes |
| Refreshes, trims, stepping aside (what Guardian already did) | as today | as today |
| Offer to sleep a few unused Chrome tabs when it is slow during AI work | no | yes |
| Heavy disk scans wait for a quiet moment (12 hours at most; the daily tidy-up one day at most) | no | yes |
| Hold back an action that did not help the last times | no | yes |

## The schedule

`guardian trial start` (or **This Mac's Guardian → Start the 8-day slowdown trial…**) runs
eight days from today (from 4 am tomorrow when fewer than eight hours of today are left): off,
on, on, off, off, on, on, off. Every two days are a pair, and which
condition comes first alternates, so "the second day" and "relief on" are never the same
thing. A trial day runs from 4 am to 4 am, so a late night stays with its day. During the
trial the calendar decides; the switch in the menu is ignored and comes back afterwards.

## What is measured

- **AI hours.** Time someone was at the Mac (keyboard or mouse used in the last five minutes)
  with ChatGPT, Claude or an AI conversation in Chrome in front, or while an agent job was
  writing. Counted from the readings themselves, every 30 seconds.
- **Slow minutes per AI hour** (the main number). A reading is slow when at least 40 MB a
  second is being read back from disk, or 900 MB a second is being unsqueezed. These are the
  thresholds Guardian already used; they are written into the diary when the trial starts.
  Only measured AI time counts: a reading with no rates (after a restart or a wake) is neither
  slow nor calm, and a day where less than 80% of AI time was measured is not compared.
- **Marks per AI hour.** How often you clicked **It felt slow just now** during AI work.
- **How typing and switching felt.** One click a day: smooth, a few stalls, often slow.
- **Triggers.** Two slow readings in a row during AI work, at most one per 15 minutes. A
  trigger is counted the same way on days with and without relief, and each one is followed:
  was it calm about two minutes later (the third, fourth and fifth reading after it), and
  still calm at ten? That holds when an offer was
  declined, ignored, or there was nothing safe to do; those are kept, not dropped.
- **Supporting numbers.** Offers made, taken and declined; tabs put to sleep; scans held back;
  memory and disk given back by an action; and Guardian's own processor time. None of these
  is the verdict.

Not used: the count of "slow spells" in the daily table. It is rate-limited (one line per ten
minutes), so it cannot tell two bad minutes from twenty.

## The verdict

`guardian trial report`, and the status page, show every day's raw counts and hours next to
the difference within each pair (relief on minus relief off). A day needs at least half an
hour of measured AI work to be compared. Three comparable pairs are needed before anything is
said. "Reduced" needs every comparable pair to show fewer slow minutes per AI hour and, on
average, no more marks; "worse" needs every pair to show more. Anything else is reported as
inconclusive, in those words.

## What you do during the trial

1. Work as usual.
2. When the Mac stalls, click the shield and **It felt slow just now**. It tells you what this
   Mac was doing in the minute before: struggling, calm, or not measured. A calm Mac cannot say
   why an AI reply was slow; that can be the network or the service.
3. On "on" days, when Guardian offers to sleep unused tabs, say yes or no as you like. Both
   are recorded.
4. If the menu asks **Did … help?**, answer better, same or worse.
5. Once a day, answer **How did typing and switching feel today?**

## What is written down

Numbers, verdicts and app names. No prompt text, no tab titles, no addresses. The Chrome
extension tells Guardian whether the tab in front is an AI conversation as yes or no, never
which one, and reports tabs put to sleep as a count.

## What relief may touch

One thing at a time, and only this: up to five Chrome tabs that have not been in front for ten
minutes go to sleep. They stay in the tab strip and reload on a click. Never the tab in front
of any window, a tab with something typed and not sent, a tab playing sound, a pinned tab, a
tab in a group, a tab still loading, an AI conversation or a call (ChatGPT, Claude, Gemini,
Copilot, Perplexity, Meet, Zoom, Teams, Gmail, Calendar), a tab on the same site as the tab in
front, or a tab the extension knows nothing about. Each tab is looked at again the moment
before it sleeps, and nothing is done once the Mac is no longer slow.

## Stopping

`guardian trial stop`, or the same entry in the menu. What was measured stays in the report;
the day it was stopped on is shown and not compared.
