"""Behavior contract added after the independent review (findings R1 to R14 in docs/AUDIT-0.3.md).

Each class names the finding it locks in. The reviewer's own reproduction scripts were run
against the fixes as well; these tests keep the fixes from quietly coming undone.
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

from playout import prep, watchdog as w  # noqa: E402
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
NOW = T0
HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
SMALL = dict(prep.DEFAULT_FORMAT, width=320, height=240, fps=10, video_kbps=300)


def make_station(folder, count=3, cooldown=96):
    root = Path(folder).resolve()
    (root / "library").mkdir(exist_ok=True)
    (root / "media").mkdir(exist_ok=True)
    (root / "media" / "standby.mp4").write_bytes(b"x")
    lines = []
    for n in range(count):
        (root / "library" / f"e{n}.mp4").write_bytes(b"x")
        lines.append(f"- id: e{n}\n  file: e{n}.mp4\n  duration_s: 600\n")
    (root / "catalog.yaml").write_text("".join(lines), encoding="utf-8")
    (root / "config.yaml").write_text(
        f"cooldown_hours: {cooldown}\ntopic_gap: 0\npaths:\n  library_root: library\n", encoding="utf-8")
    return root / "config.yaml"


def run_cli(module, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = module.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


class World:
    """A fake engine and clock for the watchdog."""

    def __init__(self, **watch_options):
        self.running, self.started, self.problem = True, NOW - 9000, None
        self.beat = None                                  # None: a healthy engine, always a sign of life ahead
        self.docker_restarts = None
        self.blocked = True
        self.calls, self.alerts = [], []
        self.now = NOW
        self.watch = w.Watch(
            grace_s=300, container_state=lambda: (self.running, self.started), run_docker=self.docker,
            station_problem=lambda: self.problem, alert=self.alerts.append,
            heartbeat=lambda: self.now + 600 if self.beat is None else self.beat,
            log=lambda m: None, restart_count=lambda: self.docker_restarts, picks_blocked=lambda: self.blocked,
            **watch_options)

    def docker(self, action):
        self.calls.append(action)
        self.running, self.started = True, self.now      # a restart gives the engine a fresh start time
        return 0, ""

    def step(self, seconds=60):
        self.now += seconds
        return self.watch.step(self.now)

    def said(self, text):
        return sum(1 for alert in self.alerts if text in alert)


class R1RestartLoopTests(unittest.TestCase):
    def test_an_engine_that_hangs_again_after_every_restart_is_reported(self):
        world = World()
        world.beat = NOW - 99999                          # never shows a sign of life, however often restarted
        for _ in range(360):                              # six hours of one-minute checks
            world.step()
        self.assertGreaterEqual(len(world.calls), 30)
        self.assertGreaterEqual(world.said("restarts in the last hour"), 4)
        self.assertLessEqual(len(world.alerts), 7)        # about one an hour, not one per restart

    def test_flapping_is_reported_once(self):
        world = World()
        for _ in range(4):
            world.running = False
            world.step(30)
            world.running = False
            world.step(30)
            world.step(40)
        self.assertEqual(world.said("restarts in the last hour"), 1)
        self.assertEqual(world.said("DOWN"), 0)

    def test_rare_blips_never_alert(self):
        world = World()
        for _ in range(8):                                # one failed check every 40 minutes
            world.running = False
            world.step(60)
            for _ in range(39):
                world.step(60)
        self.assertEqual(world.alerts, [])
        self.assertEqual(len(world.calls), 8)

    def test_stability_is_announced_after_a_quiet_hour(self):
        world = World()
        for _ in range(3):
            world.running = False
            world.step(60)
            world.step(60)
        self.assertEqual(world.said("restarts in the last hour"), 1)
        for _ in range(70):
            world.step(60)
        self.assertEqual(world.said("stable again"), 1)
        for _ in range(70):
            world.step(60)
        self.assertEqual(len(world.alerts), 2)

    def test_a_down_alert_is_not_doubled_by_a_loop_alert(self):
        world = World()
        world.docker = lambda action: (world.calls.append(action), (1, "no such container"))[1]
        world.watch.run_docker = world.docker
        world.running = False
        for _ in range(10):
            world.step(60)
        self.assertEqual(world.said("DOWN"), 1)
        self.assertEqual(len(world.alerts), 1)


class R3CrashLoopTests(unittest.TestCase):
    def test_docker_restarting_a_crashing_engine_is_reported_without_any_watchdog_action(self):
        world = World()
        world.docker_restarts = 0
        world.step()
        for count in range(1, 13):                        # the engine exits at once, Docker brings it back
            world.docker_restarts = count
            world.started = world.now                     # always "just started", so each check looks fine
            world.step(15)
        self.assertEqual(world.calls, [])
        self.assertEqual(world.said("restarts in the last hour"), 1)

    def test_restarts_from_before_the_watchdog_started_are_not_counted(self):
        world = World()
        world.docker_restarts = 50
        for _ in range(5):
            world.step()
        self.assertEqual(world.alerts, [])

    def test_an_engine_whose_count_cannot_be_read_is_not_a_problem(self):
        world = World()
        for _ in range(5):
            world.step()
        self.assertEqual(world.alerts, [])

    def test_a_watchdog_that_cannot_check_says_so(self):
        world = World()
        healthy_step = world.watch.step
        world.watch.step = mock.Mock(side_effect=RuntimeError("docker is gone"))
        for _ in range(2):
            world.now += 60
            self.assertEqual(world.watch.safe_step(world.now), w.ERROR)
        self.assertEqual(world.alerts, [])                    # two failures: not yet worth a message
        for _ in range(198):
            world.now += 60
            world.watch.safe_step(world.now)
        self.assertEqual(world.said("cannot complete its own checks"), 4)     # at once, then hourly
        self.assertIn("docker is gone", world.alerts[0])
        world.watch.step = healthy_step
        world.now += 60
        self.assertEqual(world.watch.safe_step(world.now), w.OK)
        self.assertEqual(world.said("can complete its checks again"), 1)
        world.now += 60
        world.watch.safe_step(world.now)
        self.assertEqual(len(world.alerts), 5)

    def test_run_sh_refuses_an_empty_stream_key_or_address(self):
        for env in ("STREAM_URL=rtmp://example.invalid/live\nSTREAM_KEY=\n",
                    "STREAM_URL=\nSTREAM_KEY=abc\n", "STREAM_KEY=abc\n", "STREAM_URL=rtmp://x/live\nSTREAM_KEY=   \n"):
            with self.subTest(env=env), tempfile.TemporaryDirectory() as folder:
                make_station(folder)
                (Path(folder) / ".env").write_text(env, encoding="utf-8")
                result = subprocess.run(["bash", str(ROOT / "scripts" / "run.sh"), folder],
                                        capture_output=True, text=True, env=dict(os.environ, ENGINE_CONTAINER="playout-unit-test"))
                self.assertEqual(result.returncode, 1)
                self.assertIn("is empty or missing", result.stderr)


class R4DamagedHistoryTests(unittest.TestCase):
    def test_a_damaged_history_file_is_unknown_not_a_crash(self):
        with tempfile.TemporaryDirectory() as folder:
            damaged = Path(folder) / "history.db"
            damaged.write_bytes(b"this is not a database" * 100)
            self.assertEqual(w.heartbeat(damaged), w.HEARTBEAT_UNKNOWN)
            self.assertIsNone(w.heartbeat(Path(folder) / "absent.db"))      # no history yet is a different thing

    def test_an_unreadable_history_never_causes_a_restart(self):
        world = World()
        world.beat = w.HEARTBEAT_UNKNOWN
        for _ in range(120):
            self.assertEqual(world.step(), w.OK)
        self.assertEqual(world.calls, [])

    def test_a_damaged_history_file_is_a_named_config_problem(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            (Path(folder) / "state").mkdir()
            (Path(folder) / "state" / "history.db").write_bytes(b"this is not a database" * 100)
            self.assertIn("cannot be written", w.station_problem(config))
            self.assertFalse(s.can_pick(config))

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can write any file")
    def test_a_history_file_that_cannot_be_written_blocks_picking(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            self.assertEqual(run_cli(s, "--config", config, "next")[0], 0)
            database = Path(folder) / "state" / "history.db"
            database.chmod(0o444)
            try:
                self.assertFalse(s.can_pick(config))
            finally:
                database.chmod(0o644)
            self.assertTrue(s.can_pick(config))

    def test_one_failing_check_does_not_end_the_watchdog(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            with mock.patch.object(w.Watch, "step", side_effect=RuntimeError("boom")), \
                    mock.patch.object(w, "log") as logged:
                self.assertEqual(w.run(config, once=True), 1)
            self.assertTrue(any("boom" in str(call) for call in logged.call_args_list))


class R5TypoDoesNotSwitchOffRecoveryTests(unittest.TestCase):
    def test_a_hang_is_restarted_when_episodes_can_still_be_picked(self):
        world = World()
        world.problem, world.blocked, world.beat = "invalid YAML in catalog.yaml", False, NOW - 99999
        self.assertEqual(world.step(), w.RESTART)
        self.assertEqual(world.calls, ["restart"])

    def test_no_restart_when_nothing_can_be_picked(self):
        world = World()
        world.problem, world.blocked, world.beat = "file not found: config.yaml", True, NOW - 99999
        for _ in range(20):
            self.assertEqual(world.step(), w.CONFIG)
        self.assertEqual(world.calls, [])

    def test_can_pick_tells_the_two_cases_apart(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            self.assertTrue(s.can_pick(config))
            self.assertEqual(run_cli(s, "--config", config, "next")[0], 0)        # saves the last good copy
            catalog = Path(folder) / "catalog.yaml"
            good = catalog.read_text(encoding="utf-8")
            catalog.write_text("- id: e1\n  file: [unclosed\n", encoding="utf-8")
            self.assertTrue(s.can_pick(config))                                   # typo, but still airing
            catalog.write_text(good, encoding="utf-8")
            for item in (Path(folder) / "library").iterdir():
                item.unlink()
            self.assertFalse(s.can_pick(config))                                  # nothing to air
            config.write_text("cooldown_hours: [unclosed\n", encoding="utf-8")
            self.assertFalse(s.can_pick(config))


class R2StationFolderTests(unittest.TestCase):
    def refused(self, config, phrase):
        with self.assertRaises(s.ConfigError) as caught:
            s.check_station(config)
        self.assertIn(phrase, str(caught.exception))

    def test_everything_must_live_inside_the_station_folder(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as elsewhere:
            config = make_station(folder)
            station = Path(folder).resolve()
            self.assertIn("3 playable", s.check_station(config))
            base = "cooldown_hours: 96\ntopic_gap: 0\npaths:\n"
            shutil.copytree(station / "library", Path(elsewhere) / "library")
            config.write_text(base + f"  library_root: {Path(elsewhere).resolve() / 'library'}\n", encoding="utf-8")
            self.refused(config, "must be relative to the station folder")
            config.write_text(base + f"  library_root: {station / 'library'}\n", encoding="utf-8")
            self.refused(config, "must be relative to the station folder")       # absolute, even though inside
            config.write_text(base + "  library_root: ../somewhere\n", encoding="utf-8")
            self.refused(config, "points outside the station folder")
            config.write_text(base + "  library_root: library\n  history_db: ../history.db\n", encoding="utf-8")
            self.refused(config, "points outside the station folder")

    def test_catalog_files_may_not_lead_outside(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as elsewhere:
            config = make_station(folder)
            station = Path(folder).resolve()
            outside = Path(elsewhere).resolve() / "real.mp4"
            outside.write_bytes(b"x")
            catalog = station / "catalog.yaml"
            good = catalog.read_text(encoding="utf-8")
            catalog.write_text(good + f"- id: abs\n  file: {outside}\n  duration_s: 600\n", encoding="utf-8")
            self.refused(config, "episode abs")
            catalog.write_text(good + "- id: up\n  file: ../../etc/hostname\n  duration_s: 600\n", encoding="utf-8")
            self.refused(config, "episode up")
            (station / "library" / "link.mp4").symlink_to(outside)
            catalog.write_text(good + "- id: link\n  file: link.mp4\n  duration_s: 600\n", encoding="utf-8")
            self.refused(config, "episode link")
            catalog.write_text(good, encoding="utf-8")
            self.assertIn("3 playable", s.check_station(config))


class R6RenamedEpisodeTests(unittest.TestCase):
    def test_a_file_under_a_new_id_still_rests_its_window(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder, count=3, cooldown=96)
            first = Path(run_cli(s, "--config", config, "next", "--plain")[1].strip()).name
            catalog = Path(folder) / "catalog.yaml"
            catalog.write_text(catalog.read_text(encoding="utf-8").replace(
                f"- id: {first[:-4]}\n", "- id: renamed\n"), encoding="utf-8")
            second = Path(run_cli(s, "--config", config, "next", "--plain")[1].strip()).name
            third = Path(run_cli(s, "--config", config, "next", "--plain")[1].strip()).name
            self.assertEqual(len({first, second, third}), 3)

    def test_the_report_counts_repeats_by_file(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        old = s.Episode(id="old-name", title="t", file="same.mp4", duration_s=600.0)
        new = s.Episode(id="new-name", title="t", file="same.mp4", duration_s=600.0)
        history.record(s.Pick(old, 1, "normal"), started_at=T0, picked_at=T0)
        history.record(s.Pick(new, 1, "normal"), started_at=T0 + 900, picked_at=T0 + 900)
        self.assertEqual(s.repeats_inside_window(history.rows(), 96), 0)
        self.assertEqual(s.repeats_inside_window(history.rows(by_file=True), 96), 1)
        self.assertEqual(history.last_played_files(), {"same.mp4": T0 + 900})

    def test_the_report_command_counts_a_renamed_file_as_a_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            history = s.History(Path(folder) / "state" / "history.db")
            now = time.time()
            for n, name in enumerate(("old-name", "new-name")):
                episode = s.Episode(id=name, title="t", file="e0.mp4", duration_s=600.0)
                history.record(s.Pick(episode, 1, "normal"), started_at=now - 1800 + 900 * n,
                               picked_at=now - 1800 + 900 * n)
                history.mark_aired(name, now - 1800 + 900 * n)
            history.close()
            code, out, _err = run_cli(s, "--config", config, "report", "--hours", "24")
            self.assertEqual(code, 1)
            self.assertIn("2 episodes", out)
            self.assertIn("1 distinct", out)                  # one file, whatever it was called
            self.assertIn("1 repeats inside", out)

    def test_history_from_before_files_were_recorded_still_works(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        history.conn.execute("INSERT INTO plays (episode_id, started_at, duration_s, pool_size, reason, picked_at)"
                             " VALUES ('e0', ?, 600, 1, 'normal', ?)", (T0, T0))
        self.assertEqual(history.last_played_files(), {})
        self.assertEqual(history.rows(by_file=True)[0][1], "e0")


class R7LostReportTests(unittest.TestCase):
    def setUp(self):
        self.history = s.History(":memory:")
        self.addCleanup(self.history.close)
        self.x = s.Episode(id="x", title="x", file="x.mp4", duration_s=3600.0)
        self.y = s.Episode(id="y", title="y", file="y.mp4", duration_s=3600.0)

    def test_a_pick_with_no_report_counts_from_the_next_reported_airing(self):
        self.history.record(s.Pick(self.x, 1, "normal"), started_at=T0, picked_at=T0 - 3600)
        self.assertEqual(self.history.last_played()["x"], T0)             # nothing later yet: planned time
        self.history.record(s.Pick(self.y, 1, "normal"), started_at=T0 + 3600, picked_at=T0 + 300)
        self.history.mark_aired("y", T0 + 3900)                           # a bumper delayed everything 300 s
        self.assertEqual(self.history.last_played()["x"], T0 + 3900)      # x started before that, at the latest
        self.assertEqual(self.history.last_played_files()["x.mp4"], T0 + 3900)

    def test_a_long_history_with_many_lost_reports_is_still_quick(self):
        rows = [("e%d" % (n % 300), T0 + 2700.0 * n, 2700.0, 1, "normal", T0 + 2700.0 * n,
                 None if n % 25 == 0 else T0 + 2700.0 * n, "e%d.mp4" % (n % 300)) for n in range(60000)]
        self.history.conn.executemany(
            "INSERT INTO plays (episode_id, started_at, duration_s, pool_size, reason, picked_at, aired_at, file)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)                 # about five years, one report in 25 lost
        began = time.perf_counter()
        last = self.history.last_played()
        self.history.last_played_files()
        took = time.perf_counter() - began
        self.assertEqual(len(last), 300)
        self.assertLess(took, 3.0, f"reading 60,000 history rows took {took:.1f} s")

    def test_a_reported_airing_keeps_its_own_time(self):
        self.history.record(s.Pick(self.x, 1, "normal"), started_at=T0, picked_at=T0)
        self.history.mark_aired("x", T0 + 5)
        self.history.record(s.Pick(self.y, 1, "normal"), started_at=T0 + 3600, picked_at=T0 + 6)
        self.history.mark_aired("y", T0 + 3900)
        self.assertEqual(self.history.last_played()["x"], T0 + 5)

    def test_the_window_holds_after_a_lost_report_and_a_bumper(self):
        library = [self.x, self.y] + [s.Episode(id=f"f{n}", title="f", file=f"f{n}.mp4", duration_s=3600.0)
                                      for n in range(2)]
        rules = s.Rules(cooldown_hours=3, topic_gap=0)
        self.history.record(s.Pick(self.x, 1, "normal"), started_at=T0, picked_at=T0 - 3600)   # really began T0 + 300
        self.history.record(s.Pick(self.y, 1, "normal"), started_at=T0 + 3600, picked_at=T0 + 300)
        self.history.mark_aired("y", T0 + 3900)
        too_soon = T0 + 3 * 3600 + 100                 # 3 h after the planned start, but only 2 h 57 min after the real one
        for seed in range(30):
            with self.history.locked():
                pass
            pick = s.pick_next(library, rules, self.history.last_played(), ["y"], too_soon, random.Random(seed))
            self.assertNotEqual(pick.episode.id, "x")


class R10ClockTests(unittest.TestCase):
    def test_floor_sizes(self):
        def floor(count, minutes, window_hours, disabled=0):
            episodes = [s.Episode(id=f"e{n}", title="e", file=f"e{n}.mp4", duration_s=minutes * 60.0,
                                  enabled=n >= disabled) for n in range(count + disabled)]
            return s.recent_floor(episodes, s.Rules(cooldown_hours=window_hours))
        self.assertEqual(floor(300, 45, 96), 128)       # the window, counted in episodes
        self.assertEqual(floor(100, 45, 96), 50)        # but never more than half the library
        self.assertEqual(floor(100, 45, 96, disabled=40), 50)      # disabled episodes do not count
        self.assertEqual([floor(n, 10, 96) for n in (0, 1, 2, 3, 8)], [0, 0, 1, 1, 4])
        self.assertEqual(floor(300, 45, 0), 0)          # no window, no floor

    def test_recently_aired_episodes_wait_even_if_their_times_look_old(self):
        with tempfile.TemporaryDirectory() as folder:
            history = s.History(Path(folder) / "h.db")
            episodes = [s.Episode(id=f"e{n}", title="e", file=f"e{n}.mp4", duration_s=600.0) for n in range(8)]
            month = 30 * 86400.0
            for n, episode in enumerate(episodes[:2]):                    # aired while the clock was a month slow
                history.record(s.Pick(episode, 1, "normal"), started_at=T0 - month + n, picked_at=T0 - month + n)
                history.mark_aired(episode.id, T0 - month + n)
            for seed in range(40):
                clone = s.History(":memory:")
                history.conn.backup(clone.conn)
                pick, _ = s.schedule_next(episodes, s.Rules(cooldown_hours=96), clone, T0, random.Random(seed))
                clone.close()
                self.assertNotIn(pick.episode.id, ("e0", "e1"))
            history.close()

    def test_the_fallback_also_leaves_recently_aired_episodes_alone(self):
        episodes = [s.Episode(id=f"e{n}", title="e", file=f"e{n}.mp4", duration_s=600.0) for n in range(8)]
        rules = s.Rules(cooldown_hours=1000, topic_gap=0)             # library far shorter than the window
        last_played = {f"e{n}": T0 - 3600.0 * (8 - n) for n in range(8)}
        last_played["e6"] = T0 - 40 * 86400.0          # aired second to last, stamped by a clock a month slow
        recent = ["e7", "e6", "e5"]
        for seed in range(20):
            pick = s.pick_next(episodes, rules, last_played, recent, T0, random.Random(seed),
                               floor_ids=frozenset(recent[:2]))
            self.assertEqual(pick.reason, s.REASON_COOLDOWN_EXHAUSTED)
            self.assertEqual(pick.episode.id, "e0")    # the one that truly rested longest, not the mis-stamped one

    def test_a_clock_behind_the_history_stops_picking(self):
        history = s.History(":memory:")
        self.addCleanup(history.close)
        episodes = [s.Episode(id=f"e{n}", title="e", file=f"e{n}.mp4", duration_s=600.0) for n in range(4)]
        s.schedule_next(episodes, s.Rules(), history, T0, random.Random(1))
        s.schedule_next(episodes, s.Rules(), history, T0 - s.CLOCK_SLACK_S, random.Random(1))   # small steps back are fine
        with self.assertRaises(s.ConfigError) as caught:
            s.schedule_next(episodes, s.Rules(), history, T0 - 86400, random.Random(1))
        self.assertIn("clock", str(caught.exception))
        self.assertEqual(len(history.rows()), 2)                          # the refused pick left no row

    def test_can_pick_is_false_while_the_clock_is_behind(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            self.assertTrue(s.can_pick(config))
            history = s.History(Path(folder) / "state" / "history.db")
            episode = s.Episode(id="e0", title="t", file="e0.mp4", duration_s=600.0)
            ahead = time.time() + 86400
            history.record(s.Pick(episode, 1, "normal"), started_at=ahead, picked_at=ahead)
            history.close()
            self.assertFalse(s.can_pick(config))

    def test_fix_clock_ends_the_stop_after_the_clock_ran_ahead(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            database = Path(folder) / "state" / "history.db"
            history = s.History(database)
            now = time.time()
            early = s.Episode(id="e0", title="t", file="e0.mp4", duration_s=600.0)
            late = s.Episode(id="e1", title="t", file="e1.mp4", duration_s=600.0)
            history.record(s.Pick(early, 1, "normal"), started_at=now - 7200, picked_at=now - 7200)
            history.mark_aired("e0", now - 7200)
            history.record(s.Pick(late, 1, "normal"), started_at=now + 86400, picked_at=now + 86400)
            history.mark_aired("e1", now + 86400)                # written while the clock was a day ahead
            history.close()
            code, _out, err = run_cli(s, "--config", config, "next")
            self.assertEqual(code, 2)
            self.assertIn("fix-clock", err)
            with mock.patch.object(s, "clock_synchronized", return_value=True):
                code, out, _err = run_cli(s, "--config", config, "fix-clock", "--apply")
            self.assertEqual(code, 0)
            self.assertIn("1 history entries", out)
            history = s.History(database)
            last = history.last_played()
            history.close()
            self.assertAlmostEqual(last["e1"], time.time(), delta=5)      # rests a full window from now
            self.assertAlmostEqual(last["e0"], now - 7200, delta=1)      # entries that were right are untouched
            code, out, _err = run_cli(s, "--config", config, "next", "--plain")
            self.assertEqual(code, 0)
            self.assertTrue(out.strip().endswith("e2.mp4"))               # the only one outside its window

    def test_the_station_check_names_a_wrong_clock(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_station(folder)
            run_cli(s, "--config", config, "next")
            self.assertIn("3 playable", s.check_station(config))
            messages = []
            for hours_behind in (24, 23, 2):
                with self.assertRaises(s.ConfigError) as caught:
                    s.check_station(config, now=time.time() - hours_behind * 3600)
                messages.append(str(caught.exception))
            self.assertIn("clock", messages[0])
            self.assertEqual(len(set(messages)), 1)       # same words every time: one alert, not one a minute


class R14SlugTests(unittest.TestCase):
    def test_accented_names_keep_their_letters(self):
        self.assertEqual(prep.slug("\u00c9pisode sp\u00e9cial n\u00b02"), "episode-special-n-2")
        self.assertEqual(prep.slug("Bj\u00f6rk & Stra\u00dfe"), "bjork-stra-e")
        self.assertTrue(s.ID_PATTERN.fullmatch(prep.slug("\u00c9pisode sp\u00e9cial n\u00b02")))


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg and ffprobe are needed for the real-clip tests")
class R8PrepChecksItsOwnWorkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        root = Path(cls.folder.name)
        cls.master, cls.short_sound = root / "master.mp4", root / "short_sound.mp4"
        base = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
                "-f", "lavfi", "-i", "sine=frequency=440"]
        subprocess.run(base + ["-t", "10", "-pix_fmt", "yuv420p", str(cls.master)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-t", "6", "-i", "testsrc=size=160x120:rate=10",
                        "-f", "lavfi", "-t", "2", "-i", "sine=frequency=440", "-pix_fmt", "yuv420p",
                        str(cls.short_sound)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)
        self.target = self.root / "lib" / "t.mp4"

    def test_a_cut_running_past_the_end_is_refused(self):
        for cut in ((4.0, 60.0), (10.0, 12.0), (30.0, 40.0)):
            with self.subTest(cut=cut), self.assertRaises(prep.PrepError) as caught:
                prep.normalize(self.master, self.target, SMALL, cut, force=False)
            self.assertIn("past the end of the master", str(caught.exception))
        self.assertFalse(self.target.exists())
        prep.normalize(self.master, self.target, SMALL, (6.0, 10.3), force=False)     # ends at the end: fine
        self.assertAlmostEqual(prep.probe_duration(self.target), 6.0, delta=0.5)

    def test_sound_that_stops_early_is_padded_to_the_picture_and_said_so(self):
        streams = prep.probe_streams(self.short_sound)
        self.assertLess(streams["audio"], 3)
        self.assertGreater(streams["video"], 5)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            prep.normalize(self.short_sound, self.target, SMALL, None, force=False)
        made = prep.probe_streams(self.target)
        self.assertAlmostEqual(made["video"], 6.0, delta=0.5)
        self.assertAlmostEqual(made["audio"], 6.0, delta=0.5)
        self.assertIn("the sound is", err.getvalue())

    def test_a_prepared_file_of_the_wrong_length_never_reaches_the_library(self):
        real = prep.probe_streams
        answers = iter([real(self.master), {"video": 4.0, "audio": 4.0}])
        with mock.patch.object(prep, "probe_streams", side_effect=lambda path: next(answers)):
            with self.assertRaises(prep.PrepError) as caught:
                prep.normalize(self.master, self.target, SMALL, None, force=False)
        self.assertIn("should be 10.0 s", str(caught.exception))
        self.assertEqual(list(self.target.parent.iterdir()), [])

    def station(self):
        config = self.root / "config.yaml"
        config.write_text("cooldown_hours: 1\npaths:\n  library_root: library\n"
                          "format:\n  width: 320\n  height: 240\n  fps: 10\n  video_kbps: 300\n", encoding="utf-8")
        return config

    def test_bumper_command_puts_the_clip_with_the_bumpers(self):
        config = self.station()
        master = self.root / "Station \u00cddent.mp4"
        shutil.copy(self.master, master)
        self.assertEqual(prep.main(["--config", str(config), "bumper", str(master)]), 0)
        self.assertTrue((self.root / "media" / "bumpers" / "station-ident.mp4").is_file())
        self.assertFalse((self.root / "catalog.yaml").exists())

    def test_check_with_durations_catches_a_catalog_that_disagrees_with_the_file(self):
        config = self.station()
        self.assertEqual(prep.main(["--config", str(config), "add", str(self.master), "--id", "e1"]), 0)
        self.assertEqual(prep.main(["--config", str(config), "standby", str(self.master)]), 0)
        self.assertEqual(run_cli(s, "--config", config, "check", "--durations")[0], 0)
        catalog = self.root / "catalog.yaml"
        text = catalog.read_text(encoding="utf-8")
        self.assertIn("duration_s: 10.", text)
        catalog.write_text(text.replace("duration_s: 10.", "duration_s: 610.", 1), encoding="utf-8")  # a slip of the hand
        self.assertEqual(run_cli(s, "--config", config, "check")[0], 0)                  # the quick check cannot see it
        code, _out, err = run_cli(s, "--config", config, "check", "--durations")
        self.assertEqual(code, 2)
        self.assertIn("episode e1", err)
        self.assertIn("the file is 10.", err)


if __name__ == "__main__":
    unittest.main()
