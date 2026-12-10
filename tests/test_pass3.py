"""Behavior contract added by the third audit pass.

Part 1: mistakes a person can make in the files, and failures of the machine, must be caught by name.
Part 2: a simulated engine drives the real scheduler and history through thousands of random
        events (restarts, lost reports, damaged files, bumpers) while three promises are checked.
"""
import contextlib
import io
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playout import prep, watchdog as w  # noqa: E402
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
NOW = T0


def make_station(folder, count=3):
    root = Path(folder)
    (root / "library").mkdir()
    (root / "media").mkdir()
    (root / "media" / "standby.mp4").write_bytes(b"x")
    lines = []
    for n in range(count):
        (root / "library" / f"e{n}.mp4").write_bytes(b"x")
        lines.append(f"- id: e{n}\n  file: e{n}.mp4\n  duration_s: 600\n")
    (root / "catalog.yaml").write_text("".join(lines), encoding="utf-8")
    (root / "config.yaml").write_text("cooldown_hours: 0.1\npaths:\n  library_root: library\n", encoding="utf-8")
    return root / "config.yaml"


def run_cli(module, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = module.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


class MisspellingTests(unittest.TestCase):
    def test_a_misspelled_setting_is_an_error_not_a_silent_default(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            config.write_text("cooldown_hour: 48\npaths:\n  library_root: library\n", encoding="utf-8")
            with self.assertRaises(s.ConfigError) as caught:
                s.load_settings(config)
            self.assertIn("cooldown_hour", str(caught.exception))
            config.write_text("cooldown_hours: 48\npaths:\n  libary_root: library\n", encoding="utf-8")
            with self.assertRaises(s.ConfigError) as caught:
                s.load_settings(config)
            self.assertIn("libary_root", str(caught.exception))

    def test_the_example_config_loads(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "config.yaml"
            config.write_text((ROOT / "config.example.yaml").read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(s.load_settings(config).rules, s.Rules())
            self.assertEqual(prep.load_format(config), prep.DEFAULT_FORMAT)

    def test_a_misspelled_catalog_field_is_an_error(self):
        good = {"id": "a", "file": "a.mp4", "duration_s": 60}
        for field in ("enable", "weigth", "topic", "sponsor_cut"):
            with self.subTest(field=field), self.assertRaises(s.ConfigError) as caught:
                s.parse_catalog([dict(good, **{field: False})])
            self.assertIn(field, str(caught.exception))
        self.assertEqual(len(s.parse_catalog([dict(good, notes="anything a person wants to jot down")])), 1)
        made = prep.make_entry("a", "A", "a.mp4", 60)
        self.assertEqual(len(s.parse_catalog([made])), 1)        # what prep writes always loads

    def test_two_episodes_may_not_share_a_file(self):
        with self.assertRaises(s.ConfigError) as caught:
            s.parse_catalog([{"id": "a", "file": "same.mp4", "duration_s": 60},
                             {"id": "b", "file": "same.mp4", "duration_s": 60}])
        self.assertIn("same.mp4", str(caught.exception))
        self.assertIn("episode a", str(caught.exception))


class StationCheckTests(unittest.TestCase):
    def test_missing_standby_clip_fails_the_check(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            self.assertIn("3 playable episodes", s.check_station(config))
            history = s.History(s.load_settings(config).history_path)
            self.assertEqual(history.conn.execute("SELECT COUNT(*) FROM plays").fetchone()[0], 0)   # check left no row
            history.close()
            (Path(folder) / "media" / "standby.mp4").unlink()
            with self.assertRaises(s.ConfigError) as caught:
                s.check_station(config)
            self.assertIn("standby clip missing", str(caught.exception))

    @unittest.skipIf(os.geteuid() == 0, "root can write anywhere, so this cannot be shown as root")
    def test_history_that_cannot_be_written_fails_the_check(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            state = Path(folder) / "state"
            state.mkdir()
            state.chmod(0o500)
            try:
                with self.assertRaises(s.ConfigError) as caught:
                    s.check_station(config)
                self.assertIn("cannot be written", str(caught.exception))
            finally:
                state.chmod(0o700)
            self.assertIn("3 playable", s.check_station(config))
            database = state / "history.db"                         # now a history file that is read-only
            self.assertTrue(database.is_file())
            database.chmod(0o400)
            try:
                with self.assertRaises(s.ConfigError) as caught:
                    s.check_station(config)
                self.assertIn("cannot be written", str(caught.exception))
            finally:
                database.chmod(0o600)

    def test_next_says_files_are_missing_when_that_is_the_problem(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            for item in (Path(folder) / "library").iterdir():
                item.unlink()
            code, out, err = run_cli(s, "--config", config, "next")
            self.assertEqual((code, out), (2, ""))
            self.assertIn("none of the enabled episodes has its file", err)


class PrepConfigTests(unittest.TestCase):
    def test_prep_reports_a_broken_catalog_or_config_plainly(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            catalog = Path(folder) / "catalog.yaml"
            catalog.write_text("- id: a\n  file: [unclosed\n", encoding="utf-8")
            with self.assertRaises(s.ConfigError):
                prep.catalog_ids_and_files(catalog)
            config.write_text("format: [unclosed\n", encoding="utf-8")
            with self.assertRaises(s.ConfigError):
                prep.load_format(config)
            config.write_text("format: 12\n", encoding="utf-8")
            with self.assertRaises(s.ConfigError):
                prep.load_format(config)
            code, _out, err = run_cli(prep, "--config", config, "standby", "/nonexistent/master.mov")
            self.assertEqual(code, 2)
            self.assertIn("prep: error:", err)


class AlertTextTests(unittest.TestCase):
    def test_a_config_problem_is_reported_as_one_short_line(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            self.assertIsNone(w.station_problem(config))
            (Path(folder) / "catalog.yaml").write_text("- id: e1\n  file: [unclosed\n", encoding="utf-8")
            problem = w.station_problem(config)
            self.assertIn("invalid YAML", problem)
            self.assertNotIn("\n", problem)
            long_name = "x" * 500                                # an error message far over the limit
            (Path(folder) / "catalog.yaml").write_text(
                f"- id: e1\n  file: e1.mp4\n  duration_s: 60\n  {long_name}: 1\n", encoding="utf-8")
            with self.assertRaises(s.ConfigError) as caught:
                s.check_station(config)
            self.assertGreater(len(str(caught.exception)), w.MAX_PROBLEM_CHARS)
            self.assertEqual(len(w.station_problem(config)), w.MAX_PROBLEM_CHARS)


class YouTubeUnknownTests(unittest.TestCase):
    def test_a_check_that_can_never_get_an_answer_is_reported(self):
        alerts, calls = [], []
        watch = w.Watch(grace_s=300, container_state=lambda: (True, NOW - 9000),
                        run_docker=lambda action: (calls.append(action), (0, ""))[1],
                        station_problem=lambda: None, heartbeat=lambda: NOW + 99999,
                        alert=alerts.append, log=lambda m: None, youtube=lambda: None)
        for minute in range(w.UNKNOWN_BEFORE_ALERT - 1):
            watch.step(NOW + 60 * minute)
        self.assertEqual(alerts, [])
        watch.step(NOW + 60 * w.UNKNOWN_BEFORE_ALERT)
        self.assertEqual(len(alerts), 1)
        self.assertIn("Cannot ask YouTube", alerts[0])
        watch.step(NOW + 60 * w.UNKNOWN_BEFORE_ALERT + 60)
        self.assertEqual(len(alerts), 1)                    # once an hour, not every minute
        self.assertEqual(calls, [])                         # never a restart for "unknown"
        watch.youtube = lambda: True
        watch.step(NOW + 5000)
        watch.youtube = lambda: None
        for minute in range(w.UNKNOWN_BEFORE_ALERT - 1):
            watch.step(NOW + 9000 + 60 * minute)
        self.assertEqual(len(alerts), 1)                    # an answer in between starts the count over


class HeartbeatSkipTests(unittest.TestCase):
    def test_skipped_picks_do_not_hide_the_long_episode_on_air(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        long_one = s.Episode(id="long", title="l", file="l", duration_s=5400.0)
        short = [s.Episode(id=f"s{n}", title="s", file=f"s{n}", duration_s=600.0) for n in range(3)]
        history.record(s.Pick(long_one, 1, "normal"), started_at=T0, picked_at=T0)
        history.mark_aired("long", T0)
        for n, episode in enumerate(short):                 # fetched ahead; the first two cannot be played
            history.record(s.Pick(episode, 1, "normal"), started_at=T0 + 5400, picked_at=T0 + 1 + n)
        self.assertGreaterEqual(history.heartbeat(), T0 + 5400)


class SimulatedEngine:
    """Plays the part of the engine against the real scheduler and history."""

    BUMPER_S = 300.0

    def __init__(self, seed, damaged_found_at_fetch):
        self.rng = random.Random(seed)
        count = self.rng.randint(30, 70)
        topics = ["a", "b", "c", "d", "e", "f"]
        self.episodes = [s.Episode(id=f"e{n}", title=f"E{n}", file=f"e{n}.mp4",
                                   duration_s=self.rng.uniform(600, 5400),
                                   topics=frozenset(self.rng.sample(topics, self.rng.randint(0, 2))))
                         for n in range(count)]
        hours = sum(e.duration_s for e in self.episodes) / 3600.0
        self.rules = s.Rules(cooldown_hours=self.rng.uniform(0.1, 0.3) * hours, topic_gap=self.rng.choice([0, 1, 2]))
        self.history = s.History(":memory:")
        self.damaged_found_at_fetch = damaged_found_at_fetch
        self.t = T0
        self.truth: dict = {}          # episode id -> real start times
        self.problems: list = []

    def pick(self):
        pick, _planned = s.schedule_next(self.episodes, self.rules, self.history, self.t, self.rng)
        if pick.reason == s.REASON_COOLDOWN_EXHAUSTED:
            self.problems.append(f"cooldown exhausted at {self.t - T0:.0f}")
        return pick.episode

    def fetch(self):
        """Fetch the next episode; a damaged file noticed at fetch time is skipped at once."""
        episode = self.pick()
        while self.damaged_found_at_fetch and self.rng.random() < 0.05:
            episode = self.pick()
        return episode

    def start(self, episode):
        times = self.truth.setdefault(episode.id, [])
        if times and self.t - times[-1] < self.rules.cooldown_hours * 3600.0 - 1e-6:    # no tolerance
            self.problems.append(f"{episode.id} aired {self.t - times[-1]:.0f} s after its last airing")
        times.append(self.t)
        if self.rng.random() >= 0.03:                      # 3 percent of on-air reports are lost
            if not self.history.mark_aired(episode.id, self.t):
                self.problems.append(f"no waiting pick for {episode.id}")

    def run(self, steps):
        self.history.drop_unaired(self.t)
        on_air = self.pick()
        self.start(on_air)
        waiting = self.fetch()
        for _ in range(steps):
            if self.rng.random() < 0.06:                   # engine dies mid-episode and comes back
                self.t += self.rng.uniform(1, on_air.duration_s)
                self.t += self.rng.choice([0.0, self.rng.uniform(5, 900)])
                self.history.drop_unaired(self.t)
                on_air = self.pick()
            else:                                          # the episode plays out, maybe a bumper follows
                self.t += on_air.duration_s + self.rng.choice([0.0, self.BUMPER_S])
                while not self.damaged_found_at_fetch and self.rng.random() < 0.05:
                    waiting = self.pick()                  # damaged file noticed at play time: skip it
                on_air = waiting
            self.start(on_air)
            waiting = self.fetch()
            beat = self.history.heartbeat()
            if beat < self.t + on_air.duration_s - 1e-6:
                self.problems.append(f"watchdog would give up {self.t + on_air.duration_s - beat:.0f} s "
                                     f"before {on_air.id} ends")
        reported = s.repeats_inside_window(self.history.rows(), self.rules.cooldown_hours)
        if reported:
            self.problems.append(f"report shows {reported} repeat(s)")
        self.history.close()
        return self.problems


class SimulatedEngineTests(unittest.TestCase):
    def check(self, damaged_found_at_fetch):
        for seed in range(12):
            problems = SimulatedEngine(seed, damaged_found_at_fetch).run(steps=150)
            self.assertEqual(problems[:3], [], f"seed {seed}")

    def test_promises_hold_when_damaged_files_are_noticed_at_fetch_time(self):
        self.check(damaged_found_at_fetch=True)

    def test_promises_hold_when_damaged_files_are_noticed_at_play_time(self):
        self.check(damaged_found_at_fetch=False)


if __name__ == "__main__":
    unittest.main()
