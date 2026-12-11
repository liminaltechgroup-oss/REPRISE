"""Behavior contract added after the re-reads of the 0.3.1 documentation fixes (Z15, Z17, Z18, Z22, Z24 to Z27, Z31 to Z34, Z36, Z37).

See docs/AUDIT-0.3.md, section 9.
"""
import ast
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from playout import prep  # noqa: E402
from playout import scheduler as s  # noqa: E402
from playout import watchdog as w  # noqa: E402
from test_review import run_cli  # noqa: E402

HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0


def make_clip(path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", "-pix_fmt", "yuv420p", str(path)],
                   check=True)


def make_clip_station(folder, files=("e1", "e2", "e3")):
    """A station whose library files are real 2-second clips, so that --durations can tell a file that
    can be read from one that cannot. Each entry of files is a path under library/, without .mp4."""
    root = Path(folder).resolve()
    for sub in ("library", "media", "state"):
        (root / sub).mkdir(exist_ok=True)
    clip = root / "clip.mp4"
    make_clip(clip)
    lines = []
    for name in files:
        target = root / "library" / f"{name}.mp4"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(clip, target)
        lines.append(f"- id: {Path(name).name}\n  file: {name}.mp4\n  duration_s: 2\n")
    shutil.copyfile(clip, root / "media" / "standby.mp4")
    clip.unlink()
    (root / "catalog.yaml").write_text("".join(lines), encoding="utf-8")
    (root / "config.yaml").write_text("cooldown_hours: 1\ntopic_gap: 0\npaths:\n  library_root: library\n",
                                      encoding="utf-8")
    return root / "config.yaml"


def path_methods_raising_under(folder_name, below):
    """Make pathlib answer as Python 3.10 to 3.13 do for a path inside a folder this user may not enter:
    is_file, is_dir, exists and is_symlink raise PermissionError (Python 3.14 answers False instead).
    Only for paths under the folder `below` whose part below it names folder_name, so that the folders
    the test itself runs in (whatever they are called) are left alone."""
    base = Path(below).resolve().parts
    patches = []
    for name in ("is_file", "is_dir", "exists", "is_symlink"):
        original = getattr(Path, name)

        def answer(self, *args, _original=original, **kwargs):
            parts = Path(self).parts
            if parts[:len(base)] == base and folder_name in parts[len(base):-1]:
                raise PermissionError(13, "Permission denied", str(self))
            return _original(self, *args, **kwargs)
        patches.append(mock.patch.object(Path, name, answer))
    return patches


def no_proxy_for_the_receiver():
    """urllib takes a proxy from the environment; the local receiver must be reached directly (Z34)."""
    return mock.patch.dict(os.environ, {"no_proxy": "127.0.0.1", "NO_PROXY": "127.0.0.1"})


class Receiver:
    """A local webhook: records what it is sent; /moved answers with a redirect to /hook."""

    def __init__(self):
        self.requests = []
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                owner.requests.append((self.command, self.path, dict(self.headers), body))
                if self.path == "/moved":
                    self.send_response(301)
                    self.send_header("Location", "/hook")
                else:
                    self.send_response(204)
                self.end_headers()
            do_GET = do_POST = answer

            def log_message(self, *args):
                pass
        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg is needed")
class Z18MissingFileWarnsAndStartsTests(unittest.TestCase):
    """Moved here from test_review4.py (where it was skipped as root, Z17) and made to tell a warning
    (exit 2: run.sh warns and starts) from a refusal (exit 4: run.sh refuses)."""

    def test_a_missing_file_is_named_and_the_other_files_still_count_as_readable(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_clip_station(folder)
            (Path(folder) / "library" / "e2.mp4").unlink()
            measured, problems = s.check_durations(config)
            self.assertEqual(measured, 3)                    # the missing file is counted, not passed over
            self.assertEqual(len(problems), 1)
            self.assertIn("episode e2: e2.mp4 is missing from", problems[0])
            code, _out, err = run_cli(s, "--config", config, "check", "--durations")
            self.assertEqual(code, 2)                        # a warning: run.sh starts the stream
            self.assertIn("episode e2: e2.mp4 is missing from", err)
            self.assertIn("1 of 3 enabled files have a problem", err)
            self.assertIn("2 of 3 can be read", err)
            code, _out, _err = run_cli(s, "--config", config, "check")
            self.assertEqual(code, 0)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg is needed")
class Z22ClosedFolderTests(unittest.TestCase):
    @unittest.skipIf(AS_ROOT, "root can enter any folder")
    def test_a_file_in_a_folder_this_user_may_not_enter_is_skipped_and_named(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_clip_station(folder, ("e1", "e2", "closed/e3"))
            closed = Path(folder) / "library" / "closed"
            closed.chmod(0o000)
            try:
                summary = s.check_station(config)
                self.assertIn("2 playable episodes", summary)
                measured, problems = s.check_durations(config)
                self.assertEqual(measured, 3)
                self.assertEqual(len(problems), 1)
                self.assertIn("episode e3: closed/e3.mp4 cannot be read as a media file: this user may not "
                              "enter a folder on its path", problems[0])
                code, _out, err = run_cli(s, "--config", config, "check", "--durations")
                self.assertEqual(code, 2)
                self.assertIn("2 of 3 can be read", err)
                code, out, _err = run_cli(s, "--config", config, "next")
                self.assertEqual(code, 0)
                self.assertNotIn("closed/e3.mp4", out)
            finally:
                closed.chmod(0o755)

    def test_pythons_whose_path_methods_raise_in_a_closed_folder_still_get_an_answer(self):
        """The engine image runs Python 3.13, whose Path.is_file() raises there; one such file must not
        stop every pick. Shown with pathlib made to answer as 3.10 to 3.13 do, so that it runs on any
        Python and as root."""
        with tempfile.TemporaryDirectory() as folder:
            config = make_clip_station(folder, ("e1", "e2", "closed/e3"))
            patches = path_methods_raising_under("closed", folder)
            for patch in patches:
                patch.start()
            try:
                s.check_station(config)
                s.check_durations(config)
                code, out, _err = run_cli(s, "--config", config, "next")
                self.assertEqual(code, 0)
                self.assertIn(".mp4", out)
            finally:
                for patch in patches:
                    patch.stop()

    def test_a_standby_clip_in_a_folder_that_raises_is_still_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_clip_station(folder)
            patches = path_methods_raising_under("media", folder)
            for patch in patches:
                patch.start()
            try:
                self.assertIn("3 playable episodes", s.check_station(config))
            finally:
                for patch in patches:
                    patch.stop()


class Z15AlertsNameTheirSenderTests(unittest.TestCase):
    def test_an_alert_carries_a_named_user_agent_and_the_content_body(self):
        receiver = Receiver()
        try:
            with mock.patch.object(w, "log") as log, no_proxy_for_the_receiver():
                w.send_alert(receiver.url + "/hook", "engine down")
            self.assertEqual(len(receiver.requests), 1)
            method, path, headers, body = receiver.requests[0]
            self.assertEqual((method, path), ("POST", "/hook"))
            self.assertEqual(headers.get("User-Agent"), "REPRISE-watchdog")     # not urllib's own
            self.assertEqual(headers.get("Content-Type"), "application/json")
            self.assertEqual(json.loads(body.decode("utf-8")), {"content": "engine down"})
            self.assertEqual(log.call_count, 1)                                 # the ALERT line, no failure
        finally:
            receiver.close()


class Z24AlertAnsweredByARedirectTests(unittest.TestCase):
    def test_a_redirect_is_reported_as_not_delivered_and_not_followed(self):
        receiver = Receiver()
        try:
            with mock.patch.object(w, "log") as log, no_proxy_for_the_receiver():
                w.send_alert(receiver.url + "/moved", "engine down")
            self.assertEqual([(m, p) for m, p, _h, _b in receiver.requests], [("POST", "/moved")])
            lines = [call.args[0] for call in log.call_args_list]
            self.assertEqual(len(lines), 2)
            self.assertIn("alert could not be delivered", lines[1])
            self.assertIn("301", lines[1])
        finally:
            receiver.close()


class Z25NoPathlibFileTestsTests(unittest.TestCase):
    """Before Python 3.14, Path.is_file(), exists(), is_dir() and is_symlink() raise PermissionError for a
    path inside a folder this user may not enter (Z22, Z25). The three programs use os.path instead."""

    def test_the_programs_never_call_a_pathlib_file_test(self):
        found = []
        for program in ("scheduler.py", "prep.py", "watchdog.py"):
            tree = ast.parse((ROOT / "playout" / program).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                        and node.func.attr in ("is_file", "exists", "is_dir", "is_symlink") \
                        and ast.unparse(node.func.value) != "os.path":
                    found.append(f"{program}:{node.lineno} .{node.func.attr}()")
        self.assertEqual(found, [])

    def test_the_watchdog_history_tests_answer_where_pathlib_would_raise(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "state").mkdir()
            history = Path(folder) / "state" / "history.db"
            patches = path_methods_raising_under("state", folder)
            for patch in patches:
                patch.start()
            try:
                self.assertIsNone(w.heartbeat(history))             # no file yet, folder open: no history
                self.assertEqual(w.airing_stall(history), (0, None, None))
            finally:
                for patch in patches:
                    patch.stop()

    @unittest.skipIf(AS_ROOT, "root can enter any folder")
    def test_a_state_folder_the_watchdog_may_not_enter_is_unknown(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "state"
            state.mkdir()
            s.History(state / "history.db").close()
            state.chmod(0o000)
            try:
                self.assertEqual(w.heartbeat(state / "history.db"), w.HEARTBEAT_UNKNOWN)
                self.assertEqual(w.airing_stall(state / "history.db"), (0, None, None))
            finally:
                state.chmod(0o755)


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg is needed")
@unittest.skipIf(AS_ROOT, "root can enter any folder and write any file")
class Z26FoldersAndFilesThisUserMayNotUseTests(unittest.TestCase):
    def test_a_standby_clip_in_a_folder_this_user_may_not_enter_is_named_as_such(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_clip_station(folder)
            media = Path(folder) / "media"
            media.chmod(0o000)
            try:
                code, _out, err = run_cli(s, "--config", config, "check")
                self.assertEqual(code, 2)
                self.assertIn("standby clip cannot be seen: this user may not enter a folder", err)
            finally:
                media.chmod(0o755)

    def test_prep_names_a_master_in_a_folder_it_may_not_enter(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_clip_station(folder)
            closed = Path(folder) / "masters"
            closed.mkdir()
            make_clip(closed / "ep.mp4")
            closed.chmod(0o000)
            try:
                code, _out, err = run_cli(prep, "--config", config, "add", str(closed / "ep.mp4"))
                self.assertEqual(code, 2)
                self.assertIn("master cannot be seen: this user may not enter a folder", err)
            finally:
                closed.chmod(0o755)

    def test_prep_refuses_a_catalog_it_may_not_write_before_any_work(self):
        """Z26 made this a one-line error instead of a traceback; Z37 makes it come before the encode, with
        nothing left in the library."""
        with tempfile.TemporaryDirectory() as folder:
            config = make_clip_station(folder)
            master = Path(folder) / "new.mp4"
            make_clip(master)
            catalog = Path(folder) / "catalog.yaml"
            catalog.chmod(0o444)
            try:
                with mock.patch.object(prep, "measure_loudness", side_effect=AssertionError("encoding began")):
                    code, _out, err = run_cli(prep, "--config", config, "add", str(master))
                self.assertEqual(code, 2)
                self.assertIn("catalog.yaml cannot be written by this user; nothing was changed", err)
                self.assertFalse((Path(folder) / "library" / "new.mp4").exists())
            finally:
                catalog.chmod(0o644)

    def test_a_standby_clip_this_user_may_not_read_is_named(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_clip_station(folder)
            standby = Path(folder) / "media" / "standby.mp4"
            standby.chmod(0o000)
            try:
                code, _out, err = run_cli(s, "--config", config, "check")
                self.assertEqual(code, 2)
                self.assertIn("standby clip cannot be read by this user", err)
            finally:
                standby.chmod(0o644)

    def test_prep_refuses_a_library_folder_it_may_not_write_before_encoding(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_clip_station(folder)
            master = Path(folder) / "new.mp4"
            make_clip(master)
            library = Path(folder) / "library"
            library.chmod(0o555)
            try:
                with mock.patch.object(prep, "measure_loudness", side_effect=AssertionError("encoding began")):
                    code, _out, err = run_cli(prep, "--config", config, "add", str(master))
                self.assertEqual(code, 2)
                self.assertIn("cannot be written by this user; nothing was changed", err)
            finally:
                library.chmod(0o755)

    def test_prep_catalog_reports_a_catalog_it_may_not_write_as_its_own_error(self):
        """The last-resort handler in prep's main (Z26): an OSError no earlier test turns into a PrepError."""
        with tempfile.TemporaryDirectory() as folder:
            config = make_clip_station(folder)
            make_clip(Path(folder) / "library" / "extra.mp4")
            catalog = Path(folder) / "catalog.yaml"
            catalog.chmod(0o444)
            try:
                code, _out, err = run_cli(prep, "--config", config, "catalog")
                self.assertEqual(code, 2)
                self.assertIn("prep: error:", err)
                self.assertIn("Permission denied", err)
            finally:
                catalog.chmod(0o644)

    def test_prep_names_a_library_folder_it_may_not_read(self):
        with tempfile.TemporaryDirectory() as folder:
            config = make_clip_station(folder)
            library = Path(folder) / "library"
            library.chmod(0o000)
            try:
                code, _out, err = run_cli(prep, "--config", config, "catalog")
                self.assertEqual(code, 2)
                self.assertIn("the library folder cannot be read by this user", err)
            finally:
                library.chmod(0o755)


class Z33ReportHourTests(unittest.TestCase):
    def test_a_report_hour_that_is_not_a_whole_hour_of_the_day_is_refused(self):
        for value in ("24", "99", "9.5"):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"REPORT_HOUR": value}), \
                    mock.patch.object(w, "log") as log, mock.patch.object(w, "docker") as docker:
                self.assertEqual(w.main(["--config", "config.yaml", "--once"]), 2)
                self.assertIn("REPORT_HOUR must be a whole hour from 0 to 23", log.call_args.args[0])
                docker.assert_not_called()


class Z36WatchdogSettingsTests(unittest.TestCase):
    def refused(self, env, message):
        with mock.patch.dict(os.environ, env), mock.patch.object(w, "log") as log, \
                mock.patch.object(w, "docker") as docker:
            self.assertEqual(w.main(["--config", "config.yaml", "--once"]), 2)
            self.assertIn(message, log.call_args.args[0])
            docker.assert_not_called()

    def test_nan_and_inf_are_refused_for_every_number_setting(self):
        for name in ("WATCH_INTERVAL_S", "STALL_GRACE_S", "REPORT_HOUR"):
            for value in ("nan", "inf", "1e400"):
                with self.subTest(name=name, value=value):
                    self.refused({name: value}, f"{name} must be a finite number")

    def test_an_alert_address_that_is_not_one_is_refused_at_start(self):
        self.refused({"ALERT_WEBHOOK": "discord.example/hook"}, "ALERT_WEBHOOK must start with https:// or http://")

    def test_half_of_the_youtube_settings_is_refused(self):
        for env in ({"YOUTUBE_API_KEY": "abc", "YOUTUBE_VIDEO_ID": ""},
                    {"YOUTUBE_API_KEY": "", "YOUTUBE_VIDEO_ID": "xyz"}):
            with self.subTest(env=env):
                self.refused(env, "YOUTUBE_API_KEY and YOUTUBE_VIDEO_ID go together")


if __name__ == "__main__":
    unittest.main()
