#!/usr/bin/env python3
"""Tests for slowdown.py: the mark, the trigger, the follow-up, the back-off and the trial.

Everything here runs on made-up readings: no Mac, no clock, no files."""
import unittest
from datetime import datetime, timedelta

import slowdown as sd

LAG = {"swapin_mb_s": 40, "decompress_mb_s": 900, "severe_swapin_mb_s": 100, "severe_decompress_mb_s": 1400}
T0 = datetime(2026, 12, 29, 10, 0, 0).timestamp()


def rd(t, si=2.0, de=50.0, use="ai", level=2, limit=100, load=2.0, front="ChatGPT", by=None):
    return {"ts": T0 + t, "si": si, "de": de, "level": level, "free": 30, "limit": limit, "load": load,
            "use": use, "front": front, "by": by or []}


def series(start, n, step=30, **kw):
    return [rd(start + i * step, **kw) for i in range(n)]


class ReadingTests(unittest.TestCase):
    def test_a_reading_keeps_numbers_and_names_only(self):
        s = {"ts": 5.0, "swapin_mb_s": 61.2, "decompress_mb_s": 700.0, "pressure_level": 2, "pressure_read": True,
             "free_pct": 22, "cpu_speed_limit": 100, "load1": 3.1,
             "blame": [{"key": "ChatGPT", "share": 62, "per_s": 9000}, {"key": "Dropbox", "share": 9},
                       {"key": "Xcode", "share": 3}]}
        r = sd.reading(s, "ai", "Google Chrome")
        self.assertEqual(set(r), {"ts", "si", "de", "level", "free", "limit", "load", "use", "front", "by"})
        self.assertEqual(r["by"], [{"key": "ChatGPT", "share": 62}, {"key": "Dropbox", "share": 9}])
        self.assertEqual(sd.reading(s, "nonsense")["use"], "?")
        self.assertIsNone(sd.reading(dict(s, pressure_read=False))["level"], "a level that was not read is not 'normal'")

    def test_lag_of_one_reading(self):
        self.assertEqual(sd.raw_lag(rd(0), LAG), "none")
        self.assertEqual(sd.raw_lag(rd(0, si=40), LAG), "slow")
        self.assertEqual(sd.raw_lag(rd(0, de=950), LAG), "slow")
        self.assertEqual(sd.raw_lag(rd(0, si=120), LAG), "severe")
        self.assertIsNone(sd.raw_lag(rd(0, si=None), LAG), "no rate is not 'calm'")

    def test_a_window_counts_what_was_measured(self):
        rows = [rd(0), rd(30, si=60), rd(60, si=None, de=None), rd(90, si=130)]
        st = sd.window_stats(rows, T0 - 1, T0 + 90, LAG)
        self.assertEqual((st["n"], st["valid"], st["slow"], st["severe"]), (4, 3, 2, 1))
        self.assertEqual((st["si_max"], st["si"]), (130, 64.0))
        self.assertIsNone(sd.eased(sd.window_stats(rows, T0 + 31, T0 + 60, LAG)), "nothing measured: not 'eased'")
        self.assertIs(sd.eased(sd.window_stats(rows, T0 - 1, T0, LAG)), True)
        self.assertIs(sd.eased(st), False)
        self.assertEqual(sd.window_stats([], 0, 1, LAG), {"n": 0, "valid": 0, "slow": 0, "severe": 0})

    def test_who_is_at_the_mac(self):
        self.assertEqual(sd.use_of(None, True, True), "?", "presence unknown stays unknown, even with an agent busy")
        self.assertEqual(sd.use_of(400, True, True), "away")
        self.assertEqual(sd.use_of(10, True, False), "ai")
        self.assertEqual(sd.use_of(10, False, True), "ai", "editing next to a running agent job is AI work")
        self.assertEqual(sd.use_of(10, False, False), "on")


class MarkTests(unittest.TestCase):
    def test_it_was_this_mac_when_memory_was_being_read_back(self):
        rows = series(-120, 4) + [rd(0, si=62, by=[{"key": "ChatGPT", "share": 45}])]
        ex = sd.explain_mark(rows, T0 + 5, LAG)
        self.assertEqual((ex["verdict"], ex["causes"]), ("local", ["memory"]))
        self.assertIn("62 MB of memory a second was being read back from disk", ex["short"])
        self.assertIn("ChatGPT was behind 45% of it", ex["short"])
        self.assertLessEqual(len(ex["short"]), 230, "it has to fit in a notification")

    def test_squeezing_alone_is_named_as_squeezing(self):
        ex = sd.explain_mark([rd(0, de=1000)], T0 + 5, LAG)
        self.assertEqual(ex["verdict"], "local")
        self.assertIn("unsqueezed", ex["short"])
        self.assertNotIn("read back", ex["short"])

    def test_a_calm_mac_is_called_calm_and_explains_nothing(self):
        ex = sd.explain_mark(series(-90, 4), T0 + 5, LAG)
        self.assertEqual((ex["verdict"], ex["causes"]), ("quiet", []))
        self.assertIn("network or the service", ex["short"])
        self.assertIn("cannot establish why a model reply was slow", ex["long"])
        self.assertLessEqual(len(ex["short"]), 230)

    def test_no_readings_is_unknown_not_calm(self):
        for rows, why in (([], "Guardian has only just started looking"),
                          ([rd(-10, si=None, de=None, level=1)], "cannot be compared"),
                          ([rd(-400)], "only just started")):          # readings too old to describe the minute
            ex = sd.explain_mark(rows, T0, LAG)
            self.assertEqual(ex["verdict"], "unknown", rows)
            self.assertIn(why, ex["short"])
            self.assertIn("cannot say", ex["short"])
        self.assertIn("paused", sd.explain_mark([], T0, LAG, why_missing="Guardian is paused")["short"])

    def test_heat_and_a_queue_count_as_this_mac_too(self):
        hot = sd.explain_mark([rd(0, limit=60)], T0 + 1, LAG)
        self.assertEqual((hot["verdict"], hot["causes"]), ("local", ["heat"]))
        self.assertIn("60% of its speed", hot["short"])
        queue = sd.explain_mark([rd(0, load=20.0)], T0 + 1, LAG, cores=8)
        self.assertEqual((queue["verdict"], queue["causes"]), ("local", ["processor"]))
        self.assertEqual(sd.explain_mark([rd(0, load=12.0)], T0 + 1, LAG, cores=8)["verdict"], "quiet")
        crit = sd.explain_mark([rd(0, si=None, de=None, level=4)], T0 + 1, LAG)
        self.assertEqual((crit["verdict"], crit["causes"]), ("local", ["critical"]),
                         "macOS at critical says enough even before the rates exist")

    def test_only_the_minute_before_counts(self):
        rows = [rd(-200, si=300)] + series(-80, 3)
        self.assertEqual(sd.explain_mark(rows, T0, LAG)["verdict"], "quiet", "three minutes ago is not 'just now'")


class TriggerTests(unittest.TestCase):
    def test_two_slow_readings_in_a_row_during_ai_work(self):
        st = {}
        self.assertFalse(sd.trigger_step(st, rd(0, si=60), LAG))
        self.assertTrue(sd.trigger_step(st, rd(30, si=60), LAG))
        self.assertFalse(sd.trigger_step(st, rd(60, si=60), LAG), "the count starts again after a trigger")
        self.assertFalse(sd.trigger_step(st, rd(90, si=60), LAG), "and not twice inside the cooldown")
        self.assertFalse(sd.trigger_step(st, rd(900, si=60), LAG))
        self.assertTrue(sd.trigger_step(st, rd(930, si=60), LAG), "after the cooldown it can fire again")

    def test_a_calm_missing_or_non_ai_reading_starts_the_count_again(self):
        for breaker in (rd(30), rd(30, si=None), rd(30, si=60, use="on"), rd(30, si=60, use="away"),
                        rd(30, si=60, use="?")):
            st = {}
            sd.trigger_step(st, rd(0, si=60), LAG)
            self.assertFalse(sd.trigger_step(st, breaker, LAG))
            self.assertFalse(sd.trigger_step(st, rd(60, si=60), LAG), breaker)
            self.assertTrue(sd.trigger_step(st, rd(90, si=60), LAG))

    def test_the_trigger_is_decided_by_the_readings_alone(self):
        """Relief, the trial and the settings are not among what it is given, so they cannot move
        it. (That the helper calls it the same way in both conditions is in test_guardian.)"""
        import inspect
        self.assertEqual(list(inspect.signature(sd.trigger_step).parameters),
                         ["state", "r", "lagcfg", "need", "cooldown_s"])
        rows = series(0, 3, si=70) + series(90, 30) + series(990, 3, si=70)
        self.assertEqual([r["ts"] - T0 for st in [{}] for r in rows if sd.trigger_step(st, r, LAG)], [30, 1020])

    def test_a_second_more_or_less_in_the_loop_does_not_move_a_reading_across_a_window_edge(self):
        """Readings really come every 30 to 31 seconds; the windows' edges sit between them."""
        for period in (30.0, 30.4, 31.0):
            rows = [rd(round(i * period, 1), si=70 if i <= 2 else 2.0) for i in range(-4, 24)]
            f = sd.follow_new("trigger", T0, rows, LAG)
            sd.follow_step(f, rows, T0 + 200, LAG)
            sd.follow_step(f, rows, T0 + 700, LAG)
            self.assertEqual((f["at2"]["valid"], f["at2"]["slow"]), (3, 0), period)     # the 3rd, 4th and 5th after
            self.assertEqual(f["at10"]["valid"], 4, period)
            self.assertEqual(sd.follow_verdict(f), "lasted", period)


class FollowTests(unittest.TestCase):
    def follow(self, at2_si, at10_si, before_si=70.0, kind="trigger"):
        rows = (series(-120, 4, si=before_si) + [rd(0, si=before_si)] + series(30, 5, si=at2_si)
                + series(180, 12, si=2.0) + series(540, 4, si=at10_si))
        f = sd.follow_new(kind, T0, rows, LAG, action="tabs-relief")
        stages = [sd.follow_step(f, rows, T0 + t, LAG) for t in (60, 164, 165, 166, 400, 644, 645, 700)]
        return f, stages

    def test_stages_are_filled_once_each_when_their_time_comes(self):
        f, stages = self.follow(2.0, 2.0)
        self.assertEqual(stages, [None, None, "at2", None, None, None, "at10", None])
        self.assertEqual(f["before"]["slow"], 4)
        self.assertEqual((f["at2"]["valid"], f["at2"]["slow"]), (3, 0), "the readings 90, 120 and 150 s after")
        self.assertEqual((f["at10"]["valid"], f["at10"]["slow"]), (4, 0))
        self.assertEqual(f["id"], f"t{int(T0)}")

    def test_verdicts(self):
        self.assertEqual(sd.follow_verdict(self.follow(2.0, 2.0)[0]), "lasted")
        self.assertEqual(sd.follow_verdict(self.follow(2.0, 80.0)[0]), "relapsed")
        self.assertEqual(sd.follow_verdict(self.follow(80.0, 2.0)[0]), "no-change")
        self.assertEqual(sd.follow_verdict(self.follow(2.0, 2.0, before_si=2.0)[0]), "not-slow",
                         "an action taken while it was not slow proves nothing about slowness")
        f, _ = self.follow(2.0, None)
        self.assertEqual(sd.follow_verdict(f), "unknown", "a window with no rates is not a verdict")
        half = sd.follow_new("action", T0, [], LAG)
        self.assertEqual(sd.follow_verdict(half), "unknown")

    def test_a_before_handed_in_is_kept(self):
        f = sd.follow_new("action", T0, series(-120, 5, si=2.0), LAG, before={"n": 4, "valid": 4, "slow": 3, "severe": 0},
                          action="refresh")
        self.assertEqual(f["before"]["slow"], 3, "a refresh takes minutes: its before is from before it started")
        self.assertEqual(f["info"], {"action": "refresh"})


class BackoffTests(unittest.TestCase):
    def o(self, verdict=None, rating=None, **kw):
        return dict({"verdict": verdict, "rating": rating}, **kw)

    def test_what_counts_as_no_benefit(self):
        self.assertTrue(sd.no_benefit(self.o("no-change")))
        self.assertTrue(sd.no_benefit(self.o("relapsed")))
        self.assertFalse(sd.no_benefit(self.o("lasted")))
        self.assertFalse(sd.no_benefit(self.o("not-slow")))
        self.assertFalse(sd.no_benefit(self.o("unknown")), "not measured is not a failure")
        self.assertTrue(sd.no_benefit(self.o("lasted", "same")), "the owner's word beats the measurement")
        self.assertFalse(sd.no_benefit(self.o("no-change", "better")))

    def test_hold_back_grows_and_resets(self):
        self.assertEqual(sd.backoff_hours([]), 0.0)
        self.assertEqual(sd.backoff_hours([self.o("no-change")]), 0.0, "once is not a pattern")
        self.assertEqual(sd.backoff_hours([self.o("no-change"), self.o("relapsed")]), 6.0)
        self.assertEqual(sd.backoff_hours([self.o("no-change")] * 3), 24.0)
        self.assertEqual(sd.backoff_hours([self.o("no-change"), self.o("no-change"), self.o("lasted")]), 0.0)
        self.assertEqual(sd.backoff_hours([self.o("lasted"), self.o("lasted", "worse")]), 24.0, "one 'worse' is a day")
        self.assertEqual(sd.backoff_hours([self.o("lasted"), self.o("lasted", interrupted=True)]), 24.0)
        self.assertEqual(sd.backoff_hours([self.o("lasted", "worse"), self.o("lasted", "better")]), 0.0)


class TrialTests(unittest.TestCase):
    TRIAL = {"start": "2026-12-29", "days": 8}

    def at(self, day, hour=12):
        return (datetime(2026, 12, 29, hour) + timedelta(days=day)).timestamp()

    def test_days_alternate_within_pairs(self):
        conds = [sd.trial_condition(self.TRIAL, self.at(d)) for d in range(-1, 9)]
        self.assertEqual(conds, [None, "baseline", "enabled", "enabled", "baseline", "baseline", "enabled", "enabled",
                                 "baseline", None])
        pairs = [(conds[1 + 2 * p], conds[2 + 2 * p]) for p in range(4)]
        self.assertEqual({p[0] for p in pairs}, {"baseline", "enabled"}, "neither condition always comes first")
        self.assertTrue(all(set(p) == {"baseline", "enabled"} for p in pairs), "every pair has one day of each")

    def test_a_trial_day_runs_from_four_to_four(self):
        self.assertEqual(sd.trial_condition(self.TRIAL, self.at(1, hour=2)), "baseline",
                         "two in the morning still belongs to the evening before")
        self.assertEqual(sd.trial_condition(self.TRIAL, self.at(1, hour=5)), "enabled")
        self.assertIsNone(sd.trial_condition(self.TRIAL, self.at(0, hour=2)), "before the first day began")

    def test_no_trial_or_a_bad_date_is_no_condition(self):
        for trial in ({}, {"start": "", "days": 8}, {"start": "soon", "days": 8}, {"start": "2026-12-29", "days": 0}):
            self.assertIsNone(sd.trial_condition(trial, self.at(1)))

    def test_the_calendar_overrides_the_switch_only_during_the_trial(self):
        on, off = {"relief": {"enabled": True}}, {"relief": {"enabled": False}}
        self.assertTrue(sd.relief_on(on, self.at(0)))
        self.assertFalse(sd.relief_on(dict(on, trial=self.TRIAL), self.at(0)), "a baseline day is off whatever the switch says")
        self.assertTrue(sd.relief_on(dict(off, trial=self.TRIAL), self.at(1)), "an enabled day is on whatever the switch says")
        self.assertFalse(sd.relief_on(dict(off, trial=self.TRIAL), self.at(9)), "afterwards the switch decides again")
        self.assertFalse(sd.relief_on({}, self.at(0)), "off unless turned on")


def row(dt, si="2.0", de="50.0", use="ai", cond="baseline"):
    return [dt.isoformat(timespec="seconds"), "2", "30", "3000", "1500", "2.1", "12.0", "ChatGPT=2000", si, de, "", use, cond]


class ReportTests(unittest.TestCase):
    TRIAL = {"start": "2026-12-29", "days": 4}

    def day_rows(self, day, cond, ai_minutes, slow_minutes, start_hour=10):
        t = datetime(2026, 12, 29, start_hour) + timedelta(days=day)
        out = []
        for i in range(ai_minutes * 2):
            out.append(row(t + timedelta(seconds=30 * i), si="70.0" if i < slow_minutes * 2 else "2.0", cond=cond))
        return out

    def test_time_is_counted_from_the_readings_themselves(self):
        t = datetime(2026, 12, 29, 10)
        rows = [row(t), row(t + timedelta(seconds=30), si="70.0"), row(t + timedelta(seconds=60), si="", de=""),
                row(t + timedelta(seconds=90), use="on"), row(t + timedelta(seconds=120), use="away"),
                row(t + timedelta(seconds=150), use="?"),
                row(t + timedelta(hours=2)),                               # after a hole: one interval, not two hours
                row(t + timedelta(hours=2, seconds=200))]                  # a slow look: capped at two intervals
        m = sd.day_measures(rows, LAG)[("2026-12-29", "baseline")]
        self.assertEqual(m["rows"], 8)
        self.assertEqual(m["ai_s"], 30 + 30 + 30 + 30 + 60)
        self.assertEqual(m["ai_valid_s"], 30 + 30 + 30 + 60, "the reading with no rates is AI time, not measured time")
        self.assertEqual(m["ai_slow_s"], 30)
        self.assertEqual((m["on_s"], m["unknown_s"]), (30 * 4 + 30 + 60, 30))

    def test_old_rows_without_the_new_columns_are_unknown_not_ai(self):
        t = datetime(2026, 12, 29, 10)
        old = [row(t)[:11], row(t + timedelta(seconds=30))[:8]]
        m = sd.day_measures(old, LAG)[("2026-12-29", "")]
        self.assertEqual((m["rows"], m["ai_s"], m["unknown_s"]), (2, 0.0, 60.0))
        self.assertEqual(sd.day_measures([["not a date"], []], LAG), {})

    def test_a_night_session_stays_on_its_day(self):
        t = datetime(2026, 12, 30, 1, 30)
        self.assertIn(("2026-12-29", "baseline"), sd.day_measures([row(t)], LAG))

    def events(self):
        def e(day, kind, cond, hour=11, **f):
            return dict({"ts": (datetime(2026, 12, 29, hour) + timedelta(days=day)).isoformat(), "kind": kind,
                         "cond": cond}, **f)
        return [
            e(0, "mark", "baseline", use="ai", verdict="local"), e(0, "mark", "baseline", use="ai", verdict="quiet"),
            e(0, "mark", "baseline", use="on", verdict="quiet"),
            e(0, "trigger", "baseline"), e(0, "trigger", "baseline"),
            e(0, "outcome", "baseline", of="trigger", stage="at2", eased2=True),
            e(0, "outcome", "baseline", of="trigger", stage="at10", eased2=True, eased10=False),
            e(0, "outcome", "baseline", of="trigger", stage="at10", eased2=False, eased10=True),
            e(0, "rating", "baseline", of="day", value="some"),
            e(0, "overhead", "baseline", cpu_s=36.0, wall_s=3600),
            e(1, "mark", "enabled", use="ai", verdict="local"),
            e(1, "trigger", "enabled"),
            e(1, "relief", "enabled", phase="offered"), e(1, "relief", "enabled", phase="accepted"),
            e(1, "relief", "enabled", phase="done", slept=4), e(1, "relief", "enabled", phase="none-eligible"),
            e(1, "relief", "enabled", phase="declined"),
            e(1, "outcome", "enabled", of="trigger", stage="at10", eased2=True, eased10=True),
            e(1, "outcome", "enabled", of="action", stage="at10", action="tabs-relief", verdict="lasted"),
            e(1, "rating", "enabled", of="action", value="worse"),
            e(1, "rating", "enabled", of="day", value="smooth"),
            e(1, "defer", "enabled", phase="held", job="ledger"), e(1, "defer", "enabled", phase="run", job="ledger"),
            {"kind": "mark"}, {"ts": "junk", "kind": "mark"},                 # damaged lines are skipped
        ]

    def test_events_are_counted_per_day_and_condition(self):
        c = sd.day_events(self.events())
        b, en = c[("2026-12-29", "baseline")], c[("2026-12-30", "enabled")]
        self.assertEqual((b["marks"], b["marks_ai"], b["marks_local"]), (3, 2, 1))
        self.assertEqual((b["triggers"], b["followed"], b["eased2"], b["eased10"]), (2, 2, 1, 0),
                         "calm at ten only counts when it was already calm at two")
        self.assertEqual((b["felt"], b["cpu_s"], b["wall_s"]), (["some"], 36.0, 3600.0))
        self.assertEqual((en["offers"], en["accepted"], en["declined"], en["no_action"]), (1, 1, 1, 1))
        self.assertEqual((en["actions"], en["lasted"], en["worse"], en["deferred"]), (1, 1, 1, 1))

    def table(self, now_day=4, day1=(120, 24), day2=(120, 6), day3=(90, 9), day4=(90, 18)):
        rows = (self.day_rows(0, "baseline", *day1) + self.day_rows(1, "enabled", *day2)
                + self.day_rows(2, "enabled", *day3) + self.day_rows(3, "baseline", *day4))
        now = (datetime(2026, 12, 29, 12) + timedelta(days=now_day)).timestamp()
        return sd.trial_table(self.TRIAL, sd.day_measures(rows, LAG), sd.day_events(self.events()), now), now

    def test_the_table_has_a_row_per_day_so_far_with_raw_numbers(self):
        rows, _ = self.table()
        self.assertEqual([(r["day"], r["cond"], r["pair"], r["done"]) for r in rows],
                         [("2026-12-29", "baseline", 0, True), ("2026-12-30", "enabled", 0, True),
                          ("2026-12-31", "enabled", 1, True), ("2027-01-01", "baseline", 1, True)])
        first = rows[0]
        self.assertEqual((first["ai_h"], first["coverage"], first["slow_min"], first["slow_per_h"]), (2.0, 1.0, 24.0, 12.0))
        self.assertEqual((first["marks"], first["marks_all"], first["marks_per_h"]), (2, 3, 1.0),
                         "marks per AI hour count the marks made during AI work")
        self.assertEqual((first["felt"], first["overhead_pct"], first["usable"]), ("some", 1.0, True))
        self.assertEqual((rows[1]["slow_per_h"], rows[1]["offers"], rows[1]["accepted"]), (3.0, 1, 1))
        early, _ = self.table(now_day=1)
        self.assertEqual([(r["day"], r["done"]) for r in early], [("2026-12-29", True), ("2026-12-30", False)],
                         "today is shown and not yet compared; tomorrow is not shown")

    def test_pairs_subtract_baseline_from_enabled(self):
        rows, _ = self.table()
        pairs = sd.trial_pairs(rows)
        self.assertEqual([(p["pair"], p["usable"], p["first"], p["slow_per_h"]) for p in pairs],
                         [(0, True, "baseline", -9.0), (1, True, "enabled", -6.0)])
        self.assertEqual(pairs[0]["marks_per_h"], -0.5)
        self.assertEqual(pairs[0]["felt"], -1, "smooth after a few stalls")
        self.assertNotIn("felt", pairs[1], "no word from the owner on one of the days: no difference is made up")

    def test_a_thin_or_unfinished_day_is_shown_but_not_compared(self):
        rows, _ = self.table(day2=(10, 1))                      # ten minutes of AI work on day 2
        self.assertFalse(rows[1]["usable"])
        pairs = sd.trial_pairs(rows)
        self.assertEqual((pairs[0]["usable"], pairs[1]["usable"]), (False, True))
        rows, _ = self.table(now_day=3)                         # day 4 is today
        self.assertEqual([p["pair"] for p in sd.trial_pairs(rows)], [0], "a pair is compared when both days are over")

    def test_unmeasured_ai_time_makes_a_day_unusable(self):
        t = datetime(2026, 12, 29, 10)
        rows = [row(t + timedelta(seconds=30 * i), si="" if i % 2 else "2.0", de="" if i % 2 else "50.0")
                for i in range(240)]
        table = sd.trial_table(self.TRIAL, sd.day_measures(rows, LAG), {}, (t + timedelta(days=1)).timestamp())
        self.assertEqual((table[0]["coverage"], table[0]["usable"]), (0.5, False))

    def test_the_verdict_needs_three_pairs_that_agree(self):
        good = lambda d, m=0.0: {"pair": 0, "usable": True, "slow_per_h": d, "marks_per_h": m}     # noqa: E731
        self.assertIn("Inconclusive so far: 2 comparable pairs", sd.trial_verdict([good(-9), good(-6), {"usable": False}]))
        self.assertTrue(sd.trial_verdict([good(-9), good(-6), good(-1)]).startswith("Reduced"))
        self.assertTrue(sd.trial_verdict([good(9), good(6), good(1)]).startswith("Worse"))
        self.assertTrue(sd.trial_verdict([good(-9), good(6), good(-1)]).startswith("Inconclusive: of 3"))
        self.assertTrue(sd.trial_verdict([good(-9, 1.0), good(-6), good(-1)]).startswith("Inconclusive"),
                        "fewer slow minutes but more marks is not 'reduced'")
        self.assertIn("0 comparable pairs", sd.trial_verdict([]))

    def test_the_text_shows_raw_counts_hours_and_the_fixed_definition(self):
        rows, now = self.table()
        text = sd.trial_text(self.TRIAL, rows, sd.trial_pairs(rows), now, LAG)
        self.assertIn("## Slowdown trial (finished (4 days from 2026-12-29))", text)
        self.assertIn("at least 40 MB/s read back from disk or 900 MB/s unsqueezed", text)
        self.assertIn("| 2026-12-29 | off | 2.0 | 100% | 24 | 12.0 | 2 | 1.0 | 2 | 1 of 2 | 0 of 2 |", text)
        self.assertIn("Pair 1 (baseline first), relief on minus off: slow min/h -9.0, marks/h -0.50, felt -1.", text)
        self.assertIn("Pair 2 (enabled first)", text)
        self.assertIn("Inconclusive so far: 2 comparable pairs", text)
        mid, now = self.table(now_day=1)
        self.assertIn("(day 2 of 4, today relief is ON)", sd.trial_text(self.TRIAL, mid, [], now, LAG))
        self.assertIn("2026-12-30 (today)", sd.trial_text(self.TRIAL, mid, [], now, LAG))
        self.assertEqual(sd.trial_text(self.TRIAL, [], [], now, LAG), "")


if __name__ == "__main__":
    unittest.main()
