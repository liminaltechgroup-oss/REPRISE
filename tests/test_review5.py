"""Behavior contract added after the fifth independent review (findings V1 to V3).

See docs/AUDIT-0.3.md. The reviewer's own reproduction scripts were run against these fixes as well.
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

HOUR = 3600.0


def episode(name, seconds=HOUR):
    return s.Episode(id=name, title=name, file=f"{name}.mp4", duration_s=seconds)


class Station:
    """A real scheduler and history, and an engine that cannot play some of the files."""

    def __init__(self, good, damaged, window_hours, seed=1):
        self.episodes = [episode(name) for name in good + damaged]
        self.damaged = set(damaged)
        self.rules = s.Rules(cooldown_hours=window_hours, topic_gap=0)
        self.history = s.History(":memory:")
        self.rng = random.Random(seed)
        self.now = T0
        self.aired, self.handed = [], []

    def ask(self):
        """The engine asks for an episode. A good one airs for its length; a damaged one costs 10 s."""
        pick, _ = s.schedule_next(self.episodes, self.rules, self.history, self.now, self.rng)
        name = pick.episode.id
        self.handed.append(name)
        if name in self.damaged:
            self.now += 10
            return
        self.history.mark_aired(name, self.now)
        self.aired.append((name, self.now))
        self.now += pick.episode.duration_s

    def run(self, hours):
        end = self.now + hours * HOUR
        while self.now < end:
            self.ask()


class V1BadFilesDoNotHoldTheStreamTests(unittest.TestCase):
    def test_new_damaged_episodes_on_a_small_station_do_not_stop_the_good_ones(self):
        good = [f"good{n:02d}" for n in range(12)]
        station = Station(good, [], window_hours=24)
        station.run(30)                                      # a small station in ordinary life
        station.episodes += [episode(f"new{n}") for n in range(6)]       # six new episodes, all damaged
        station.damaged = {f"new{n}" for n in range(6)}
        station.aired.clear()
        station.handed.clear()
        station.run(6)
        self.assertGreaterEqual(len(station.aired), 5)       # about one good episode an hour, as before
        self.assertGreater(len(set(station.handed[-60:])), 3)             # not one file again and again
        station.history.close()

    def test_a_library_that_is_mostly_damaged_still_airs_what_plays(self):
        for seed in range(6):
            with self.subTest(seed=seed):
                names = [f"e{n:02d}" for n in range(12)]
                station = Station(names[:4], names[4:], window_hours=24, seed=seed)
                station.run(6)
                self.assertGreaterEqual(len(station.aired), 5)
                self.assertEqual({name for name, _ in station.aired}, set(names[:4]))
                station.history.close()

    def test_a_rested_episode_that_failed_is_offered_again_before_any_resting_one(self):
        """The other side: a large library after a spell in which every file failed (a disk
        that came back). The truly rested episodes go first, although each has a try against it."""
        names = [f"e{n:03d}" for n in range(200)]
        station = Station(names, [], window_hours=96)
        station.run(240)
        last_real = dict(station.aired)
        station.damaged = set(names)                         # the disk fails: nothing plays
        for _ in range(180):
            station.ask()
        station.damaged = set()                              # and comes back
        station.aired.clear()
        station.run(96)
        for name, when in station.aired:
            if name in last_real:
                self.assertGreaterEqual(when - last_real[name], 96 * HOUR - 1, name)
            last_real[name] = when
        station.history.close()

    def test_in_a_spell_each_rested_episode_is_offered_in_turn_and_twice_at_most(self):
        names = [f"e{n:03d}" for n in range(200)]
        station = Station(names, [], window_hours=96)
        station.run(240)
        resting = {name for name, when in dict(station.aired).items() if station.now - when < 96 * HOUR}
        station.damaged = set(names)
        station.handed.clear()
        for _ in range(190):
            station.ask()
        self.assertFalse(set(station.handed) & resting)      # nobody inside the window is offered yet
        for name in set(station.handed):
            self.assertLessEqual(station.handed.count(name), 2, name)
        for n in range(len(station.handed) - 20):
            window = station.handed[n:n + 20]
            self.assertEqual(len(set(window)), 20, n)        # never the same file twice close together
        station.history.close()

    def test_the_second_look_keeps_the_count_rule(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        episodes = [episode(f"e{n}") for n in range(8)]
        rules = s.Rules(cooldown_hours=3, topic_gap=0)       # the count rule covers the last 3 airings
        for n, name in enumerate(("e0", "e1", "e2", "e3")):
            history.record(s.Pick(episodes[n], 1, "normal"), started_at=T0 + n * HOUR, picked_at=T0 + n * HOUR)
            history.mark_aired(name, T0 - 30 * 86400 + n)    # stamped by a clock a month slow: all look rested
        now = T0 + 4 * HOUR
        for n in (0, 0, 4, 5, 6, 7):                         # a spell: every episode outside the last three fails
            history.record(s.Pick(episodes[n], 1, "normal"), started_at=now, picked_at=now, as_try=True)
            now += 10
        for seed in range(10):
            clone = s.History(":memory:")
            history.conn.backup(clone.conn)
            pick, _ = s.schedule_next(episodes, rules, clone, now, random.Random(seed))
            clone.close()
            # e1 to e3 look rested by their stamps and have no try against them, but they are the
            # last three airings. e0 has had its two offers. e4 is the one tried longest ago.
            self.assertEqual(pick.episode.id, "e4")


class V2OneGapBreaksTheRunTests(unittest.TestCase):
    def history_with(self, picks):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        first = episode("first")
        history.record(s.Pick(first, 1, "normal"), started_at=T0, picked_at=T0)
        history.mark_aired("first", T0)
        for n, (when, seconds) in enumerate(picks):
            history.record(s.Pick(episode(f"p{n}", seconds), 1, "normal"), started_at=when, picked_at=when)
        return history

    def test_lost_reports_with_one_damaged_file_among_them_are_not_tries(self):
        # Hourly episodes air with their reports lost; one damaged file is skipped after 10 s.
        times = [T0 + HOUR, T0 + 2 * HOUR, T0 + 2 * HOUR + 10, T0 + 3 * HOUR + 10, T0 + 4 * HOUR + 10]
        history = self.history_with([(when, HOUR) for when in times])
        self.assertFalse(history.retrying(T0 + 5 * HOUR + 10))
        self.assertFalse(history.retrying(T0 + 4 * HOUR + 20))            # even right after the newest pick

    def test_it_takes_five_fast_picks(self):
        history = self.history_with([(T0 + 100 + 10 * n, HOUR) for n in range(4)])
        self.assertFalse(history.retrying(T0 + 140))         # four failed picks: the fifth is still a pick
        history.record(s.Pick(episode("p4"), 1, "normal"), started_at=T0 + 140, picked_at=T0 + 140)
        self.assertTrue(history.retrying(T0 + 150))          # the sixth is a try

    def test_an_episode_a_little_shorter_than_its_catalog_length_is_not_a_retry(self):
        # Five 60-minute entries whose files really run 54 minutes, reports lost: gaps of 0.9 lengths.
        history = self.history_with([(T0 + n * 0.9 * HOUR, HOUR) for n in range(1, 6)])
        self.assertFalse(history.retrying(T0 + 6 * 0.9 * HOUR))

    def test_the_shortest_episode_sets_the_pace_not_the_longest(self):
        # Five 20-minute episodes air with their reports lost; a 3-hour special is waiting behind them.
        picks = [(T0 + 1200 * n, 1200.0) for n in range(1, 5)] + [(T0 + 6000, 3 * HOUR)]
        history = self.history_with(picks)
        self.assertFalse(history.retrying(T0 + 7200))


if __name__ == "__main__":
    unittest.main()
