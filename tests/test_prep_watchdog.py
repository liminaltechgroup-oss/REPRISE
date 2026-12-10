"""Behavior contract for library prep and the watchdog.

The prep safety tests use a real clip made by ffmpeg, so the guard under test is
the only thing that can make them pass. They are skipped when ffmpeg is absent.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from playout import prep, watchdog as w  # noqa: E402
from playout import scheduler as s  # noqa: E402

NOW = 1_800_000_000.0
GRACE = 300.0
HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
SMALL = dict(prep.DEFAULT_FORMAT, width=320, height=240, fps=10, video_kbps=300)


class WatchdogRuleTests(unittest.TestCase):
    def test_stopped_engine_is_started(self):
        self.assertEqual(w.assess(NOW, False, NOW + 600, None, GRACE), w.START)

    def test_healthy_engine_is_left_alone(self):
        self.assertEqual(w.assess(NOW, True, NOW + 600, NOW - 9000, GRACE), w.OK)
        self.assertEqual(w.assess(NOW, True, NOW - 299, NOW - 9000, GRACE), w.OK)

    def test_engine_that_stopped_scheduling_is_restarted(self):
        self.assertEqual(w.assess(NOW, True, NOW - 301, NOW - 9000, GRACE), w.RESTART)

    def test_engine_with_no_history_is_restarted_only_after_the_grace_period(self):
        self.assertEqual(w.assess(NOW, True, None, NOW - 10, GRACE), w.OK)
        self.assertEqual(w.assess(NOW, True, None, NOW - 301, GRACE), w.RESTART)

    def test_fresh_restart_is_not_restarted_again_at_once(self):
        self.assertEqual(w.assess(NOW, True, NOW - 5000, NOW - 20, GRACE), w.OK)


class Scene:
    """A fake world for the watchdog: set the facts, run steps, read what it did."""

    def __init__(self, youtube=False):
        self.running, self.started, self.problem, self.beat = True, NOW - 9000, None, NOW + 600
        self.live = True
        self.docker_calls, self.alerts = [], []
        self.watch = w.Watch(
            grace_s=GRACE,
            container_state=lambda: (self.running, self.started),
            run_docker=lambda action: (self.docker_calls.append(action), (0, ""))[1],
            station_problem=lambda: self.problem,
            heartbeat=lambda: self.beat,
            alert=self.alerts.append,
            log=lambda message: None,
            youtube=(lambda: self.live) if youtube else None,
        )


class WatchLoopTests(unittest.TestCase):
    def test_alert_comes_after_three_failed_checks_and_repeats_hourly(self):
        scene = Scene()
        scene.running = False
        for minute in range(2):
            self.assertEqual(scene.watch.step(NOW + 60 * minute), w.START)
        self.assertEqual(scene.alerts, [])
        scene.watch.step(NOW + 120)
        self.assertEqual(len(scene.alerts), 1)
        self.assertIn("DOWN: 3 checks failed", scene.alerts[0])
        scene.watch.step(NOW + 180)
        self.assertEqual(len(scene.alerts), 1)
        scene.watch.step(NOW + 120 + w.ALERT_REPEAT_S)
        self.assertEqual(len(scene.alerts), 2)
        self.assertEqual(scene.docker_calls, ["start"] * 5)

    def test_recovery_is_announced_and_the_count_starts_over(self):
        scene = Scene()
        scene.running = False
        for minute in range(3):
            scene.watch.step(NOW + 60 * minute)
        scene.running = True
        self.assertEqual(scene.watch.step(NOW + 240), w.OK)
        self.assertIn("recovered after 3", scene.alerts[-1])
        scene.running = False
        scene.watch.step(NOW + 300)
        scene.watch.step(NOW + 360)
        self.assertEqual(len(scene.alerts), 2)            # two new failures: below the threshold again

    def test_short_blips_never_alert(self):
        scene = Scene()
        for cycle in range(4):
            scene.running = False
            scene.beat = NOW + 7200 * cycle + 600         # the engine itself is healthy throughout
            scene.watch.step(NOW + 7200 * cycle)          # two hours apart: blips, not a restart loop
            scene.watch.step(NOW + 7200 * cycle + 30)
            scene.running = True
            scene.watch.step(NOW + 7200 * cycle + 60)
        self.assertEqual(scene.alerts, [])

    def test_hung_engine_is_restarted(self):
        scene = Scene()
        scene.beat = NOW - 301
        self.assertEqual(scene.watch.step(NOW), w.RESTART)
        self.assertEqual(scene.docker_calls, ["restart"])

    def test_config_problem_is_reported_and_never_answered_with_a_restart(self):
        scene = Scene()
        scene.problem, scene.beat = "duplicate episode id: e1", NOW - 99999
        for minute in range(10):
            self.assertEqual(scene.watch.step(NOW + 60 * minute), w.CONFIG)
        self.assertEqual(scene.docker_calls, [])
        self.assertEqual(len(scene.alerts), 1)
        self.assertIn("duplicate episode id: e1", scene.alerts[0])
        scene.watch.step(NOW + w.ALERT_REPEAT_S)
        self.assertEqual(len(scene.alerts), 2)            # reminded once an hour
        scene.problem = "file not found: catalog.yaml"
        scene.watch.step(NOW + w.ALERT_REPEAT_S + 60)
        self.assertIn("file not found", scene.alerts[-1]) # a different problem is reported at once
        scene.problem, scene.beat = None, NOW + 2 * w.ALERT_REPEAT_S
        scene.watch.step(NOW + w.ALERT_REPEAT_S + 120)
        self.assertIn("fixed", scene.alerts[-1])
        self.assertEqual(len(scene.alerts), 4)

    def test_config_problem_with_a_live_engine_keeps_every_other_check_running(self):
        scene = Scene(youtube=True)
        scene.problem, scene.live = "invalid YAML in catalog.yaml", False   # engine picks from the last good copy
        for minute in range(3):
            self.assertEqual(scene.watch.step(NOW + 60 * minute), w.OK)
        self.assertEqual(scene.docker_calls, ["restart"])             # the YouTube check still ran
        self.assertIn("invalid YAML", scene.alerts[0])
        scene.live, scene.beat = True, NOW - 99999                    # now the engine really stalls
        self.assertEqual(scene.watch.step(NOW + 240), w.CONFIG)
        self.assertEqual(scene.docker_calls, ["restart"])

    def test_stopped_engine_is_started_even_with_a_config_problem(self):
        scene = Scene()
        scene.running, scene.problem = False, "bad"
        self.assertEqual(scene.watch.step(NOW), w.START)
        self.assertEqual(scene.docker_calls, ["start"])

    def test_youtube_not_live_gets_one_restart_and_an_alert(self):
        scene = Scene(youtube=True)
        scene.live = False
        scene.watch.step(NOW)
        scene.watch.step(NOW + 60)
        self.assertEqual((scene.docker_calls, scene.alerts), ([], []))
        scene.watch.step(NOW + 120)
        self.assertEqual(scene.docker_calls, ["restart"])
        self.assertIn("NOT live", scene.alerts[0])
        scene.watch.step(NOW + 180)
        scene.watch.step(NOW + 240)
        self.assertEqual((scene.docker_calls, len(scene.alerts)), (["restart"], 1))
        scene.live = True
        scene.watch.step(NOW + 300)
        self.assertIn("live again", scene.alerts[-1])
        scene.live = False
        scene.watch.step(NOW + 360)
        self.assertEqual(len(scene.alerts), 2)            # count started over

    def test_youtube_unknown_is_not_treated_as_down(self):
        scene = Scene(youtube=True)
        scene.live = None
        for minute in range(6):
            scene.watch.step(NOW + 60 * minute)
        self.assertEqual((scene.docker_calls, scene.alerts), ([], []))

    def test_youtube_is_not_asked_while_the_engine_is_down(self):
        scene = Scene(youtube=True)
        scene.running, scene.live = False, False
        for minute in range(2):
            scene.watch.step(NOW + 60 * minute)
        self.assertEqual(scene.watch.youtube_misses, 0)


class YouTubeAnswerTests(unittest.TestCase):
    def ask(self, payload=None, error=None):
        seen = []

        def fetch(url):
            seen.append(url)
            if error:
                raise error
            return payload
        return w.youtube_is_live("KEY123", "VID456", fetch), seen

    def test_live_not_live_missing_and_unreachable(self):
        self.assertIs(self.ask({"items": [{"snippet": {"liveBroadcastContent": "live"}}]})[0], True)
        self.assertIs(self.ask({"items": [{"snippet": {"liveBroadcastContent": "none"}}]})[0], False)
        self.assertIs(self.ask({"items": []})[0], False)
        self.assertIsNone(self.ask(error=OSError("no network"))[0])
        self.assertIsNone(self.ask(payload="not a mapping")[0])

    def test_the_question_names_the_video_and_carries_the_key(self):
        _answer, seen = self.ask({"items": []})
        self.assertEqual(seen, ["https://www.googleapis.com/youtube/v3/videos?part=snippet&id=VID456&key=KEY123"])


class PrepTextTests(unittest.TestCase):
    def test_slug_makes_safe_ids(self):
        self.assertEqual(prep.slug("The Long Night: Ep. 12 (Final)"), "the-long-night-ep-12-final")
        self.assertTrue(s.ID_PATTERN.fullmatch(prep.slug("The Long Night: Ep. 12 (Final)")))
        with self.assertRaises(prep.PrepError):
            prep.slug("???")

    def test_every_file_gets_the_same_format_settings(self):
        fmt = dict(prep.DEFAULT_FORMAT)
        command = " ".join(prep.ffmpeg_command(Path("in.mov"), Path("out.mp4"), fmt, None))
        for expected in ("scale=1920:1080", "fps=30", "-g 60", "-keyint_min 60", "-sc_threshold 0",
                         "-ar 48000", "-ac 2", "loudnorm=I=-16", "-b:v 6000k"):
            self.assertIn(expected, command)
        self.assertNotIn("select=", command)

    def test_cut_is_applied_to_picture_and_sound_alike(self):
        fmt = dict(prep.DEFAULT_FORMAT)
        command = prep.ffmpeg_command(Path("in.mov"), Path("out.mp4"), fmt, (312.0, 398.5))
        graph = command[command.index("-filter_complex") + 1]
        for expected in ("[0:v:0]trim=start=0:end=312.0,", "[0:v:0]trim=start=398.5,",
                         "[0:a:0]atrim=start=0:end=312.0,", "[0:a:0]atrim=start=398.5,",
                         "concat=n=2:v=1:a=0", "concat=n=2:v=0:a=1"):
            self.assertIn(expected, graph)
        self.assertNotIn("-vf", command)
        from_zero = prep.ffmpeg_command(Path("in.mov"), Path("out.mp4"), fmt, (0.0, 30.0))
        graph = from_zero[from_zero.index("-filter_complex") + 1]
        self.assertNotIn("concat", graph)                  # one kept stretch: nothing to join
        self.assertIn("[0:a:0]atrim=start=30.0,", graph)
        measuring = prep.measure_command(Path("in.mov"), fmt, (312.0, 398.5))
        self.assertIn("atrim=start=398.5", measuring[measuring.index("-filter_complex") + 1])
        self.assertNotIn("[vout]", measuring)

    def test_second_pass_uses_the_measured_loudness(self):
        measured = {"input_i": -30.5, "input_tp": -12.0, "input_lra": 3.1, "input_thresh": -41.0, "target_offset": 0.4}
        command = prep.ffmpeg_command(Path("in.mov"), Path("out.mp4"), dict(prep.DEFAULT_FORMAT), None, measured)
        audio = command[command.index("-af") + 1]
        for expected in ("measured_I=-30.5", "measured_TP=-12.0", "measured_LRA=3.1", "measured_thresh=-41.0",
                         "offset=0.4", "linear=true"):
            self.assertIn(expected, audio)

    def test_measurement_is_read_from_ffmpeg_output_or_rejected(self):
        text = ('noise {not json}\n[Parsed_loudnorm_1 @ 0x1]\n{\n"input_i" : "-30.52",\n"input_tp" : "-12.01",\n'
                '"input_lra" : "3.10",\n"input_thresh" : "-41.00",\n"output_i" : "-16.0",\n"target_offset" : "0.40"\n}\n')
        self.assertEqual(prep.parse_measurement(text), {"input_i": -30.52, "input_tp": -12.01, "input_lra": 3.1,
                                                        "input_thresh": -41.0, "target_offset": 0.4})
        self.assertIsNone(prep.parse_measurement("no json here"))
        self.assertIsNone(prep.parse_measurement('{"input_i": "-inf", "input_tp": "-inf", "input_lra": "0.0", '
                                                 '"input_thresh": "-70.0", "target_offset": "inf"}'))
        self.assertIsNone(prep.parse_measurement('{"input_i": "-20"}'))

    def test_appending_keeps_hand_edits_and_stays_loadable(self):
        with tempfile.TemporaryDirectory() as folder:
            catalog = Path(folder) / "catalog.yaml"
            catalog.write_text("# my notes\n- id: a\n  file: a.mp4\n  duration_s: 60   # trimmed", encoding="utf-8")
            prep.append_entry(catalog, prep.make_entry("b", 'Title: with "quotes"', "b.mp4", 61.2345))
            text = catalog.read_text(encoding="utf-8")
            self.assertIn("# my notes", text)
            self.assertIn("# trimmed", text)
            episodes = s.load_catalog(catalog)
            self.assertEqual([e.id for e in episodes], ["a", "b"])
            self.assertEqual(episodes[1].title, 'Title: with "quotes"')
            self.assertEqual(prep.catalog_ids_and_files(catalog), ({"a", "b"}, {"a.mp4", "b.mp4"}))

    def test_duration_update_touches_one_line_only(self):
        with tempfile.TemporaryDirectory() as folder:
            catalog = Path(folder) / "catalog.yaml"
            original = ("# notes\n- id: a\n  file: a.mp4\n  duration_s: 60   # keep me\n"
                        "- id: 'ab'\n  title: other\n  duration_s: 70\n  file: ab.mp4\n")
            catalog.write_text(original, encoding="utf-8")
            self.assertTrue(prep.update_duration(catalog, "ab", 123.45678))
            self.assertEqual(catalog.read_text(encoding="utf-8"), original.replace("duration_s: 70", "duration_s: 123.457"))
            self.assertTrue(prep.update_duration(catalog, "a", 9))
            self.assertIn("duration_s: 9   # keep me", catalog.read_text(encoding="utf-8"))
            self.assertFalse(prep.update_duration(catalog, "zz", 5))
            self.assertEqual(len(s.load_catalog(catalog)), 2)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg and ffprobe are needed for the real-clip tests")
class PrepRealClipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        root = Path(cls.folder.name)
        cls.master, cls.longer, cls.silent = root / "master.mp4", root / "longer.mp4", root / "silent.mp4"

        def make(path, seconds, audio=True, volume="-34dB"):
            command = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10"]
            if audio:
                command += ["-f", "lavfi", "-i", "sine=frequency=440", "-af", f"volume={volume}"]
            subprocess.run(command + ["-t", str(seconds), "-pix_fmt", "yuv420p", str(path)], check=True)
        make(cls.master, 4)
        make(cls.longer, 7)
        make(cls.silent, 2, audio=False)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)

    def test_master_is_never_overwritten(self):
        mine = self.root / "ep.mp4"
        shutil.copy(self.master, mine)
        before = mine.read_bytes()
        with self.assertRaises(prep.PrepError):
            prep.normalize(mine, mine, SMALL, None, force=True)
        self.assertEqual(mine.read_bytes(), before)

    def test_existing_library_file_needs_force(self):
        target = self.root / "lib" / "t.mp4"
        target.parent.mkdir()
        target.write_bytes(b"keep")
        with self.assertRaises(prep.PrepError):
            prep.normalize(self.master, target, SMALL, None, force=False)
        self.assertEqual(target.read_bytes(), b"keep")
        prep.normalize(self.master, target, SMALL, None, force=True)
        self.assertAlmostEqual(prep.probe_duration(target), 4.0, delta=0.4)

    def test_a_late_failure_leaves_nothing_in_the_library(self):
        target = self.root / "lib" / "t.mp4"
        with mock.patch.object(prep, "probe_duration", side_effect=prep.PrepError("probe failed")):
            with self.assertRaises(prep.PrepError):
                prep.normalize(self.master, target, SMALL, None, force=False)
        self.assertEqual(list(target.parent.iterdir()), [])

    def test_master_without_sound_is_refused_with_a_plain_reason(self):
        target = self.root / "lib" / "t.mp4"
        with self.assertRaises(prep.PrepError) as caught:
            prep.normalize(self.silent, target, SMALL, None, force=False)
        self.assertIn("no audio track", str(caught.exception))
        self.assertFalse(target.parent.exists() and list(target.parent.iterdir()))

    def test_prepared_file_has_the_set_format_and_loudness(self):
        target = self.root / "lib" / "t.mp4"
        with mock.patch.object(prep, "ffmpeg_command", wraps=prep.ffmpeg_command) as built:
            prep.normalize(self.master, target, SMALL, None, force=False)
        measured = built.call_args.args[4]
        self.assertIsNotNone(measured)                     # the encode step was given the measurement
        self.assertLess(measured["input_i"], -30)
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                "stream=codec_name,width,height,r_frame_rate,sample_rate,channels",
                                "-of", "csv=p=0", str(target)], capture_output=True, text=True, check=True).stdout
        self.assertIn("h264,320,240,10/1", probe)
        self.assertIn("aac,48000,2", probe)
        before = prep.measure_loudness(self.master, SMALL, None)["input_i"]
        after = prep.measure_loudness(target, SMALL, None)["input_i"]
        self.assertLess(before, -30)                       # the master really was quiet
        self.assertAlmostEqual(after, SMALL["loudness_lufs"], delta=1.5)

    def test_cut_shortens_the_prepared_file(self):
        target = self.root / "lib" / "t.mp4"
        prep.normalize(self.longer, target, SMALL, (2.0, 5.0), force=False)
        self.assertEqual(self.stream_seconds(target), {"video": 4.0, "audio": 4.0})
        from_start = self.root / "lib" / "s.mp4"
        prep.normalize(self.longer, from_start, SMALL, (0.0, 5.0), force=False)
        self.assertEqual(self.stream_seconds(from_start), {"video": 2.0, "audio": 2.0})

    @staticmethod
    def stream_seconds(path):
        """Length of each stream, rounded to the nearest half second."""
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration",
                              "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout
        pairs = (line.split(",") for line in out.split())
        return {kind: round(float(seconds) * 2) / 2 for kind, seconds in pairs}

    def station(self):
        config = self.root / "config.yaml"
        config.write_text("cooldown_hours: 1\npaths:\n  library_root: library\n"
                          "format:\n  width: 320\n  height: 240\n  fps: 10\n  video_kbps: 300\n", encoding="utf-8")
        return config

    def test_rebuilding_with_force_refreshes_the_catalog_duration(self):
        config = self.station()
        self.assertEqual(prep.main(["--config", str(config), "add", str(self.master), "--id", "e1"]), 0)
        self.assertEqual(prep.main(["--config", str(config), "add", str(self.longer), "--id", "e1"]), 2)
        self.assertEqual(prep.main(["--config", str(config), "add", str(self.longer), "--id", "e1", "--force"]), 0)
        episodes = s.load_catalog(self.root / "catalog.yaml")
        self.assertEqual(len(episodes), 1)
        self.assertAlmostEqual(episodes[0].duration_s, 7.0, delta=0.5)

    def test_standby_command_makes_the_clip_and_leaves_the_catalog_alone(self):
        config = self.station()
        self.assertEqual(prep.main(["--config", str(config), "standby", str(self.master)]), 0)
        self.assertTrue((self.root / "media" / "standby.mp4").is_file())
        self.assertFalse((self.root / "catalog.yaml").exists())
        self.assertEqual(prep.main(["--config", str(config), "standby", str(self.master)]), 2)   # needs --force


if __name__ == "__main__":
    unittest.main()
