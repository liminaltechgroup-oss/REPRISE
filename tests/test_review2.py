"""Behavior contract added after the second independent review (findings S1 to S7 and the rest of R10).

See docs/AUDIT-0.3.md. The reviewer's own reproduction scripts were run against these fixes as well.
"""
import contextlib
import io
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


class S1SlowHangLoopTests(unittest.TestCase):
    """An engine that hangs again after every restart, on long episodes, is restarted about once
    per episode: never three times an hour. It must still be reported."""

    def frozen_after_each_start(self, minutes):
        world = World()
        world.started = world.now
        # The engine asks for an episode 20 s after each start and then freezes: its next sign of
        # life is expected when that episode should end.
        world.watch.heartbeat = lambda: world.started + 20 + minutes * 60
        return world

    def test_it_is_reported_at_the_second_hang(self):
        for minutes in (40, 60, 90):
            with self.subTest(minutes=minutes):
                world = self.frozen_after_each_start(minutes)
                while len(world.calls) < 2:
                    world.step()
                self.assertEqual(world.said("has hung 2 times in the last 24 hours"), 1)
                for _ in range(12 * 60):
                    world.step()
                self.assertGreaterEqual(world.said("has hung"), 4)
                self.assertEqual(world.said("stable again"), 0)        # it never was

    def test_one_hang_is_not_a_loop(self):
        world = World()
        world.beat = world.now - 99999
        world.step()
        self.assertEqual(world.calls, ["restart"])
        world.beat = None                                  # healthy from here on
        for _ in range(26 * 60):
            world.step()
        self.assertEqual(world.alerts, [])
        world.beat = world.now - 99999                     # a second hang, more than a day after the first
        world.step()
        self.assertEqual(world.calls, ["restart", "restart"])
        self.assertEqual(world.alerts, [])

    def test_two_hangs_in_a_day_are_reported_even_hours_apart(self):
        world = World()
        world.beat = world.now - 99999
        world.step()
        world.beat = None
        for _ in range(6 * 60):
            world.step()
        world.beat = world.now - 99999
        world.step()
        self.assertEqual(world.said("has hung 2 times"), 1)


class S2FixClockTests(unittest.TestCase):
    def station_with_one_future_entry(self, folder):
        config = make_station(folder)
        database = Path(folder) / "state" / "history.db"
        history = s.History(database)
        ahead = time.time() + 30 * 86400
        episode = s.Episode(id="e1", title="t", file="e1.mp4", duration_s=600.0)
        history.record(s.Pick(episode, 1, "normal"), started_at=ahead, picked_at=ahead)
        history.mark_aired("e1", ahead)
        history.close()
        return config, database, ahead

    def newest(self, database):
        history = s.History(database)
        try:
            return history.newest_pick()
        finally:
            history.close()

    def test_without_apply_nothing_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            config, database, ahead = self.station_with_one_future_entry(folder)
            with mock.patch.object(s, "clock_synchronized", return_value=True):
                code, out, _err = run_cli(s, "--config", config, "fix-clock")
            self.assertEqual(code, 0)
            self.assertIn("1 entries are dated after the clock", out)
            self.assertIn("nothing was changed", out)
            self.assertEqual(self.newest(database), ahead)

    def test_an_unsynchronized_clock_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            config, database, ahead = self.station_with_one_future_entry(folder)
            with mock.patch.object(s, "clock_synchronized", return_value=False):
                code, _out, err = run_cli(s, "--config", config, "fix-clock", "--apply")
                self.assertEqual(code, 2)
                self.assertIn("NOT synchronized", err)
                self.assertEqual(self.newest(database), ahead)
                code, out, _err = run_cli(s, "--config", config, "fix-clock", "--apply", "--clock-is-right")
            self.assertEqual(code, 0)
            self.assertIn("1 history entries were re-dated", out)
            self.assertAlmostEqual(self.newest(database), time.time(), delta=5)

    def test_a_clock_whose_state_is_unknown_is_not_taken_for_right(self):
        with tempfile.TemporaryDirectory() as folder:
            config, database, ahead = self.station_with_one_future_entry(folder)
            with mock.patch.object(s, "clock_synchronized", return_value=None):
                self.assertEqual(run_cli(s, "--config", config, "fix-clock", "--apply")[0], 2)
            self.assertEqual(self.newest(database), ahead)

    def test_nothing_to_do_is_said_plainly(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            code, out, _err = run_cli(s, "--config", config, "fix-clock", "--apply")
            self.assertEqual(code, 0)
            self.assertIn("Nothing to do", out)

    def test_asking_the_system_never_raises(self):
        self.assertIn(s.clock_synchronized(), (True, False, None))
        with mock.patch.object(s.subprocess, "run", side_effect=FileNotFoundError("timedatectl")):
            self.assertIsNone(s.clock_synchronized())
        for text, expected in (("yes\n", True), ("no\n", False), ("\n", None)):
            done = subprocess.CompletedProcess([], 0, stdout=text, stderr="")
            with mock.patch.object(s.subprocess, "run", return_value=done):
                self.assertIs(s.clock_synchronized(), expected)

    def test_the_wrong_clock_message_says_to_check_the_clock_first(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        episodes = [s.Episode(id=f"e{n}", title="e", file=f"e{n}.mp4", duration_s=600.0) for n in range(4)]
        s.schedule_next(episodes, s.Rules(), history, T0, random.Random(1))
        with self.assertRaises(s.ConfigError) as caught:
            s.schedule_next(episodes, s.Rules(), history, T0 - 86400, random.Random(1))
        self.assertIn("Check the clock first", str(caught.exception))
        self.assertIn("fix-clock", str(caught.exception))


class R10WindowHeldByCountingTests(unittest.TestCase):
    def test_a_stale_clock_at_boot_does_not_bring_an_episode_back_early(self):
        """The machine was off five days and boots with its clock where it stopped: later than the
        newest history entry, so the clock guard cannot see it. Two episodes air under that clock."""
        episodes = [s.Episode(id=f"e{n:03d}", title="t", file=f"e{n:03d}.mp4", duration_s=HOUR) for n in range(200)]
        rules = s.Rules(cooldown_hours=96.0, topic_gap=0)
        for seed in range(12):
            rng = random.Random(seed)
            history = s.History(":memory:")
            now = T0 - 200 * HOUR
            while now < T0:                                  # normal life before the machine went off
                pick, _ = s.schedule_next(episodes, rules, history, now, rng)
                history.mark_aired(pick.episode.id, now)
                now += HOUR
            real, wrong = T0 + 5 * 86400, T0 + 60
            at_boot = {}
            for k in range(2):
                pick, _ = s.schedule_next(episodes, rules, history, wrong + k * HOUR, rng)
                history.mark_aired(pick.episode.id, wrong + k * HOUR)
                at_boot[pick.episode.id] = real + k * HOUR
            now = real + 2 * HOUR                            # clock corrected
            while now < real + 97 * HOUR:
                pick, _ = s.schedule_next(episodes, rules, history, now, rng)
                history.mark_aired(pick.episode.id, now)
                if pick.episode.id in at_boot:
                    self.assertGreaterEqual(now - at_boot[pick.episode.id], 96 * HOUR - 1, f"seed {seed}")
                now += HOUR
            history.close()


class S3OneBadFileTests(unittest.TestCase):
    @unittest.skipUnless(HAVE_FFMPEG, "ffprobe is needed")
    def test_every_problem_is_listed_and_an_unreadable_file_is_one_of_them(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)                     # three "files" that are not media at all
            clip = Path(folder) / "library" / "e0.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
                            "-f", "lavfi", "-i", "sine", "-t", "5", "-pix_fmt", "yuv420p", str(clip)], check=True)
            measured, problems = s.check_durations(config)
            self.assertEqual(measured, 3)
            self.assertEqual(len(problems), 3)
            self.assertIn("episode e0: the catalog says 600.0 s but the file is 5.", problems[0])
            self.assertIn("episode e1: e1.mp4 cannot be read as a media file", problems[1])
            code, _out, err = run_cli(s, "--config", config, "check", "--durations")
            self.assertEqual(code, 2)
            self.assertIn("episode e2", err)
            self.assertEqual(run_cli(s, "--config", config, "check")[0], 0)   # the stream itself can start


class S4OneFileOneNameTests(unittest.TestCase):
    def test_another_spelling_of_the_same_file_is_the_same_file(self):
        entries = [{"id": "e1", "file": "e1.mp4", "duration_s": 600},
                   {"id": "e1-encore", "file": "./e1.mp4", "duration_s": 600}]
        with self.assertRaises(s.ConfigError) as caught:
            s.parse_catalog(entries)
        self.assertIn("already used by episode e1", str(caught.exception))
        entries[1]["file"] = "extras/../e1.mp4"
        with self.assertRaises(s.ConfigError):
            s.parse_catalog(entries)
        self.assertEqual(s.parse_catalog([{"id": "e9", "file": "./sub//e9.mp4", "duration_s": 600}])[0].file,
                         os.path.join("sub", "e9.mp4"))

    def test_two_ids_may_not_reach_one_file_through_a_link(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            station = Path(folder).resolve()
            os.symlink("e1.mp4", station / "library" / "encore.mp4")           # a relative link, inside
            catalog = station / "catalog.yaml"
            good = catalog.read_text(encoding="utf-8")
            catalog.write_text(good + "- id: encore\n  file: encore.mp4\n  duration_s: 600\n", encoding="utf-8")
            with self.assertRaises(s.ConfigError) as caught:
                s.check_station(config)
            self.assertIn("is the same file as episode e1's", str(caught.exception))


class RenamedFileTests(unittest.TestCase):
    """The same file under a new id, decided for every seed and not by the luck of one draw."""

    def library(self):
        return ([s.Episode(id="renamed", title="t", file="f.mp4", duration_s=600.0)]
                + [s.Episode(id=name, title="t", file=f"{name}.mp4", duration_s=600.0) for name in "abcdegh"])

    def picks(self, history, now):
        for seed in range(40):
            clone = s.History(":memory:")
            history.conn.backup(clone.conn)
            pick, _ = s.schedule_next(self.library(), s.Rules(cooldown_hours=96, topic_gap=0), clone, now,
                                      random.Random(seed))
            clone.close()
            yield pick

    def aired(self, history, episode_id, file, when):
        episode = s.Episode(id=episode_id, title="t", file=file, duration_s=600.0)
        history.record(s.Pick(episode, 1, "normal"), started_at=when, picked_at=when)
        history.mark_aired(episode_id, when)

    def test_the_window_follows_the_file_beyond_the_count_rule(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        self.aired(history, "old", "f.mp4", T0)
        for n, name in enumerate("abcd", 1):               # four later airings: past the count rule (4 of 8)
            self.aired(history, name, f"{name}.mp4", T0 + 600 * n)
        for pick in self.picks(history, T0 + 3000):
            self.assertEqual(pick.reason, s.REASON_NORMAL)
            self.assertIn(pick.episode.id, ("e", "g", "h"))

    def test_the_count_rule_follows_the_file_when_the_clock_was_wrong(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        for n, name in enumerate("abc"):
            self.aired(history, name, f"{name}.mp4", T0 - 1800 + 600 * n)
        self.aired(history, "old", "f.mp4", T0 - 30 * 86400)        # the newest airing, stamped a month back
        for pick in self.picks(history, T0):
            self.assertNotEqual(pick.episode.id, "renamed")


class S7AbsoluteLinkTests(unittest.TestCase):
    def test_a_relative_link_leading_outside_is_refused(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as elsewhere:
            config = make_station(folder)
            station = Path(folder).resolve()
            outside = Path(elsewhere).resolve() / "real.mp4"
            outside.write_bytes(b"x")
            catalog = station / "catalog.yaml"
            catalog.write_text(catalog.read_text(encoding="utf-8")
                               + "- id: away\n  file: away.mp4\n  duration_s: 600\n", encoding="utf-8")
            os.symlink(os.path.relpath(outside, station / "library"), station / "library" / "away.mp4")
            with self.assertRaises(s.ConfigError) as caught:
                s.check_station(config)
            self.assertIn("episode away", str(caught.exception))
            self.assertIn("inside the station folder", str(caught.exception))

    def test_a_link_written_as_an_absolute_path_is_refused_with_that_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            station = Path(folder).resolve()
            (station / "store").mkdir()
            (station / "store" / "real.mp4").write_bytes(b"x")
            catalog = station / "catalog.yaml"
            good = catalog.read_text(encoding="utf-8")
            catalog.write_text(good + "- id: linked\n  file: linked.mp4\n  duration_s: 600\n", encoding="utf-8")
            link = station / "library" / "linked.mp4"
            os.symlink(station / "store" / "real.mp4", link)                   # absolute target, though inside
            with self.assertRaises(s.ConfigError) as caught:
                s.check_station(config)
            self.assertIn("is a link written as an absolute path", str(caught.exception))
            link.unlink()
            os.symlink(os.path.join("..", "store", "real.mp4"), link)          # the same file, relative: fine
            self.assertIn("4 playable", s.check_station(config))

    def test_a_library_folder_linked_by_absolute_path_is_refused_too(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            station = Path(folder).resolve()
            (station / "library").rename(station / "files")
            os.symlink(station / "files", station / "library")
            with self.assertRaises(s.ConfigError) as caught:
                s.check_station(config)
            self.assertIn("is a link written as an absolute path", str(caught.exception))


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg and ffprobe are needed for the real-clip tests")
class S6ShortMasterTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)
        self.master, self.target = self.root / "master.mp4", self.root / "lib" / "t.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
                        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "6", "-pix_fmt", "yuv420p",
                        str(self.master)], check=True)

    def answers(self):
        # A ten-minute master that says 600 s but holds 4.3 s less: under one percent, over two seconds.
        replies = iter([{"video": 600.0, "audio": 600.0}, {"video": 595.7, "audio": 595.7}])
        return mock.patch.object(prep, "probe_streams", side_effect=lambda path: next(replies))

    def test_a_master_missing_its_last_seconds_is_refused(self):
        with self.answers(), self.assertRaises(prep.PrepError) as caught:
            prep.normalize(self.master, self.target, SMALL, None, force=False)
        self.assertIn("should be 600.0 s", str(caught.exception))
        self.assertIn("--accept-length", str(caught.exception))
        self.assertEqual(list(self.target.parent.iterdir()), [])

    def test_accept_length_keeps_it_and_says_so(self):
        err = io.StringIO()
        with self.answers(), contextlib.redirect_stderr(err):
            prep.normalize(self.master, self.target, SMALL, None, force=False, accept_length=True)
        self.assertTrue(self.target.is_file())
        self.assertIn("accepted because of --accept-length", err.getvalue())

    def test_the_command_line_takes_the_flag(self):
        config = self.root / "config.yaml"
        config.write_text("cooldown_hours: 1\npaths:\n  library_root: library\n"
                          "format:\n  width: 320\n  height: 240\n  fps: 10\n  video_kbps: 300\n", encoding="utf-8")
        with self.answers():
            self.assertEqual(prep.main(["--config", str(config), "add", str(self.master), "--id", "short"]), 2)
        with self.answers():
            self.assertEqual(prep.main(["--config", str(config), "add", str(self.master), "--id", "short",
                                        "--accept-length"]), 0)
        self.assertTrue((self.root / "library" / "short.mp4").is_file())


class S5StartOrderTests(unittest.TestCase):
    def test_run_sh_creates_the_new_engine_before_removing_the_old_one(self):
        text = (ROOT / "scripts" / "run.sh").read_text(encoding="utf-8")
        create, remove = text.index('docker create --name "$NAME-next"'), text.index('docker rm -f "$NAME" ')
        self.assertLess(create, remove)
        self.assertIn("--log-driver json-file", text)


if __name__ == "__main__":
    unittest.main()
