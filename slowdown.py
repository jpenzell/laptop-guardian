#!/usr/bin/env python3
"""Guardian: was it slow just now, and did what Guardian did about it help?

Bookkeeping only: no macOS calls, no files, no clocks of its own. guardian.py hands it one
reading per look and asks it questions, so every rule here can be tested with made-up readings.

Four things live here:

  * the mark. "It felt slow just now" explains the minute before the click from the readings
    this Mac already had: it was this Mac ("local"), this Mac was quiet ("quiet"), or there are
    no readings to say ("unknown"). A quiet Mac cannot say why an AI reply was slow.
  * the trigger. One fixed definition of "it is slow while AI work is going on", the same whether
    relief is on or off, so what follows can be compared.
  * the follow-up. After a trigger or an action: how it was before, about two minutes later, and
    about ten minutes later. Memory given back is a supporting number, never the verdict.
  * the trial. Which days run with relief on and which without, and the table that compares them.

What is recorded is numbers and app names. No prompt text, no tab titles, no addresses.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

LAG = {"none": 0, "slow": 1, "severe": 2}

# Windows, in seconds after the trigger or the action. A reading's rates are measured over about
# the minute before it, so "two minutes later" starts a good minute in. Follow-ups start at a
# reading's own time and readings come about every 30 seconds, so the edges sit between
# readings (75 is between the second and the third), not on one: a second more or less in the
# loop must not decide whether a reading counts.
BEFORE_S = 120
AT2 = (75, 165)
AT10 = (525, 645)
MARK_WINDOW_S = 90          # the readings that describe "the minute before the click"

USES = ("ai", "on", "away", "?")


# --------------------------------------------------------------------------
# Readings
# --------------------------------------------------------------------------

def reading(sample: dict, use: str = "?", front: str = "") -> dict:
    """The few numbers of one look that say how the Mac felt. `use`: 'ai' (the owner is at the
    Mac and AI work is going on), 'on' (at the Mac, no AI work), 'away', or '?' (cannot tell)."""
    blame = sample.get("blame") or []
    return {"ts": sample.get("ts") or 0.0,
            "si": sample.get("swapin_mb_s"), "de": sample.get("decompress_mb_s"),
            "level": sample.get("pressure_level") if sample.get("pressure_read", True) else None,
            "free": sample.get("free_pct"), "limit": sample.get("cpu_speed_limit"), "load": sample.get("load1"),
            "use": use if use in USES else "?", "front": front or "",
            "by": [{"key": b.get("key"), "share": b.get("share")} for b in blame[:2]]}


def raw_lag(r: dict, lagcfg: dict):
    """'severe', 'slow' or 'none' from this one reading, with no steadying; None when the rates
    are missing (the first look after a start or a wake)."""
    si, de = r.get("si"), r.get("de")
    if si is None or de is None:
        return None
    if si >= lagcfg["severe_swapin_mb_s"] or de >= lagcfg["severe_decompress_mb_s"]:
        return "severe"
    if si >= lagcfg["swapin_mb_s"] or de >= lagcfg["decompress_mb_s"]:
        return "slow"
    return "none"


def window_stats(readings, start: float, end: float, lagcfg: dict) -> dict:
    """What the readings in (start, end] say. `valid` counts those with rates; `slow` those of
    them at 'slow' or worse. Means and peaks only exist when something was measured."""
    rows = [r for r in readings if start < r["ts"] <= end]
    lagged = [(r, raw_lag(r, lagcfg)) for r in rows]
    valid = [(r, lv) for r, lv in lagged if lv is not None]
    out = {"n": len(rows), "valid": len(valid), "slow": sum(1 for _r, lv in valid if lv != "none"),
           "severe": sum(1 for _r, lv in valid if lv == "severe")}
    if valid:
        si = [r["si"] for r, _ in valid]
        de = [r["de"] for r, _ in valid]
        out.update(si=round(sum(si) / len(si), 1), de=round(sum(de) / len(de), 1),
                   si_max=round(max(si), 1), de_max=round(max(de), 1))
    for key, name, pick in (("level", "level_max", max), ("free", "free_min", min),
                            ("limit", "limit_min", min), ("load", "load_max", max)):
        vals = [r[key] for r in rows if r.get(key) is not None]
        if vals:
            out[name] = pick(vals)
    return out


def eased(stats: dict):
    """True: measured, and nothing slow. False: measured, and still slow. None: not measured."""
    if not stats or not stats.get("valid"):
        return None
    return stats["slow"] == 0


# --------------------------------------------------------------------------
# Who is using the Mac, for what
# --------------------------------------------------------------------------

def use_of(idle_s, ai_front: bool, agent_busy: bool, away_s: float = 300.0) -> str:
    """'away' when nobody has touched the Mac for `away_s`; 'ai' when someone is there and an AI
    app or conversation is in front or an agent job is running; 'on' when someone is there and
    neither is true; '?' when presence cannot be read."""
    if idle_s is None:
        return "?"
    if idle_s >= away_s:
        return "away"
    return "ai" if (ai_front or agent_busy) else "on"


# --------------------------------------------------------------------------
# The mark: "It felt slow just now"
# --------------------------------------------------------------------------

def explain_mark(readings, now: float, lagcfg: dict, cores: int = 8, why_missing: str = "") -> dict:
    """Explain the minute before a click. Returns {'verdict', 'short', 'long', 'stats', 'causes'}.

    'local':   this Mac was measurably struggling (memory shuffled fast, macOS critical, the
               processor held back to cool down, or more work queued than it has cores).
    'quiet':   it was measured and none of that was happening. That clears this Mac; it does not
               explain a slow reply, which can be the network or the AI service.
    'unknown': no usable readings (just started, just woke, or paused)."""
    st = window_stats(readings, now - MARK_WINDOW_S, now, lagcfg)
    rows = [r for r in readings if now - MARK_WINDOW_S < r["ts"] <= now]
    last = rows[-1] if rows else {}
    causes = []
    if st.get("valid"):
        if st["slow"]:
            causes.append("memory")
    if st.get("level_max", 1) >= 4:
        causes.append("critical")
    if st.get("limit_min", 100) < 90:
        causes.append("heat")
    if st.get("load_max", 0) >= 2 * max(1, cores):
        causes.append("processor")
    base = {"stats": st, "causes": causes, "front": last.get("front", ""), "use": last.get("use", "?")}
    if not st.get("valid") and not causes:
        why = why_missing or ("Guardian has only just started looking" if not st["n"] else
                              "the first readings after a start or a wake cannot be compared with anything")
        return dict(base, verdict="unknown",
                    short=f"Marked. Guardian has no readings for the minute before ({why}), so it cannot say "
                          "whether this Mac was the cause.",
                    long=f"No usable readings in the last {MARK_WINDOW_S} seconds: {why}. The moment is marked; "
                         "nothing can be concluded from it either way.")
    by = next((b for r in reversed(rows) for b in r.get("by") or [] if b.get("key") and (b.get("share") or 0) >= 30),
              None)
    who = f" {by['key']} was behind {by['share']}% of it." if by else ""
    if causes:
        bits = []
        if "memory" in causes:
            if st["si_max"] >= lagcfg["swapin_mb_s"]:
                bits.append(f"{st['si_max']:.0f} MB of memory a second was being read back from disk "
                            f"(Guardian counts {lagcfg['swapin_mb_s']} as slow)")
            else:
                bits.append(f"{st['de_max']:.0f} MB of memory a second was being unsqueezed "
                            f"(Guardian counts {lagcfg['decompress_mb_s']} as slow)")
        if "critical" in causes and "memory" not in causes:
            bits.append("macOS had memory at its critical level")
        if "heat" in causes:
            bits.append(f"macOS was holding the processor at {st['limit_min']}% of its speed to cool down")
        if "processor" in causes:
            bits.append(f"more work was queued than the processor has cores for (load {st['load_max']:.0f} on {cores})")
        text = "; ".join(bits)
        return dict(base, verdict="local",
                    short=f"Marked. It was this Mac: in the minute before, {text}.{who}",
                    long=f"In the {MARK_WINDOW_S} seconds before the click: {text}.{who} "
                         f"({st['slow']} of {st['valid']} readings were at 'slow' or worse.)")
    tight = " macOS did call memory tight, but it was not being moved." if st.get("level_max", 1) >= 2 else ""
    return dict(base, verdict="quiet",
                short=f"Marked. This Mac looked calm in the minute before: {st['si_max']:.0f} MB a second read back "
                      f"from disk (slow starts at {lagcfg['swapin_mb_s']}). A slow AI reply can also be the "
                      "network or the service, which Guardian cannot see.",
                long=f"In the {MARK_WINDOW_S} seconds before the click nothing local was observed: at most "
                     f"{st['si_max']:.0f} MB/s read back from disk and {st['de_max']:.0f} MB/s unsqueezed, in "
                     f"{st['valid']} readings.{tight} A quiet Mac cannot establish why a model reply was slow.")


# --------------------------------------------------------------------------
# The trigger: one definition of "slow during AI work", relief on or off
# --------------------------------------------------------------------------

def trigger_step(state: dict, r: dict, lagcfg: dict, need: int = 2, cooldown_s: float = 900.0) -> bool:
    """Feed one reading. True the moment `need` readings in a row were slow (or worse) while the
    owner was at the Mac doing AI work, and no trigger fired in the last `cooldown_s`. A reading
    that is missing, calm, or not during AI work starts the count again."""
    lv = raw_lag(r, lagcfg)
    if r.get("use") == "ai" and lv in ("slow", "severe"):
        state["run"] = state.get("run", 0) + 1
    else:
        state["run"] = 0
    if state["run"] >= need and r["ts"] - state.get("last", 0.0) >= cooldown_s:
        state["last"] = r["ts"]
        state["run"] = 0
        return True
    return False


# --------------------------------------------------------------------------
# Follow-ups: before, about two minutes after, about ten minutes after
# --------------------------------------------------------------------------

def follow_new(kind: str, t0: float, readings, lagcfg: dict, before: dict = None, **info) -> dict:
    """Start watching what happens after a trigger or an action at t0. `before` may be handed in
    when the action itself took minutes (a refresh): the before is from before it started."""
    return {"id": f"{kind[:1]}{int(t0)}", "kind": kind, "t0": t0,      # the caller makes the id unique if need be
            "before": before if before is not None else window_stats(readings, t0 - BEFORE_S, t0, lagcfg),
            "at2": None, "at10": None, "info": dict(info)}


def follow_step(f: dict, readings, now: float, lagcfg: dict):
    """Fill in the two-minute and ten-minute windows when their time has come. Returns 'at2' or
    'at10' the one time each is filled, else None."""
    if f["at2"] is None and now >= f["t0"] + AT2[1]:
        f["at2"] = window_stats(readings, f["t0"] + AT2[0], f["t0"] + AT2[1], lagcfg)
        return "at2"
    if f["at2"] is not None and f["at10"] is None and now >= f["t0"] + AT10[1]:
        f["at10"] = window_stats(readings, f["t0"] + AT10[0], f["t0"] + AT10[1], lagcfg)
        return "at10"
    return None


def follow_verdict(f: dict) -> str:
    """'not-slow'  it was not slow before, so responsiveness has nothing to say
       'lasted'    slow before, calm at two minutes and still calm at ten
       'relapsed'  calm at two minutes, slow again at ten
       'no-change' still slow at two minutes
       'unknown'   one of the windows was not measured"""
    b, a2, a10 = f.get("before") or {}, f.get("at2"), f.get("at10")
    if not b.get("valid") or a2 is None or a10 is None:
        return "unknown"
    if not b["slow"]:
        return "not-slow"
    e2, e10 = eased(a2), eased(a10)
    if e2 is None or e10 is None:
        return "unknown"
    if not e2:
        return "no-change"
    return "lasted" if e10 else "relapsed"


def no_benefit(outcome: dict) -> bool:
    """The owner's word beats the measurement; without it, the measurement decides."""
    rating = outcome.get("rating")
    if rating in ("same", "worse"):
        return True
    if rating == "better":
        return False
    return outcome.get("verdict") in ("no-change", "relapsed")


def backoff_hours(outcomes) -> float:
    """How long to hold a kind of action back, from its outcomes oldest first. One 'worse' from
    the owner, or one interrupted task, is a day. Two in a row without lasting benefit is six
    hours, three is a day. Anything that helped starts the count again."""
    outcomes = list(outcomes)
    if not outcomes:
        return 0.0
    if outcomes[-1].get("rating") == "worse" or outcomes[-1].get("interrupted"):
        return 24.0
    run = 0
    for o in reversed(outcomes):
        if not no_benefit(o):
            break
        run += 1
    return 24.0 if run >= 3 else 6.0 if run == 2 else 0.0


# --------------------------------------------------------------------------
# The trial: which days run with relief on
# --------------------------------------------------------------------------

FLIP_HOUR = 4       # a trial day runs 4 am to 4 am, so an evening that runs past midnight stays one day


def trial_day(ts: float) -> date:
    return (datetime.fromtimestamp(ts) - timedelta(hours=FLIP_HOUR)).date()


def trial_index(trial: dict, ts: float):
    """Which day of the trial `ts` falls on (0-based), or None outside it (never started, over,
    or stopped by the owner: then the switch decides again at once)."""
    if (trial or {}).get("stopped"):
        return None
    try:
        start = date.fromisoformat(str((trial or {}).get("start") or ""))
    except ValueError:
        return None
    i = (trial_day(ts) - start).days
    return i if 0 <= i < int((trial or {}).get("days") or 0) else None


def trial_condition(trial: dict, ts: float):
    """'baseline' or 'enabled' for that moment, or None outside the trial. Days go off, on, on,
    off, off, on, on, off...: every two days are a pair, and the order within the pair alternates,
    so "the second day of a pair" and "relief on" are never the same thing."""
    i = trial_index(trial, ts)
    if i is None:
        return None
    return "baseline" if i % 4 in (0, 3) else "enabled"


def relief_on(cfg: dict, ts: float) -> bool:
    """During the trial the calendar decides; outside it, the owner's switch."""
    cond = trial_condition(cfg.get("trial") or {}, ts)
    if cond is not None:
        return cond == "enabled"
    return bool((cfg.get("relief") or {}).get("enabled"))


# --------------------------------------------------------------------------
# The report: the numbers that were fixed before the trial started
# --------------------------------------------------------------------------

def _num(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def day_measures(rows, lagcfg: dict, interval: float = 30.0) -> dict:
    """Per (trial day, condition): seconds of AI work at the Mac, how much of that was measured,
    and how much of the measured part was slow. `rows` are samples.tsv rows (split on tabs),
    oldest first: ts[0], swap-in[8], decompress[9], use[11], condition[12]. Each row stands for
    the time since the row before it, capped at two intervals; after a hole, for one interval."""
    out, prev = {}, None
    for parts in rows:
        try:
            ts = datetime.fromisoformat(parts[0]).timestamp()
        except (ValueError, IndexError):
            continue
        dt = interval if prev is None or ts - prev > 300 or ts <= prev else min(ts - prev, 2 * interval)
        prev = ts
        use = parts[11] if len(parts) > 11 else "?"
        cond = parts[12] if len(parts) > 12 else ""
        d = out.setdefault((trial_day(ts).isoformat(), cond),
                           {"rows": 0, "ai_s": 0.0, "ai_valid_s": 0.0, "ai_slow_s": 0.0, "on_s": 0.0, "unknown_s": 0.0})
        d["rows"] += 1
        if use == "?":
            d["unknown_s"] += dt
        if use in ("ai", "on"):
            d["on_s"] += dt
        if use != "ai":
            continue
        d["ai_s"] += dt
        lv = raw_lag({"si": _num(parts[8]) if len(parts) > 8 else None,
                      "de": _num(parts[9]) if len(parts) > 9 else None}, lagcfg)
        if lv is None:
            continue
        d["ai_valid_s"] += dt
        if lv != "none":
            d["ai_slow_s"] += dt
    return out


def day_events(events) -> dict:
    """Per (trial day, condition): marks, triggers and how they went, actions, the owner's word."""
    out = {}
    for e in events:
        kind = e.get("kind")
        if kind not in ("mark", "trigger", "outcome", "rating", "overhead", "relief", "defer"):
            continue
        try:
            ts = datetime.fromisoformat(e["ts"]).timestamp()
        except (KeyError, TypeError, ValueError):
            continue
        d = out.setdefault((trial_day(ts).isoformat(), e.get("cond") or ""),
                           {"marks": 0, "marks_ai": 0, "marks_local": 0, "triggers": 0, "eased2": 0, "eased10": 0,
                            "followed": 0, "offers": 0, "accepted": 0, "declined": 0, "no_action": 0,
                            "actions": 0, "lasted": 0, "worse": 0, "deferred": 0, "felt": [],
                            "cpu_s": 0.0, "wall_s": 0.0})
        if kind == "mark":
            d["marks"] += 1
            d["marks_ai"] += 1 if e.get("use") == "ai" else 0
            d["marks_local"] += 1 if e.get("verdict") == "local" else 0
        elif kind == "trigger":
            d["triggers"] += 1
        elif kind == "outcome" and e.get("of") == "trigger" and e.get("stage") == "at10":
            d["followed"] += 1
            d["eased2"] += 1 if e.get("eased2") else 0
            d["eased10"] += 1 if (e.get("eased2") and e.get("eased10")) else 0
        elif kind == "outcome" and e.get("of") == "action" and e.get("stage") == "at10":
            d["actions"] += 1
            d["lasted"] += 1 if e.get("verdict") == "lasted" else 0
        elif kind == "relief":
            phase = e.get("phase")
            if phase == "offered":
                d["offers"] += 1
            elif phase == "accepted":
                d["accepted"] += 1
            elif phase in ("declined", "ignored"):
                d["declined"] += 1
            elif phase == "none-eligible":
                d["no_action"] += 1
        elif kind == "rating":
            if e.get("of") == "day" and e.get("value") in ("smooth", "some", "often"):
                d["felt"].append(e["value"])
            elif e.get("value") == "worse":
                d["worse"] += 1
        elif kind == "overhead":
            d["cpu_s"] += float(e.get("cpu_s") or 0)
            d["wall_s"] += float(e.get("wall_s") or 0)
        elif kind == "defer" and e.get("phase") == "held":
            d["deferred"] += 1
    return out


FELT = {"smooth": 0, "some": 1, "often": 2}
MIN_AI_HOURS = 0.5          # a day with less AI work than this is shown, not compared
MIN_COVERAGE = 0.8


def trial_table(trial: dict, measures: dict, counts: dict, now: float) -> list:
    """One row per trial day so far: the schedule's condition, the measured numbers, and whether
    the day can be compared (enough AI work, enough of it measured)."""
    rows = []
    try:
        start = date.fromisoformat(str((trial or {}).get("start") or ""))
    except ValueError:
        return rows
    today = trial_day(now)
    try:            # stopped early: the days up to then are shown; the day it was stopped is not compared
        stopped = date.fromisoformat(str(trial.get("stopped") or ""))
    except ValueError:
        stopped = None
    for i in range(int((trial or {}).get("days") or 0)):
        day = start + timedelta(days=i)
        if day > today or (stopped and day > stopped):
            break
        cond = "baseline" if i % 4 in (0, 3) else "enabled"
        key = (day.isoformat(), cond)
        m = measures.get(key) or {}
        c = counts.get(key) or {}
        ai_h = m.get("ai_s", 0.0) / 3600
        valid_h = m.get("ai_valid_s", 0.0) / 3600
        cover = (m.get("ai_valid_s", 0.0) / m["ai_s"]) if m.get("ai_s") else None
        slow_min = m.get("ai_slow_s", 0.0) / 60
        felt = c.get("felt") or []
        rows.append({
            "i": i, "day": day.isoformat(), "cond": cond, "pair": i // 2, "done": day < today and not (stopped and day >= stopped),
            "ai_h": round(ai_h, 2), "valid_h": round(valid_h, 2),
            "coverage": None if cover is None else round(cover, 2),
            "slow_min": round(slow_min, 1),
            "slow_per_h": round(slow_min / valid_h, 1) if valid_h > 0 else None,
            "marks": c.get("marks_ai", 0), "marks_all": c.get("marks", 0),
            "marks_per_h": round(c.get("marks_ai", 0) / ai_h, 2) if ai_h > 0 else None,
            "triggers": c.get("triggers", 0), "followed": c.get("followed", 0),
            "eased2": c.get("eased2", 0), "eased10": c.get("eased10", 0),
            "offers": c.get("offers", 0), "accepted": c.get("accepted", 0), "declined": c.get("declined", 0),
            "no_action": c.get("no_action", 0), "actions": c.get("actions", 0), "lasted": c.get("lasted", 0),
            "worse": c.get("worse", 0), "deferred": c.get("deferred", 0),
            "felt": felt[-1] if felt else None,
            "overhead_pct": round(100 * c["cpu_s"] / c["wall_s"], 2) if c.get("wall_s") else None,
            "usable": ai_h >= MIN_AI_HOURS and cover is not None and cover >= MIN_COVERAGE,
        })
    return rows


def trial_pairs(rows: list) -> list:
    """Finished pairs where both days can be compared: enabled minus baseline for each measure."""
    out = []
    by_pair = {}
    for r in rows:
        by_pair.setdefault(r["pair"], {})[r["cond"]] = r
    for p in sorted(by_pair):
        b, e = by_pair[p].get("baseline"), by_pair[p].get("enabled")
        if not b or not e or not (b["done"] and e["done"]):
            continue
        if not (b["usable"] and e["usable"]):
            out.append({"pair": p, "usable": False, "days": [b["day"], e["day"]]})
            continue
        d = {"pair": p, "usable": True, "days": [b["day"], e["day"]],
             "first": "baseline" if b["i"] < e["i"] else "enabled",
             "slow_per_h": round(e["slow_per_h"] - b["slow_per_h"], 1),
             "marks_per_h": round(e["marks_per_h"] - b["marks_per_h"], 2)}
        if b["felt"] and e["felt"]:
            d["felt"] = FELT[e["felt"]] - FELT[b["felt"]]
        out.append(d)
    return out


def trial_verdict(pairs: list) -> str:
    """The sentence the trial is allowed to end on. Fixed before the first day: fewer than three
    comparable pairs is inconclusive whatever they show; with three or more, the direction has to
    be the same in all of them for slow minutes per AI hour, and the owner's marks must not point
    the other way."""
    good = [p for p in pairs if p.get("usable")]
    if len(good) < 3:
        return (f"Inconclusive so far: {len(good)} comparable pair{'s' if len(good) != 1 else ''} of days "
                "(three are needed before anything is said).")
    lower = sum(1 for p in good if p["slow_per_h"] < 0)
    higher = sum(1 for p in good if p["slow_per_h"] > 0)
    marks = sum(p["marks_per_h"] for p in good)
    if lower == len(good) and marks <= 0:
        return f"Reduced: slow minutes per AI hour were lower with relief on in all {len(good)} pairs, and marks did not rise."
    if higher == len(good) and marks >= 0:
        return f"Worse: slow minutes per AI hour were higher with relief on in all {len(good)} pairs."
    return (f"Inconclusive: of {len(good)} comparable pairs, {lower} were lower with relief on and {higher} higher "
            f"(marks per AI hour, summed difference {marks:+.2f}).")


def trial_text(trial: dict, rows: list, pairs: list, now: float, lagcfg: dict) -> str:
    """The trial as plain text for the status page and `guardian trial report`."""
    if not rows:
        return ""
    cond = trial_condition(trial, now)
    idx = trial_index(trial, now)
    days = int(trial.get("days") or 0)
    head = (f"day {idx + 1} of {days}, today relief is {'ON' if cond == 'enabled' else 'OFF'}" if idx is not None
            else f"stopped on {trial['stopped']} (started {trial.get('start')})" if trial.get("stopped")
            else f"finished ({days} days from {trial.get('start')})")
    lines = [f"## Slowdown trial ({head})", "",
             "Fixed before day 1. Slow: a reading with at least "
             f"{lagcfg['swapin_mb_s']} MB/s read back from disk or {lagcfg['decompress_mb_s']} MB/s unsqueezed. "
             "AI hours: time someone was at the Mac with an AI app or conversation in front or an agent job "
             "running. Slow min/h is per measured AI hour. A trigger is two slow readings in a row during AI "
             "work, at most one per 15 minutes, counted the same with relief on or off.", "",
             "| day | relief | AI h | measured | slow min | slow min/h | marks | marks/h | triggers | calm at 2 min | "
             "still calm at 10 | offers | taken | actions | lasted | deferred scans | felt | Guardian's CPU |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    show = lambda v, f="{}": "-" if v is None else f.format(v)      # noqa: E731
    for r in rows:
        lines.append(
            f"| {r['day']}{'' if r['done'] else ' (not a whole day)' if trial.get('stopped') else ' (today)'} | {'on' if r['cond'] == 'enabled' else 'off'} | "
            f"{r['ai_h']:.1f} | {show(None if r['coverage'] is None else round(100 * r['coverage']), '{}%')} | "
            f"{r['slow_min']:.0f} | {show(r['slow_per_h'])} | {r['marks']} | {show(r['marks_per_h'])} | "
            f"{r['triggers']} | {r['eased2']} of {r['followed']} | {r['eased10']} of {r['followed']} | "
            f"{r['offers']} | {r['accepted']} | {r['actions']} | {r['lasted']} | {r['deferred']} | "
            f"{show(r['felt'])} | {show(r['overhead_pct'], '{}%')} |")
    lines.append("")
    for p in pairs:
        if not p["usable"]:
            lines.append(f"- Pair {p['pair'] + 1} ({p['days'][0]}, {p['days'][1]}): not compared "
                         f"(under {MIN_AI_HOURS} AI hours on one of the days, or under "
                         f"{round(100 * MIN_COVERAGE)}% of it measured).")
            continue
        felt = f", felt {p['felt']:+d}" if "felt" in p else ""
        lines.append(f"- Pair {p['pair'] + 1} ({p['first']} first), relief on minus off: slow min/h "
                     f"{p['slow_per_h']:+.1f}, marks/h {p['marks_per_h']:+.2f}{felt}.")
    lines.append(f"- {trial_verdict(pairs)}")
    return "\n".join(lines) + "\n"
