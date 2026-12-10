#!/usr/bin/env python3
"""Probe: deliberate defects in THIS round's new code that scripts/dev/mutants.py does not contain,
run against the full unit test suite the way mutants.py does (a copy of the repo, one change).
A SURVIVED line means no test watches that behavior.

 1. airing_stall counts dropped picks too (after an engine restart, picks the engine never played).
 2. unreported_count forgets "a later pick has aired" and keeps only "two newer picks exist".
 3. The repeated-hang alert also speaks during a fast loop (the W12 fix undone).
 4. prep's start check allows picture and sound to start 3.5 s apart instead of 0.5 s.
 5. The stall alert ignores the grace period (any 5 picks since the last airing).
Copies live under docs/reviews/pass4/scratch/ and are removed. Run from the repo root:
    python3 docs/reviews/pass4/probes/u5_extra_mutants.py
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRATCH = ROOT / "docs" / "reviews" / "pass4" / "scratch"
S, W, P = "playout/scheduler.py", "playout/watchdog.py", "playout/prep.py"
MUTANTS = [
    ("airing_stall counts dropped picks", S,
     "\"SELECT COUNT(*), MIN(picked_at) FROM plays WHERE dropped = 0 AND seq > COALESCE(\"",
     "\"SELECT COUNT(*), MIN(picked_at) FROM plays WHERE seq > COALESCE(\""),
    ("unreported_count without 'a later pick aired'", S,
     "\" AND (seq < ? OR seq <= ?) AND picked_at >= ?\"",
     "\" AND (0 * ? = 1 OR seq <= ?) AND picked_at >= ?\""),
    ("repeated-hang alert also during a fast loop", W,
     "if len(self.hangs) >= HANGS_BEFORE_ALERT and not fast_loop and not self._told_recently(now):",
     "if len(self.hangs) >= HANGS_BEFORE_ALERT and not self._told_recently(now):"),
    ("prep start tolerance 3.5 s", P, "START_TOLERANCE_S = 0.5 ", "START_TOLERANCE_S = 3.5 "),
    ("stall alert ignores the grace period", W,
     "stalled = count >= STALLED_PICKS and oldest is not None and now - oldest > self.grace_s",
     "stalled = count >= STALLED_PICKS and oldest is not None"),
]

SCRATCH.mkdir(parents=True, exist_ok=True)
for label, rel, old, new in MUTANTS:
    text = (ROOT / rel).read_text(encoding="utf-8")
    if text.count(old) != 1:
        print(f"NOT APPLIED  {label}")
        continue
    with tempfile.TemporaryDirectory(dir=SCRATCH) as folder:
        work = Path(folder) / "repo"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns("demo", "review", "scratch", ".git", "__pycache__",
                                                                   "*.tar.gz"))
        (work / rel).write_text(text.replace(old, new), encoding="utf-8")
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=work,
                                capture_output=True, text=True, timeout=900)
        tail = [line for line in result.stderr.splitlines() if line.startswith(("Ran", "OK", "FAILED"))]
        print(f"{'CAUGHT  ' if result.returncode else 'SURVIVED'}  {label}: {' '.join(tail)}")
