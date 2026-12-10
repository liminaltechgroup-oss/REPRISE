"""Behavior contract added with version 0.2: stricter catalog checks, on-air reports,
dropped picks, the heartbeat, the last-good catalog, the station check and the report."""
import contextlib
import io
import random
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0


def library(count, minutes=40):
    return [s.Episode(id=f"ep{n:03d}", title=f"Episode {n}", file=f"ep{n:03d}.mp4", duration_s=minutes * 60.0)
            for n in range(count)]


def make_station(folder, count=4, cooldown=1, files=True, extra_catalog=""):
    root = Path(folder)
    (root / "library").mkdir(exist_ok=True)
    (root / "media").mkdir(exist_ok=True)
    (root / "media" / "standby.mp4").write_bytes(b"x")
    lines = []
    for n in range(count):
        if files:
            (root / "library" / f"e{n}.mp4").write_bytes(b"x")
        lines.append(f"- id: e{n}\n  title: Episode {n}\n  file: e{n}.mp4\n  duration_s: 600\n")
    (root / "catalog.yaml").write_text("".join(lines) + extra_catalog, encoding="utf-8")
    (root / "config.yaml").write_text(
        f"cooldown_hours: {cooldown}\ntopic_gap: 0\npaths:\n  library_root: library\n", encoding="utf-8")
    return root / "config.yaml"


def run_cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = s.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


class StrictCatalogTests(unittest.TestCase):
    GOOD = {"id": "a", "file": "a.mp4", "duration_s": 60}

    def test_enabled_must_be_a_real_true_or_false(self):
        for bad in ("false", "no", "true", 0, 1, None.__class__):
            with self.subTest(bad=bad), self.assertRaises(s.ConfigError):
                s.parse_catalog([dict(self.GOOD, enabled=bad)])
        self.assertFalse(s.parse_catalog([dict(self.GOOD, enabled=False)])[0].enabled)

    def test_ids_are_limited_to_safe_characters(self):
        for bad in ('ep"1', "ep,1", "ep 1", "-ep1", "ep/1", "ep;rm", "ep'1", "ep\n1", "ep1\n"):
            with self.subTest(bad=bad), self.assertRaises(s.ConfigError):
                s.parse_catalog([dict(self.GOOD, id=bad)])
        self.assertEqual(s.parse_catalog([dict(self.GOOD, id="Ep_2024.01-a")])[0].id, "Ep_2024.01-a")

    def test_true_is_not_accepted_as_a_number(self):
        with self.assertRaises(s.ConfigError):
            s.parse_catalog([dict(self.GOOD, weight=True)])

    def test_engine_line_has_no_quotes_or_control_characters_in_the_title(self):
        episode = s.Episode(id="a", title='Line "one"\nLine\ttwo\x00 \\ end', file="a.mp4", duration_s=60)
        self.assertEqual(s.engine_line(episode, Path("/lib/a.mp4")),
                         "annotate:title=\"Line 'one' Line two end\",episode_id=\"a\":/lib/a.mp4")


class TitleTests(unittest.TestCase):
    def line_title(self, title):
        line = s.engine_line(s.Episode(id="a", title=title, file="a.mp4", duration_s=60), Path("/l/a.mp4"))
        return line[len('annotate:title="'):line.index('",episode_id=')]

    def test_long_titles_are_shortened_by_characters_not_bytes(self):
        self.assertEqual(self.line_title("x" * 60), "x" * 60)
        self.assertEqual(self.line_title("x" * 61), "x" * 57 + "...")
        accented = "\u00e9" * 80
        self.assertEqual(self.line_title(accented), "\u00e9" * 57 + "...")
        self.assertEqual(self.line_title("word " * 30), ("word " * 12)[:57].rstrip() + "...")


class FallbackTests(unittest.TestCase):
    def test_exhausted_cooldown_skips_the_last_episode_even_on_a_tie(self):
        episodes = library(3)
        last = {e.id: T0 - 100 for e in episodes}          # all aired at the same instant
        pick = s.pick_next(episodes, s.Rules(cooldown_hours=1000), last, ["ep000"], T0, random.Random(0))
        self.assertEqual(pick.episode.id, "ep001")


class OnAirTests(unittest.TestCase):
    def setUp(self):
        self.history = s.History(":memory:")
        self.addCleanup(self.history.close)
        self.episodes = library(6)
        self.rules = s.Rules(cooldown_hours=2, topic_gap=0)

    def pick(self, now):
        return s.schedule_next(self.episodes, self.rules, self.history, now, random.Random())[0].episode.id

    def test_aired_report_sets_the_real_start_time(self):
        first = self.pick(T0)
        self.assertEqual(self.history.last_played()[first], T0)
        self.assertTrue(self.history.mark_aired(first, T0 + 500))
        self.assertEqual(self.history.last_played()[first], T0 + 500)
        self.assertEqual(self.history.last_end(), T0 + 500 + 2400)
        self.assertFalse(self.history.mark_aired(first, T0 + 900))     # nothing waiting any more
        self.assertFalse(self.history.mark_aired("nope", T0))

    def test_aired_report_goes_to_the_newest_waiting_pick_of_that_episode(self):
        episode = self.episodes[0]
        self.history.record(s.Pick(episode, 1, "normal"), started_at=T0, picked_at=T0)          # report lost
        self.history.record(s.Pick(episode, 1, "normal"), started_at=T0 + 9000, picked_at=T0 + 8000)
        self.assertTrue(self.history.mark_aired(episode.id, T0 + 9050))
        times = sorted(row[2] for row in self.history.rows())
        self.assertEqual(times, [T0, T0 + 9050])                # the old pick keeps its own time
        self.assertEqual(self.history.unreported_count(T0), 1)

    def test_cooldown_is_judged_when_the_pick_is_made_not_at_the_planned_start(self):
        x, y, z = (s.Episode(id=i, title=i, file=i, duration_s=2400.0) for i in "xyz")
        rules = s.Rules(cooldown_hours=1, topic_gap=0)
        for seed in range(25):
            history = s.History(":memory:")
            history.record(s.Pick(x, 1, "normal"), started_at=T0, picked_at=T0)
            history.mark_aired("x", T0)
            history.record(s.Pick(y, 1, "normal"), started_at=T0 + 3000, picked_at=T0 + 100)
            history.mark_aired("y", T0 + 3000)               # y is on air until T0 + 5400
            pick, planned = s.schedule_next([x, y, z], rules, history, T0 + 3500, random.Random(seed))
            history.close()
            self.assertEqual(planned, T0 + 5400)
            self.assertEqual(pick.episode.id, "z")           # x aired 3500 s before this pick: too soon

    def test_engine_restart_drops_picks_that_never_aired(self):
        first = self.pick(T0)
        self.history.mark_aired(first, T0)
        second = self.pick(T0 + 1)                                      # fetched ahead, never played
        self.assertEqual(self.history.drop_unaired(T0 + 60), 1)
        self.assertIn(second, self.history.last_played())               # still rests: it may have aired
        self.assertEqual(self.history.recent_ids(5), [first])
        self.assertEqual([row[1] for row in self.history.rows()], [first])
        self.assertEqual(self.history.dropped_count(T0), 1)
        self.assertEqual(self.history.last_end(), T0 + 2400)
        self.assertEqual(self.history.drop_unaired(T0 + 61), 0)         # nothing left to drop

    def test_nothing_is_dropped_when_the_engine_never_reports_airings(self):
        self.pick(T0)
        self.pick(T0 + 1)
        self.assertEqual(self.history.drop_unaired(T0 + 60), 0)
        self.assertEqual(len(self.history.rows()), 2)

    def test_old_picks_are_never_dropped(self):
        first = self.pick(T0)
        self.history.mark_aired(first, T0)
        self.pick(T0 + 1)
        self.assertEqual(self.history.drop_unaired(T0 + 1 + s.DROP_WINDOW_S + 1), 0)
        self.assertEqual(self.history.drop_unaired(T0 + 1 + s.DROP_WINDOW_S), 1)

    def test_aired_episodes_are_never_dropped(self):
        for offset in (0, 10):
            self.history.mark_aired(self.pick(T0 + offset), T0 + offset)
        self.assertEqual(self.history.drop_unaired(T0 + 60), 0)

    def test_picks_with_no_on_air_report_are_counted_once_later_picks_air(self):
        first, _second, third = self.pick(T0), self.pick(T0 + 1), self.pick(T0 + 2)
        self.history.mark_aired(first, T0)
        self.assertEqual(self.history.unreported_count(T0), 0)        # second may simply be next
        self.history.mark_aired(third, T0 + 4800)
        self.assertEqual(self.history.unreported_count(T0), 1)        # second was passed over
        self.assertEqual(self.history.unreported_count(T0 + 2), 0)    # outside the period asked about
        self.pick(T0 + 4801)
        self.assertEqual(self.history.unreported_count(T0), 1)        # the newest pick is just waiting

    def test_heartbeat_is_one_episode_after_the_last_sign_of_life(self):
        self.assertIsNone(self.history.heartbeat())
        first = self.pick(T0)
        self.assertEqual(self.history.heartbeat(), T0 + 2400)
        self.history.mark_aired(first, T0 + 30)
        self.assertEqual(self.history.heartbeat(), T0 + 30 + 2400)
        self.pick(T0 + 31)
        self.assertEqual(self.history.heartbeat(), T0 + 31 + 2400)

    def test_heartbeat_allows_for_the_longer_of_the_two_newest_episodes(self):
        mixed = [s.Episode(id="short", title="s", file="s", duration_s=600),
                 s.Episode(id="long", title="l", file="l", duration_s=5400)]
        history = s.History(":memory:")
        self.addCleanup(history.close)
        history.record(s.Pick(mixed[1], 1, "normal"), started_at=T0, picked_at=T0)
        history.record(s.Pick(mixed[0], 1, "normal"), started_at=T0 + 5400, picked_at=T0 + 5)
        self.assertEqual(history.heartbeat(), T0 + 5 + 5400)


class StorageTests(unittest.TestCase):
    def test_a_history_file_from_version_0_1_still_opens_and_keeps_its_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "history.db"
            old = sqlite3.connect(db)
            old.execute("CREATE TABLE plays (seq INTEGER PRIMARY KEY AUTOINCREMENT, episode_id TEXT NOT NULL,"
                        " started_at REAL NOT NULL, duration_s REAL NOT NULL, pool_size INTEGER NOT NULL,"
                        " reason TEXT NOT NULL, picked_at REAL NOT NULL)")
            old.execute("INSERT INTO plays (episode_id, started_at, duration_s, pool_size, reason, picked_at)"
                        " VALUES ('ep000', ?, 2400, 5, 'normal', ?)", (T0, T0))
            old.commit()
            old.close()
            history = s.History(db)
            self.assertEqual(history.last_played(), {"ep000": T0})
            self.assertTrue(history.mark_aired("ep000", T0 + 5))
            history.close()
            history = s.History(db)                                      # second open: nothing to migrate
            self.assertEqual(history.last_played(), {"ep000": T0 + 5})
            history.close()

    def test_no_other_writer_can_get_in_while_a_pick_is_being_made(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "history.db"
            history = s.History(db)
            real_pick_next = s.pick_next
            outcomes = []

            def pick_while_someone_else_tries_to_write(*args, **kwargs):
                other = sqlite3.connect(db, timeout=0, isolation_level=None)
                try:
                    other.execute("BEGIN IMMEDIATE")
                    other.execute("ROLLBACK")
                    outcomes.append("got in")
                except sqlite3.OperationalError:
                    outcomes.append("locked out")
                finally:
                    other.close()
                return real_pick_next(*args, **kwargs)

            s.pick_next = pick_while_someone_else_tries_to_write
            try:
                s.schedule_next(library(5), s.Rules(), history, T0, random.Random(1))
            finally:
                s.pick_next = real_pick_next
                history.close()
            self.assertEqual(outcomes, ["locked out"])

    def test_simultaneous_picks_never_return_the_same_episode(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder, count=40, cooldown=100)
            command = [sys.executable, str(ROOT / "playout" / "scheduler.py"), "--config", str(config), "next", "--plain"]
            processes = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                         for _ in range(24)]
            results = [(p.communicate(), p.returncode) for p in processes]
            picks = [out.strip() for (out, _err), code in results if code == 0]
            self.assertEqual(len(picks), 24, [err for (_o, err), code in results if code != 0][:2])
            self.assertEqual(len(set(picks)), 24)


class LastGoodCatalogTests(unittest.TestCase):
    def test_a_broken_catalog_falls_back_to_the_last_one_that_loaded(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            settings = s.load_settings(config)
            warnings = []
            self.assertEqual(len(s.load_catalog_or_last_good(settings, warnings.append)), 4)
            self.assertTrue(settings.last_good_catalog.is_file())
            settings.catalog_path.write_text("- id: e0\n  file: [unclosed\n", encoding="utf-8")
            episodes = s.load_catalog_or_last_good(settings, warnings.append)
            self.assertEqual([e.id for e in episodes], ["e0", "e1", "e2", "e3"])
            self.assertEqual(len(warnings), 1)
            self.assertIn("last good copy", warnings[0])
            settings.catalog_path.unlink()                               # a missing catalog falls back too
            self.assertEqual(len(s.load_catalog_or_last_good(settings, warnings.append)), 4)

    def test_a_good_edit_replaces_the_last_good_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            settings = s.load_settings(config)
            s.load_catalog_or_last_good(settings, print)
            make_station(folder, count=2)
            self.assertEqual(len(s.load_catalog_or_last_good(settings, print)), 2)
            settings.catalog_path.write_text("nonsense: [", encoding="utf-8")
            self.assertEqual(len(s.load_catalog_or_last_good(settings, lambda m: None)), 2)

    def test_with_no_good_copy_a_broken_catalog_is_an_error(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            settings = s.load_settings(config)
            settings.catalog_path.write_text("nonsense: [", encoding="utf-8")
            with self.assertRaises(s.ConfigError):
                s.load_catalog_or_last_good(settings, lambda m: None)

    def test_next_keeps_answering_after_the_catalog_is_broken(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            self.assertEqual(run_cli("--config", config, "next")[0], 0)
            (Path(folder) / "catalog.yaml").write_text("- id: 'bad id'\n", encoding="utf-8")
            code, out, err = run_cli("--config", config, "next")
            self.assertEqual(code, 0)
            self.assertTrue(out.startswith("annotate:"))
            self.assertIn("last good copy", err)


class StationCheckTests(unittest.TestCase):
    def test_a_usable_station_passes_with_a_summary(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder, count=6, cooldown=0.5)
            self.assertEqual(s.check_station(config), "6 playable episodes, 1.0 h, cooldown 0.5 h")
            code, out, _err = run_cli("--config", config, "check")
            self.assertEqual((code, out.strip()), (0, "ok: 6 playable episodes, 1.0 h, cooldown 0.5 h"))

    def test_no_playable_file_fails_the_check(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder, files=False)
            with self.assertRaises(s.ConfigError):
                s.check_station(config)
            self.assertEqual(run_cli("--config", config, "check")[0], 2)

    def test_the_check_is_strict_even_when_a_last_good_copy_exists(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            run_cli("--config", config, "next")
            (Path(folder) / "catalog.yaml").write_text("nonsense: [", encoding="utf-8")
            with self.assertRaises(s.ConfigError):
                s.check_station(config)

    def test_missing_files_and_a_long_window_are_mentioned(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder, count=3, cooldown=96,
                                  extra_catalog="- id: gone\n  file: gone.mp4\n  duration_s: 600\n")
            summary = s.check_station(config)
            self.assertIn("1 enabled episodes have no file", summary)
            self.assertIn("over 60 percent", summary)


class ReportTests(unittest.TestCase):
    HOUR = 3600.0

    def rows(self, *specs):
        return [(seq, episode, T0 + hours * self.HOUR, 600.0, 3, reason)
                for seq, (episode, hours, reason) in enumerate(specs, 1)]

    def test_a_repeat_at_exactly_the_window_is_allowed(self):
        rows = self.rows(("a", 0, "normal"), ("a", 2, "normal"), ("a", 3.999, "normal"))
        self.assertEqual(s.repeats_inside_window(rows, 2), 1)

    def test_only_airings_in_the_period_are_counted_but_earlier_ones_set_the_clock(self):
        lookback = self.rows(("a", 0, "normal"), ("b", 0.5, "normal"), ("b", 1, "normal"),
                             ("a", 1.5, "normal"), ("b", 1.6, "cooldown_exhausted"),
                             ("c", 1.7, "topic_gap_relaxed"))
        window = lookback[3:]      # the b at 1 h repeated too, but before the period reported on
        numbers = s.report_numbers(window, lookback, cooldown_hours=2, dropped=4)
        self.assertEqual(numbers, {"episodes": 3, "hours": 0.5, "distinct": 3, "fallbacks": 2,
                                   "repeats": 2, "dropped": 4, "unreported": 0})
        self.assertEqual(s.report_numbers(window, window, 2)["repeats"], 0)

    def test_report_command_exits_1_and_says_so_when_an_episode_repeated(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder, cooldown=2)
            settings = s.load_settings(config)
            history = s.History(settings.history_path)
            episode = s.load_catalog(settings.catalog_path)[0]
            now = time.time()
            history.record(s.Pick(episode, 4, "normal"), started_at=now - 3000, picked_at=now - 3000)
            code, out, _err = run_cli("--config", config, "report", "--hours", "1")
            self.assertEqual(code, 0)
            self.assertIn("1 episodes", out)
            self.assertIn("0 repeats inside the 2 h window", out)
            history.record(s.Pick(episode, 4, "cooldown_exhausted"), started_at=now - 600, picked_at=now - 600)
            history.close()
            code, out, _err = run_cli("--config", config, "report", "--hours", "1")
            self.assertEqual(code, 1)
            self.assertIn("2 episodes", out)
            self.assertIn("1 fallback picks", out)
            self.assertIn("1 repeats inside the 2 h window", out)
            self.assertIn("0 picked with no on-air report", out)

    def test_history_command_lists_newest_first_with_titles(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            settings = s.load_settings(config)
            history = s.History(settings.history_path)
            episodes = s.load_catalog(settings.catalog_path)
            history.record(s.Pick(episodes[0], 4, "normal"), started_at=T0, picked_at=T0)
            history.record(s.Pick(episodes[1], 3, "normal"), started_at=T0 + 600, picked_at=T0 + 1)
            history.close()
            code, out, _err = run_cli("--config", config, "history", "-n", "5")
            lines = out.strip().split("\n")
            self.assertEqual(code, 0)
            self.assertEqual(len(lines), 2)
            self.assertIn("e1  Episode 1", lines[0])
            self.assertIn("e0  Episode 0", lines[1])

    def test_engine_reports_work_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            code, out, _err = run_cli("--config", config, "next", "--plain")
            episode_id = Path(out.strip()).stem
            self.assertEqual(run_cli("--config", config, "aired", episode_id)[0], 0)
            run_cli("--config", config, "next", "--plain")
            code, _out, err = run_cli("--config", config, "engine-start")
            self.assertEqual(code, 0)
            self.assertIn("1 fetched pick(s) never aired", err)
            code, _out, err = run_cli("--config", config, "aired", "unknown")
            self.assertEqual(code, 0)
            self.assertIn("matched no waiting pick", err)


if __name__ == "__main__":
    unittest.main()
