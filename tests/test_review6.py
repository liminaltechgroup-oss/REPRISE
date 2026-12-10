"""Behavior contract added after the sixth independent review (findings X1 to X3).

See docs/AUDIT-0.3.md. The reviewer's own reproduction scripts were run against these fixes as well,
and scripts/dev/spell_sweep.py checks every point at which a spell can end.
"""
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from playout import scheduler as s  # noqa: E402
from test_review import T0  # noqa: E402
from test_review5 import Station, episode  # noqa: E402

HOUR = 3600.0


def large_station_in_a_spell(minutes, seed=1):
    """200 one-hour episodes, a 96-hour window, ten normal days, then `minutes` in which nothing plays."""
    names = [f"e{n:03d}" for n in range(200)]
    station = Station(names, [], window_hours=96, seed=seed)
    station.run(240)
    truth = dict(station.aired)
    station.damaged = set(names)
    station.handed.clear()
    kinds = []
    for _ in range(minutes * 6):
        when = station.now
        station.ask()
        name = station.handed[-1]
        kinds.append("E" if name in truth and when - truth[name] < 96 * HOUR else "R")
    return station, truth, kinds


class X1PlayableFilesInsideTheCountRuleTests(unittest.TestCase):
    def mostly_damaged(self, count, good_count, seed):
        names = [f"e{n:02d}" for n in range(count)]
        station = Station(names, [], window_hours=24, seed=seed)
        station.run(72)                                      # three normal days, every file plays
        station.damaged = set(names[:count - good_count])    # then only the last few files play
        station.aired.clear()
        station.run(12)
        station.history.close()
        return station

    def test_one_good_file_of_twelve_still_airs_about_every_hour(self):
        for seed in (1, 2, 3):
            with self.subTest(seed=seed):
                self.assertGreaterEqual(len(self.mostly_damaged(12, 1, seed).aired), 10)

    def test_two_good_files_of_twentyfour_still_air(self):
        for seed in (1, 2):
            with self.subTest(seed=seed):
                station = self.mostly_damaged(24, 2, seed)
                self.assertGreaterEqual(len(station.aired), 10)
                self.assertEqual({name for name, _ in station.aired}, {"e22", "e23"})

    def test_the_count_rule_is_spent_last(self):
        """Inside a spell, an episode of the count rule (the newest airings) is offered only once every
        other episode has had its two offers."""
        names = [f"e{n:02d}" for n in range(12)]
        station = Station(names, [], window_hours=24)
        station.run(72)
        station.damaged = set(names)
        station.handed.clear()
        for _ in range(6):                                   # five ordinary failed picks, then tries
            station.ask()
        floor = frozenset(station.history.recent_ids(s.recent_floor(station.episodes, station.rules)))
        start = len(station.handed)
        for _ in range(60):
            station.ask()
        tries = station.handed[start:]
        first = next(n for n, name in enumerate(tries) if name in floor)
        for name in set(names) - floor:
            self.assertGreaterEqual(station.handed[:start + first].count(name), 2, name)
        station.history.close()


class X2NoRepeatsWhenASpellEndsTests(unittest.TestCase):
    def test_a_long_spell_takes_the_library_in_turn_and_never_repeats_a_file_next(self):
        station, _truth, _kinds = large_station_in_a_spell(180)
        handed = station.handed
        for before, after in zip(handed, handed[1:]):
            self.assertNotEqual(before, after)
        for n in range(len(handed) - 60):
            self.assertGreaterEqual(len(set(handed[n:n + 60])), 55, n)
        station.history.close()

    def test_never_two_episodes_inside_their_window_in_a_row(self):
        """The engine fetches the next episode as one starts, before its report: so after an early
        pick, which may be going on air, the next one is rested."""
        _station, _truth, kinds = large_station_in_a_spell(120)
        text = "".join(kinds)
        self.assertIn("E", text)                             # the spell is long enough to reach them
        self.assertNotIn("EE", text)
        _station.history.close()

    def test_at_most_one_early_airing_wherever_the_spell_ends(self):
        names = [f"e{n:03d}" for n in range(200)]
        station = Station(names, [], window_hours=96)
        station.run(240)
        truth = dict(station.aired)
        station.damaged = set(names)
        for _ in range(195):                                 # just before the first early offers
            station.ask()
        for n in range(30):                                  # every end point over five minutes
            for fetch_first in (False, True):
                with self.subTest(end=n, fetch_first=fetch_first):
                    clone = s.History(":memory:")
                    station.history.conn.backup(clone.conn)
                    rng = random.Random(n)
                    now = station.now
                    first, _ = s.schedule_next(station.episodes, station.rules, clone, now, rng)
                    if fetch_first:
                        second, _ = s.schedule_next(station.episodes, station.rules, clone, now, rng)
                        clone.mark_aired(first.episode.id, now)
                        clone.mark_aired(second.episode.id, now + HOUR)
                    else:
                        clone.mark_aired(first.episode.id, now)
                        second, _ = s.schedule_next(station.episodes, station.rules, clone, now + HOUR, rng)
                    clone.close()
                    self.assertNotEqual(first.episode.id, second.episode.id)
                    early = sum(name in truth and when - truth[name] < 96 * HOUR - 1
                                for name, when in ((first.episode.id, now), (second.episode.id, now + HOUR)))
                    self.assertLessEqual(early, 1)
            station.ask()
        station.history.close()


class X2LastFileNotHandedOutNextTests(unittest.TestCase):
    def test_the_episode_just_handed_out_is_not_handed_out_again_while_others_exist(self):
        """It may be going on air this moment (the engine fetches the next one as it starts). Here it is
        the only rested episode with an offer left; the next pick must still be another."""
        episodes = [episode(name) for name in ("a", "b", "c", "x", "y")]
        by_id = {e.id: e for e in episodes}
        rules = s.Rules(cooldown_hours=3, topic_gap=0)      # count rule: the newest two airings
        history = s.History(":memory:")
        self.addCleanup(history.close)
        for name, when in (("a", T0 - 30 * 86400), ("b", T0 - 30 * 86400 + 1), ("c", T0 - 30 * 86400 + 2),
                           ("x", T0 - 2 * HOUR), ("y", T0 - HOUR)):
            history.record(s.Pick(by_id[name], 1, "normal"), started_at=when, picked_at=when)
            history.mark_aired(name, when)
        now = T0
        for name in ("a", "b", "a", "b", "c"):              # a and b have had their two offers, c one
            history.record(s.Pick(by_id[name], 1, "normal"), started_at=now, picked_at=now, as_try=True)
            now += 10
        pick, _ = s.schedule_next(episodes, rules, history, now, random.Random(1))
        self.assertEqual(pick.episode.id, "x")              # the older of the count rule's two, not c again

    def test_the_file_just_handed_out_is_not_handed_out_again_under_a_new_id(self):
        """The same case with c renamed (same file, new id) just after it was handed out (seventh review, Y3)."""
        episodes = [episode(name) for name in ("a", "b", "c", "x", "y")]
        by_id = {e.id: e for e in episodes}
        rules = s.Rules(cooldown_hours=3, topic_gap=0)
        history = s.History(":memory:")
        self.addCleanup(history.close)
        for name, when in (("a", T0 - 30 * 86400), ("b", T0 - 30 * 86400 + 1), ("c", T0 - 30 * 86400 + 2),
                           ("x", T0 - 2 * HOUR), ("y", T0 - HOUR)):
            history.record(s.Pick(by_id[name], 1, "normal"), started_at=when, picked_at=when)
            history.mark_aired(name, when)
        now = T0
        for name in ("a", "b", "a", "b", "c"):
            history.record(s.Pick(by_id[name], 1, "normal"), started_at=now, picked_at=now, as_try=True)
            now += 10
        renamed = [e for e in episodes if e.id != "c"] + [s.Episode(id="c2", title="c2", file="c.mp4", duration_s=HOUR)]
        pick, _ = s.schedule_next(renamed, rules, history, now, random.Random(1))
        self.assertEqual(pick.episode.id, "x")              # not c2: its file is the one just handed out


class X3SpellRulesPinnedTests(unittest.TestCase):
    def test_each_rested_episode_is_offered_exactly_twice_before_any_early_one(self):
        station, _truth, kinds = large_station_in_a_spell(60)
        first_early = kinds.index("E")
        before = station.handed[:first_early]
        tries = before[5:]                                   # the first five were ordinary picks
        counts = {name: before.count(name) for name in set(tries)}
        self.assertTrue(counts)
        for name, count in counts.items():
            self.assertEqual(count, 2, name)                 # two, not one and not three
        station.history.close()

    def test_a_topic_relaxed_pick_in_a_spell_keeps_its_rules(self):
        """Only a pick that found nothing rested is replaced. One that relaxed the topic rule still
        follows the weights."""
        topic = frozenset({"x"})
        light = dict(topics=topic, weight=1e-9)
        episodes = [s.Episode(id="a", title="a", file="a.mp4", duration_s=HOUR, **light),
                    s.Episode(id="b", title="b", file="b.mp4", duration_s=HOUR, topics=topic, weight=1e9),
                    s.Episode(id="c", title="c", file="c.mp4", duration_s=HOUR, **light),
                    s.Episode(id="d", title="d", file="d.mp4", duration_s=HOUR, **light),
                    s.Episode(id="f", title="f", file="f.mp4", duration_s=HOUR, **light),
                    s.Episode(id="g", title="g", file="g.mp4", duration_s=HOUR, **light)]
        by_id = {e.id: e for e in episodes}
        rules = s.Rules(cooldown_hours=1, topic_gap=1)      # count rule: the newest airing only
        history = s.History(":memory:")
        self.addCleanup(history.close)
        for n, name in enumerate(("a", "b", "c")):
            when = T0 - (30 - n) * 86400
            history.record(s.Pick(by_id[name], 1, "normal"), started_at=when, picked_at=when)
            history.mark_aired(name, when)
        history.record(s.Pick(by_id["c"], 1, "normal"), started_at=T0 - HOUR, picked_at=T0 - HOUR)
        history.mark_aired("c", T0 - HOUR)                   # the newest airing, topic x
        history.record(s.Pick(by_id["d"], 1, "normal"), started_at=T0, picked_at=T0, as_try=True)
        for seed in range(10):
            clone = s.History(":memory:")
            history.conn.backup(clone.conn)
            pick, _ = s.schedule_next(episodes, rules, clone, T0 + 10, random.Random(seed))
            clone.close()
            self.assertEqual(pick.reason, s.REASON_TOPIC_RELAXED)
            self.assertEqual(pick.episode.id, "b")

    def test_a_renamed_file_keeps_its_offers(self):
        """Offers are counted by file as well as by id: a file renamed in mid-spell does not start again."""
        episodes = [episode(name) for name in ("a", "b", "z1", "z2")]
        renamed = s.Episode(id="new", title="new", file="old.mp4", duration_s=HOUR)
        old = s.Episode(id="old", title="old", file="old.mp4", duration_s=HOUR)
        by_id = {e.id: e for e in episodes + [old]}
        rules = s.Rules(cooldown_hours=3, topic_gap=0)      # count rule: the newest two airings
        history = s.History(":memory:")
        self.addCleanup(history.close)
        for n, (name, when) in enumerate((("old", T0 - 30 * 86400), ("a", T0 - 30 * 86400 + 1),
                                          ("b", T0 - 30 * 86400 + 2), ("z1", T0 - 2 * HOUR), ("z2", T0 - HOUR))):
            history.record(s.Pick(by_id[name], 1, "normal"), started_at=when, picked_at=when)
            history.mark_aired(name, when)
        now = T0
        for name in ("old", "old", "a", "b"):                # a spell: old.mp4 twice, a and b once
            history.record(s.Pick(by_id[name], 1, "normal"), started_at=now, picked_at=now, as_try=True)
            now += 10
        pick, _ = s.schedule_next(episodes + [renamed], rules, history, now, random.Random(1))
        self.assertEqual(pick.episode.id, "a")              # not "new": its file has had its two offers


if __name__ == "__main__":
    unittest.main()
