"""Behavior contract added after the fourth independent review (findings U1 to U7).

See docs/AUDIT-0.3.md. The reviewer's own reproduction scripts were run against these fixes as well.
"""
import os
import random
import shutil
import subprocess
import sys
import tempfile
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


def pick(history, name, when, seconds=600.0, aired=None, as_try=False):
    history.record(s.Pick(episode(name, seconds), 1, "normal"), started_at=when, picked_at=when, as_try=as_try)
    if aired is not None:
        history.mark_aired(name, aired)


@unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can read any file")
@unittest.skipUnless(HAVE_FFMPEG, "ffprobe is needed")
class U1ClosedFilesAreNamedTests(unittest.TestCase):
    def test_a_file_this_user_may_not_open_is_listed_by_the_length_check(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            closed = Path(folder) / "library" / "e1.mp4"
            closed.chmod(0o000)
            try:
                measured, problems = s.check_durations(config)
                self.assertEqual(measured, 3)                # the closed file is counted, not passed over
                self.assertEqual(len(problems), 3)           # it, and the two that are not media
                self.assertIn("episode e1: e1.mp4 cannot be read as a media file: this user may not open it", problems[0])
                code, _out, err = run_cli(s, "--config", config, "check", "--durations")
                self.assertEqual(code, 4)                    # nothing at all is readable
                self.assertIn("0 of 3 can be read", err)
            finally:
                closed.chmod(0o644)

    def test_a_missing_file_is_named_by_the_length_check(self):
        """Added after the documentation audits of 2026-12-10: the README says --durations names each one."""
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            (Path(folder) / "library" / "e1.mp4").unlink()
            measured, problems = s.check_durations(config)
            self.assertEqual(measured, 3)                    # the missing file is counted, not passed over
            self.assertIn("episode e1: e1.mp4 is missing from", problems[0])
            code, _out, err = run_cli(s, "--config", config, "check", "--durations")
            self.assertNotEqual(code, 0)
            self.assertIn("episode e1: e1.mp4 is missing", err)

    def test_run_sh_gives_the_engine_the_groups_of_the_user_and_shows_its_view(self):
        text = (ROOT / "scripts" / "run.sh").read_text(encoding="utf-8")
        self.assertEqual(text.count('"${RIGHTS[@]}"'), 2)                 # the check and the engine itself
        self.assertIn('RIGHTS+=(--group-add "$group")', text)
        self.assertIn('RIGHTS=(--user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges)', text)
        self.assertIn("inside check | sed 's/^ok:/as the engine sees it:/'", text)


class U2TriesDoNotSpendTheWindowTests(unittest.TestCase):
    def library(self):
        return [episode(f"e{n:03d}", HOUR) for n in range(200)]

    def test_a_spell_of_failed_picks_leaves_the_window_as_it_was(self):
        for minutes in (20, 60):
            with self.subTest(minutes=minutes):
                episodes, rules, rng = self.library(), s.Rules(cooldown_hours=96, topic_gap=0), random.Random(minutes)
                history = s.History(":memory:")
                truth, now = {}, T0
                for _ in range(240):                         # ten normal days
                    chosen, _ = s.schedule_next(episodes, rules, history, now, rng)
                    history.mark_aired(chosen.episode.id, now)
                    truth[chosen.episode.id] = now
                    now += HOUR
                for _ in range(minutes * 6):                 # the engine can play nothing: a pick every 10 s
                    s.schedule_next(episodes, rules, history, now, rng)
                    now += 10
                self.assertTrue(history.retrying(now))
                fallbacks = early = 0
                for _ in range(120):                         # five normal days
                    chosen, _ = s.schedule_next(episodes, rules, history, now, rng)
                    history.mark_aired(chosen.episode.id, now)
                    fallbacks += chosen.reason != s.REASON_NORMAL
                    if chosen.episode.id in truth:
                        early += now - truth[chosen.episode.id] < 96 * HOUR - 1
                    truth[chosen.episode.id] = now
                    now += HOUR
                # Changed after the fifth review (V1). While every rested episode has failed fewer than
                # two times (here: about the first 33 minutes), nothing is spent at all. After
                # that the engine cannot tell a dead disk from damaged files and takes the library in
                # turn, so the first episode back on air may be one inside its window: one, never more.
                allowed = 0 if minutes == 20 else 1
                self.assertLessEqual(fallbacks, allowed)
                self.assertLessEqual(early, allowed)
                self.assertFalse(history.retrying(now))
                history.close()

    def test_long_episodes_asked_for_at_once_are_not_planned_far_ahead(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        episodes = [episode(f"long{n}", 3 * HOUR) for n in range(30)]
        starts = [s.schedule_next(episodes, s.Rules(cooldown_hours=1), history, T0, random.Random(n))[1]
                  for n in range(12)]
        self.assertEqual(starts[:2], [T0, T0 + 3 * HOUR])
        self.assertEqual(max(starts), T0 + s.MAX_PLAN_AHEAD_S)        # the third would be six hours out

    def test_while_nothing_plays_every_try_is_still_a_different_episode(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        episodes, rules = self.library(), s.Rules(cooldown_hours=96, topic_gap=0)
        seen = [s.schedule_next(episodes, rules, history, T0 + 10 * n, random.Random(n))[0].episode.id
                for n in range(150)]
        self.assertEqual(len(set(seen)), 150)                # it does not hammer one file

    def test_lost_reports_at_the_pace_of_real_episodes_are_not_tries(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        pick(history, "a", T0, HOUR, aired=T0)
        for n, name in enumerate("bcdefg", 1):               # six episodes an hour apart, reports all lost
            pick(history, name, T0 + n * HOUR, HOUR)
        self.assertFalse(history.retrying(T0 + 7 * HOUR))
        self.assertEqual(history.latest_starts()[0]["d"], T0 + 3 * HOUR)        # they still rest their window

    def test_a_try_that_gets_on_air_is_a_pick_from_then_on(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        pick(history, "a", T0, aired=T0)
        for n, name in enumerate("bcdefgh", 1):
            pick(history, name, T0 + 700 + 10 * n, as_try=n > 4)
        self.assertEqual(sorted(history.latest_starts()[0]), list("abcdefgh"))  # nothing aired since: all still count
        self.assertTrue(history.mark_aired("h", T0 + 800))
        starts, _files = history.latest_starts()
        self.assertEqual(starts["h"], T0 + 800)
        self.assertNotIn("f", starts)                        # tries that never aired no longer rest anything
        self.assertNotIn("g", starts)
        self.assertIn("b", starts)                           # the first failed picks are ordinary lost reports
        self.assertEqual(history.rows()[0][1], "h")          # and the report lists the try that aired
        self.assertEqual(history.unreported_count(T0), 6)    # the six that never aired are all reported

    def test_the_report_does_not_count_tries_as_episodes(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        pick(history, "a", T0, aired=T0)
        for n in range(40):
            pick(history, f"t{n}", T0 + 700 + 10 * n, as_try=n >= 4)
        self.assertEqual(len(history.rows()), 5)             # the airing and the four ordinary failed picks


class U3StallAlertTests(unittest.TestCase):
    def test_picks_made_while_an_episode_is_on_air_are_not_a_stall(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        self.assertEqual(history.airing_stall(), (0, None, None))
        pick(history, "g1", T0, 240.0, aired=T0)
        for n, name in enumerate(("d1", "d2", "d3", "d4", "g2")):               # four damaged files, then a good one
            pick(history, name, T0 + 10 * (n + 1), 240.0)
        self.assertEqual(history.airing_stall(), (0, None, T0))                 # g1 is still on air
        for n in range(6):
            pick(history, f"x{n}", T0 + 250 + 10 * n, 240.0)                    # g1 has ended; still nothing new
        self.assertEqual(history.airing_stall(), (6, T0 + 250, T0))
        self.assertEqual(history.drop_unaired(T0 + 400), 11)                    # the engine restarts
        self.assertEqual(history.airing_stall(), (0, None, T0))                 # discarded picks are not evidence
        pick(history, "y", T0 + 500, 240.0, as_try=True)
        self.assertEqual(history.airing_stall(), (1, T0 + 500, T0))             # tries are

    def test_recovery_is_announced_only_when_an_episode_has_aired(self):
        state = {"stall": (0, None, T0)}
        world = World(airing_stall=lambda: state["stall"])
        world.step()
        state["stall"] = (9, world.now - 400, T0)
        world.step()
        self.assertEqual(world.said("none has gone on air"), 1)
        state["stall"] = (0, None, T0)                       # a restart emptied the list; nothing has aired
        for _ in range(5):
            world.step()
        self.assertEqual(world.said("going on air again"), 0)
        state["stall"] = (9, world.now - 400, T0)            # and it is stuck again: no second alert inside the hour
        world.step()
        self.assertEqual(world.said("none has gone on air"), 1)
        state["stall"] = (0, None, world.now)                # now an episode really went on air
        world.step()
        self.assertEqual(world.said("going on air again"), 1)
        self.assertEqual(len(world.alerts), 2)

    def test_a_single_check_that_finds_a_stall_does_not_report_healthy(self):
        def stuck(self, now):
            self.stall_alerted = True
            return w.OK

        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            with mock.patch.object(w.Watch, "step", autospec=True, side_effect=stuck), mock.patch.object(w, "log"):
                self.assertEqual(w.run(config, once=True), 1)
            with mock.patch.object(w.Watch, "step", autospec=True, return_value=w.OK), mock.patch.object(w, "log"):
                self.assertEqual(w.run(config, once=True), 0)


class U4MixedLengthHangLoopTests(unittest.TestCase):
    def test_a_hang_loop_on_short_and_long_episodes_is_never_called_stable(self):
        for lengths in ((25, 150), (150, 25, 25)):
            with self.subTest(lengths=lengths):
                world = World()
                world.started = world.now
                world.watch.heartbeat = lambda: world.started + 20 + 60 * lengths[len(world.calls) % len(lengths)]
                for _ in range(24 * 60):
                    world.step()
                self.assertGreaterEqual(len(world.calls), 10)
                self.assertGreaterEqual(world.said("has hung"), 5)
                self.assertEqual(world.said("stable again"), 0)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg and ffprobe are needed for the real-clip tests")
class U5CutWithOffsetTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)
        self.master, self.target = self.root / "master.mp4", self.root / "lib" / "t.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
                        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "8", "-pix_fmt", "yuv420p",
                        str(self.master)], check=True)

    def test_a_cut_is_refused_when_picture_and_sound_do_not_start_together(self):
        with mock.patch.object(prep, "probe_starts", return_value={"video": 0.0, "audio": 0.278}), \
                self.assertRaises(prep.PrepError) as caught:
            prep.normalize(self.master, self.target, SMALL, (2.0, 4.0), force=False)
        self.assertIn("picture and sound start 0.28 s apart", str(caught.exception))
        self.assertFalse(self.target.exists())

    def test_without_a_cut_or_with_a_tiny_offset_it_goes_through(self):
        with mock.patch.object(prep, "probe_starts", return_value={"video": 0.0, "audio": 0.278}):
            prep.normalize(self.master, self.target, SMALL, None, force=False)
        with mock.patch.object(prep, "probe_starts", return_value={"video": 0.0, "audio": 0.02}):
            prep.normalize(self.master, self.target, SMALL, (2.0, 4.0), force=True)
        self.assertAlmostEqual(prep.probe_duration(self.target), 6.0, delta=0.5)


class U6NoDotDotTests(unittest.TestCase):
    def test_a_catalog_file_may_not_be_written_with_dot_dot(self):
        with self.assertRaises(s.ConfigError) as caught:
            s.parse_catalog([{"id": "e1", "file": "sub/../e1.mp4", "duration_s": 600}])
        self.assertIn("episode e1", str(caught.exception))
        self.assertIn("may not contain '..'", str(caught.exception))
        self.assertEqual(s.parse_catalog([{"id": "e1", "file": "..x.mp4", "duration_s": 600}])[0].file, "..x.mp4")

    def test_a_library_path_may_not_be_written_with_dot_dot(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            self.assertIn("3 playable", s.check_station(config))
            config.write_text("cooldown_hours: 96\ntopic_gap: 0\npaths:\n  library_root: library/../library\n",
                              encoding="utf-8")
            with self.assertRaises(s.ConfigError) as caught:
                s.check_station(config)
            self.assertIn("paths.library_root may not contain '..'", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
