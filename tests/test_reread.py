"""Behavior contract added after the two re-reads of the 0.3.1 documentation fixes (Z13 to Z23).

See docs/AUDIT-0.3.md, section 9.
"""
import json
import os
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

from playout import scheduler as s  # noqa: E402
from playout import watchdog as w  # noqa: E402
from test_review import run_cli  # noqa: E402

HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0


def make_clip_station(folder, files=("e1", "e2", "e3")):
    """A station whose library files are real 2-second clips, so that --durations can tell a file that
    can be read from one that cannot. Each entry of files is a path under library/, without .mp4."""
    root = Path(folder).resolve()
    for sub in ("library", "media", "state"):
        (root / sub).mkdir(exist_ok=True)
    clip = root / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", "-pix_fmt", "yuv420p", str(clip)],
                   check=True)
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


def path_methods_raising_under(folder_name):
    """Make pathlib answer as Python 3.10 to 3.13 do for a path inside a folder this user may not enter:
    is_file, is_dir, exists and is_symlink raise PermissionError (Python 3.14 answers False instead)."""
    patches = []
    for name in ("is_file", "is_dir", "exists", "is_symlink"):
        original = getattr(Path, name)

        def answer(self, *args, _original=original, **kwargs):
            if folder_name in Path(self).parts[:-1]:
                raise PermissionError(13, "Permission denied", str(self))
            return _original(self, *args, **kwargs)
        patches.append(mock.patch.object(Path, name, answer))
    return patches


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
            patches = path_methods_raising_under("closed")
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
            patches = path_methods_raising_under("media")
            for patch in patches:
                patch.start()
            try:
                self.assertIn("3 playable episodes", s.check_station(config))
            finally:
                for patch in patches:
                    patch.stop()


class Z15AlertsNameTheirSenderTests(unittest.TestCase):
    def test_an_alert_carries_a_named_user_agent_and_the_content_body(self):
        response = mock.MagicMock()
        with mock.patch.object(w.urllib.request, "urlopen", return_value=response) as urlopen, \
                mock.patch.object(w, "log"):
            w.send_alert("https://example.invalid/hook", "engine down")
        request = urlopen.call_args[0][0]
        self.assertEqual(request.get_header("User-agent"), "REPRISE-watchdog")   # not urllib's own
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(json.loads(request.data.decode("utf-8")), {"content": "engine down"})


if __name__ == "__main__":
    unittest.main()
