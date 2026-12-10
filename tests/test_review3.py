"""Behavior contract added after the third independent review (findings T1 to T9).

See docs/AUDIT-0.3.md. The reviewer's own reproduction scripts were run against these fixes as well.
"""
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from playout import prep, watchdog as w  # noqa: E402
from playout import scheduler as s  # noqa: E402
from test_review import SMALL, T0, World, make_station, run_cli  # noqa: E402

HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
HOUR = 3600.0


def episode(name, seconds=600.0):
    return s.Episode(id=name, title=name, file=f"{name}.mp4", duration_s=seconds)


class T1HangAlertTests(unittest.TestCase):
    def hang_once(self, world):
        world.beat = world.now - 99999
        world.step()
        world.beat = None                                   # healthy again at once

    def test_two_hangs_that_recovered_give_one_alert_and_one_all_clear(self):
        world = World()
        for _ in range(60):
            world.step()
        self.hang_once(world)
        for _ in range(180):                                # three healthy hours
            world.step()
        self.hang_once(world)
        self.assertEqual(world.said("has hung 2 times in the last 24 hours"), 1)
        for _ in range(30 * 60):                            # a healthy day and more
            world.step()
        self.assertEqual(world.said("has hung"), 1)         # said once, at the hang, and not again
        self.assertEqual(world.said("stable again"), 1)
        self.assertEqual(len(world.alerts), 2)
        self.assertLess(world.alerts.index(next(a for a in world.alerts if "has hung" in a)),
                        world.alerts.index(next(a for a in world.alerts if "stable again" in a)))

    def test_the_all_clear_comes_after_a_quiet_hour_with_the_engine_alive(self):
        world = World()
        self.hang_once(world)
        for _ in range(180):
            world.step()
        self.hang_once(world)
        for _ in range(58):
            world.step()
        self.assertEqual(world.said("stable again"), 0)
        for _ in range(4):
            world.step()
        self.assertEqual(world.said("stable again"), 1)

    def test_a_third_hang_is_reported_when_it_happens(self):
        world = World()
        for _ in range(3):
            self.hang_once(world)
            for _ in range(120):
                world.step()
        self.assertEqual(world.said("has hung 2 times"), 1)
        self.assertEqual(world.said("has hung 3 times"), 1)


class T2NothingOnAirTests(unittest.TestCase):
    def test_picks_that_never_get_on_air_are_reported_and_so_is_the_recovery(self):
        state = {"stall": (0, None, T0)}
        world = World(airing_stall=lambda: state["stall"])
        for _ in range(30):
            world.step()
        self.assertEqual(world.alerts, [])
        state["stall"] = (40, world.now - 400, T0)          # 40 picks with nothing on air, for 400 s
        for _ in range(125):
            world.step()
        self.assertEqual(world.said("none has gone on air"), 3)          # at once, then hourly
        self.assertIn("asked for 40 episodes since the last one ended", world.alerts[0])
        self.assertEqual(world.calls, [])                   # a restart would not make the files readable
        state["stall"] = (0, None, world.now)
        world.step()
        world.step()
        self.assertEqual(world.said("going on air again"), 1)
        self.assertEqual(len(world.alerts), 4)

    def test_ordinary_waiting_is_not_a_stall(self):
        state = {"stall": (1, T0 - 5400, T0)}               # one pick, waiting
        world = World(airing_stall=lambda: state["stall"])
        for _ in range(60):
            world.step()
        state["stall"] = (4, world.now - 5400, T0)          # a few damaged files skipped in a row
        for _ in range(60):
            world.step()
        state["stall"] = (30, world.now - 100, T0)          # many picks, but only for 100 s: inside the grace period
        world.step()
        state["stall"] = (0, None, T0)
        world.step()
        self.assertEqual(world.alerts, [])

    def test_history_counts_the_picks_made_with_nothing_on_air(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        self.assertEqual(history.airing_stall(), (0, None, None))
        for n in range(3):
            history.record(s.Pick(episode(f"e{n}"), 1, "normal"), started_at=T0 + n, picked_at=T0 + n)
        self.assertEqual(history.airing_stall(), (3, T0, None))               # nothing has ever aired
        history.mark_aired("e1", T0 + 5)
        self.assertEqual(history.airing_stall(), (0, None, T0 + 5))           # e1 is on air; e2 is waiting
        self.assertEqual(w.airing_stall(Path("/nonexistent/history.db")), (0, None, None))

    def test_the_report_counts_failed_picks_even_when_nothing_has_aired(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        for n in range(12):
            history.record(s.Pick(episode(f"e{n}"), 1, "normal"), started_at=T0 + 10 * n, picked_at=T0 + 10 * n)
        self.assertEqual(history.unreported_count(T0), 10)  # all but the two newest, which may still air
        self.assertEqual(history.unreported_count(T0 + 55), 4)

    def test_a_long_run_of_picks_that_never_aired_does_not_slow_the_scheduler(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        rows = [("e%d" % (n % 300), T0 + 10.0 * n, 2700.0, 1, "normal", T0 + 10.0 * n, None, "e%d.mp4" % (n % 300))
                for n in range(30000)]                      # more than three days of a pick every 10 s
        history.conn.executemany(
            "INSERT INTO plays (episode_id, started_at, duration_s, pool_size, reason, picked_at, aired_at, file)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
        episodes = [episode(f"e{n}", 2700.0) for n in range(300)]
        began = time.perf_counter()
        s.schedule_next(episodes, s.Rules(cooldown_hours=96), history, T0 + 300001, random.Random(1))
        took = time.perf_counter() - began
        self.assertLess(took, 3.0, f"one pick took {took:.1f} s")

    def test_latest_starts_follow_the_rule_for_lost_reports(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        plan = [("a", T0, T0 + 5), ("b", T0 + 600, None), ("c", T0 + 1200, None), ("d", T0 + 1800, T0 + 2100),
                ("a", T0 + 2400, None)]
        for name, planned, aired in plan:
            history.record(s.Pick(episode(name), 1, "normal"), started_at=planned, picked_at=planned - 1)
            if aired is not None:
                history.mark_aired(name, aired)
        by_id, by_file = history.latest_starts()
        self.assertEqual(by_id, {"a": T0 + 2400, "b": T0 + 2100, "c": T0 + 2100, "d": T0 + 2100})
        self.assertEqual(by_file, {f"{name}.mp4": moment for name, moment in by_id.items()})

    @unittest.skipUnless(HAVE_FFMPEG, "ffprobe is needed")
    def test_a_station_with_no_readable_file_has_its_own_answer(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder, count=8)          # eight "files" that are not media
            code, _out, err = run_cli(s, "--config", config, "check", "--durations")
            self.assertEqual(code, 4)
            self.assertIn("0 of 8 can be read", err)
            self.assertIn("only the standby clip", err)
            for n in range(8):                              # T7: every one is named, on its own line
                self.assertIn(f"scheduler: episode e{n}: e{n}.mp4 cannot be read as a media file", err)
            self.assertIn("check that the engine's user may read it", err)
            clip = Path(folder) / "library" / "e0.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
                            "-f", "lavfi", "-i", "sine", "-t", "5", "-pix_fmt", "yuv420p", str(clip)], check=True)
            code, _out, err = run_cli(s, "--config", config, "check", "--durations")
            self.assertEqual(code, 2)                       # some can be read: a problem, not a refusal
            self.assertIn("8 of 8 enabled files have a problem (listed above); 1 of 8 can be read", err)
            self.assertIn("correct duration_s, or rebuild the file", err)

    def test_run_sh_refuses_only_when_nothing_is_readable(self):
        text = (ROOT / "scripts" / "run.sh").read_text(encoding="utf-8")
        block = text[text.index("LENGTHS=0; inside check --durations >/dev/null || LENGTHS=$?"):text.index("# Never silently replace")]
        refuse, warn = block.index('if [ "$LENGTHS" = 4 ]; then'), block.index('elif [ "$LENGTHS" != 0 ]; then')
        self.assertIn("exit 1", block[refuse:warn])
        self.assertIn("WARNING", block[warn:])
        self.assertNotIn("exit 1", block[warn:])


class T4T5LinkTests(unittest.TestCase):
    def station(self, folder):
        config = make_station(folder)
        station = Path(folder).resolve()
        (station / "store").mkdir()
        (station / "store" / "real.mp4").write_bytes(b"x")
        catalog = station / "catalog.yaml"
        catalog.write_text(catalog.read_text(encoding="utf-8")
                           + "- id: linked\n  file: linked.mp4\n  duration_s: 600\n", encoding="utf-8")
        return config, station

    def refused(self, config, phrase):
        with self.assertRaises(s.ConfigError) as caught:
            s.check_station(config)
        self.assertIn("episode linked", str(caught.exception))
        self.assertIn(phrase, str(caught.exception))

    def test_a_relative_link_through_a_folder_linked_by_absolute_path(self):
        with tempfile.TemporaryDirectory() as folder:
            config, station = self.station(folder)
            (station / "store").rename(station / "real")
            os.symlink(station / "real", station / "store")                    # absolute link to a folder inside
            os.symlink(os.path.join("..", "store", "real.mp4"), station / "library" / "linked.mp4")
            self.refused(config, "store is a link written as an absolute path")

    def test_a_link_that_leaves_the_station_by_name_and_comes_back(self):
        with tempfile.TemporaryDirectory() as folder:
            config, station = self.station(folder)
            os.symlink(os.path.join("..", "..", station.name, "store", "real.mp4"), station / "library" / "linked.mp4")
            self.refused(config, "climbs above the station folder")

    def test_links_that_stay_inside_still_work(self):
        with tempfile.TemporaryDirectory() as folder:
            config, station = self.station(folder)
            os.symlink("store", station / "shelf")                             # a relative link to a folder
            os.symlink(os.path.join("..", "shelf", "real.mp4"), station / "library" / "linked.mp4")
            self.assertIn("4 playable", s.check_station(config))

    def test_links_in_a_circle_are_refused_not_followed_forever(self):
        with tempfile.TemporaryDirectory() as folder:
            config, station = self.station(folder)
            os.symlink("b.mp4", station / "library" / "linked.mp4")
            os.symlink("linked.mp4", station / "library" / "b.mp4")
            self.assertIn("links that never end", s._link_problem(station / "library" / "linked.mp4", station))
            self.refused(config, "")

    def test_two_ids_may_not_share_one_file_through_a_hard_link(self):
        with tempfile.TemporaryDirectory() as folder:
            config, station = self.station(folder)
            os.link(station / "library" / "e1.mp4", station / "library" / "linked.mp4")
            self.refused(config, "is the same file as episode e1's")


    def test_a_library_folder_that_is_a_link_leading_outside_is_refused(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as elsewhere:
            config = make_station(folder)
            station = Path(folder).resolve()
            shutil.move(str(station / "library"), str(Path(elsewhere) / "library"))
            os.symlink(os.path.relpath(Path(elsewhere).resolve() / "library", station), station / "library")
            with self.assertRaises(s.ConfigError) as caught:
                s.check_station(config)
            self.assertIn("paths.library_root points outside the station folder", str(caught.exception))


@unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can read any file")
class UnreadableFileTests(unittest.TestCase):
    """A file that may not be opened is no more playable than a missing one."""

    def test_an_unreadable_file_is_skipped_like_a_missing_one(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            locked = Path(folder) / "library" / "e1.mp4"
            locked.chmod(0o000)
            try:
                self.assertIn("2 playable episodes", s.check_station(config))
                self.assertIn("1 enabled episodes have no file (missing, or not readable)", s.check_station(config))
                for _ in range(6):
                    code, out, _err = run_cli(s, "--config", config, "next", "--plain")
                    self.assertEqual(code, 0)
                    self.assertNotIn("e1.mp4", out)
            finally:
                locked.chmod(0o644)

    def test_a_station_of_unreadable_files_fails_its_check_by_name(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            files = list((Path(folder) / "library").iterdir())
            for item in files:
                item.chmod(0o000)
            try:
                with self.assertRaises(s.ConfigError) as caught:
                    s.check_station(config)
                self.assertIn("none of the 3 enabled episodes has its file", str(caught.exception))
                self.assertIn("not readable by this user", str(caught.exception))
                self.assertFalse(s.can_pick(config))
                self.assertEqual(run_cli(s, "--config", config, "next")[0], 2)
            finally:
                for item in files:
                    item.chmod(0o644)


class T6UnknownClockTests(unittest.TestCase):
    def test_a_clock_that_cannot_be_asked_about_needs_the_same_word_as_a_wrong_one(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            database = Path(folder) / "state" / "history.db"
            history = s.History(database)
            ahead = time.time() + 30 * 86400
            history.record(s.Pick(episode("e1"), 1, "normal"), started_at=ahead, picked_at=ahead)
            history.close()

            def newest():
                opened = s.History(database)
                try:
                    return opened.newest_pick()
                finally:
                    opened.close()

            with mock.patch.object(s, "clock_synchronized", return_value=None):
                code, out, _err = run_cli(s, "--config", config, "fix-clock")
                self.assertEqual(code, 0)                   # only looking is always allowed
                self.assertIn("nothing was changed", out)
                code, _out, err = run_cli(s, "--config", config, "fix-clock", "--apply")
                self.assertEqual(code, 2)
                self.assertIn("cannot say whether its clock is synchronized", err)
                self.assertEqual(newest(), ahead)
                code, _out, _err = run_cli(s, "--config", config, "fix-clock", "--apply", "--clock-is-right")
            self.assertEqual(code, 0)
            self.assertAlmostEqual(newest(), time.time(), delta=5)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg and ffprobe are needed for the real-clip tests")
class T8LatePictureTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)
        self.master, self.target = self.root / "master.mp4", self.root / "lib" / "t.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
                        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "6", "-pix_fmt", "yuv420p",
                        str(self.master)], check=True)

    def test_an_ordinary_master_starts_both_together(self):
        starts = prep.probe_starts(self.master)
        self.assertLess(abs(starts["video"] - starts["audio"]), 0.1)
        prep.normalize(self.master, self.target, SMALL, None, force=False)
        self.assertTrue(self.target.is_file())

    def test_a_picture_that_starts_late_is_refused_with_that_reason(self):
        for accept in (False, True):                        # --accept-length is about length, not about this
            with self.subTest(accept=accept), \
                    mock.patch.object(prep, "probe_starts", return_value={"video": 3.0, "audio": 0.0}), \
                    self.assertRaises(prep.PrepError) as caught:
                prep.normalize(self.master, self.target, SMALL, None, force=False, accept_length=accept)
            self.assertIn("the picture starts at 3.0 s and the sound at 0.0 s", str(caught.exception))
        self.assertFalse(self.target.exists())

    def test_a_small_offset_or_an_unknown_start_is_fine(self):
        for starts in ({"video": 0.2, "audio": 0.0}, {"video": None, "audio": 0.0}, {"video": 2.8, "audio": 2.8}):
            with self.subTest(starts=starts), mock.patch.object(prep, "probe_starts", return_value=starts):
                prep.normalize(self.master, self.target, SMALL, None, force=True)


class T9SimulateTests(unittest.TestCase):
    def test_simulate_applies_the_count_rule(self):
        episodes = [episode(f"e{n}", HOUR) for n in range(9)]
        sequence = s.simulate(episodes, s.Rules(cooldown_hours=4, topic_gap=0), days=20, seed=3)["sequence"]
        self.assertGreater(len(sequence), 400)
        for index in range(4, len(sequence)):
            # After exactly four hours the clock alone would let an episode back; the count rule
            # (four airings in between) does not.
            self.assertNotIn(sequence[index], sequence[index - 4:index])


if __name__ == "__main__":
    unittest.main()
