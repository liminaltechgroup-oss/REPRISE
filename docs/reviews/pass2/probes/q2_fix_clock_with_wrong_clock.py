#!/usr/bin/env python3
"""Probe (new mechanism b): 'scheduler.py fix-clock' trusts the clock it is run under.

The wrong-clock alert tells the reader to run fix-clock "if the clock is right now". The command does
no check of its own. Run while the clock is BEHIND (the case the guard exists for), it re-dates every
history entry newer than the wrong clock to the wrong clock. When time sync then corrects the clock,
the whole window's history looks old, and episodes that aired hours ago are picked again as "normal".

Real CLI (scheduler.main) on a real station folder and history file; only time.time is replaced.
Library: 40 one-hour episodes, 24 h window (well under the library), topic_gap 0. 40 hours of airing up to T.
Then the clock reads T - 30 days (dead clock battery). The guard stops picks and names fix-clock.
The operator runs fix-clock. The clock syncs to T + 60 s. The next 40 picks are made.
Run from the repo root: python3 docs/reviews/pass2/probes/q2_fix_clock_with_wrong_clock.py
"""
import contextlib
import io
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402

T = 1_800_000_000.0
HOUR, DAY = 3600.0, 86400.0
clock = {"now": T}
time.time = lambda: clock["now"]
# cmd_next draws with a fresh random.Random(); give each one a fixed seed so every run prints the same.
_draws = iter(range(1, 10_000))
_RealRandom = random.Random
s.random.Random = lambda *args: _RealRandom(next(_draws))


def cli(*args) -> tuple:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = s.main(["--config", str(station / "config.yaml"), *args])
    return code, out.getvalue().strip(), err.getvalue().strip()


with tempfile.TemporaryDirectory() as folder:
    station = Path(folder)
    (station / "library").mkdir()
    (station / "media").mkdir()
    (station / "media" / "standby.mp4").write_bytes(b"")
    (station / "config.yaml").write_text("cooldown_hours: 24\ntopic_gap: 0\npaths:\n  library_root: library\n")
    lines = []
    for n in range(40):
        (station / "library" / f"e{n:02d}.mp4").write_bytes(b"")
        lines.append(f"- id: e{n:02d}\n  file: e{n:02d}.mp4\n  duration_s: 3600\n")
    (station / "catalog.yaml").write_text("".join(lines))

    aired_at = {}
    clock["now"] = T - 40 * HOUR
    for _ in range(40):
        code, line, _err = cli("next", "--plain")
        episode = Path(line).stem
        cli("aired", episode)
        aired_at[episode] = clock["now"]
        clock["now"] += HOUR
    clock["now"] = T - 30 * DAY
    code, _out, err = cli("next", "--plain")
    print(f"clock 30 days behind: next exit {code}; message: {err[:230]}...")
    code, out, _err = cli("fix-clock")
    print(f"fix-clock exit {code}: {out}")
    clock["now"] = T + 60
    print(f"time sync: clock correct again ({s._stamp(clock['now'])})")
    early = []
    for _ in range(40):
        code, line, err = cli("next", "--plain")
        episode = Path(line).stem
        cli("aired", episode)
        gap_h = (clock["now"] - aired_at.get(episode, float("-inf"))) / HOUR
        if gap_h < 24:
            early.append(f"{episode} after {gap_h:.1f} h")
        aired_at[episode] = clock["now"]
        clock["now"] += HOUR
    print(f"next 40 picks: {len(early)} re-aired inside the 24 h window, e.g. {', '.join(early[:4])}")
    code, out, _err = cli("report", "--hours", "100")
    print(f"scheduler report: {out} (exit {code})")
