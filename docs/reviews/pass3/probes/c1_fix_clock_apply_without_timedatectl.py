#!/usr/bin/env python3
"""Probe (S2 fix): fix-clock --apply under a clock that is BEHIND, on a machine that cannot be asked
whether its clock is synchronized (no timedatectl: a host without systemd, or the engine's own
container, where `docker exec` would run it).

Same station and story as the second reviewer's q2 (40 one-hour episodes, 24 h window, the clock
30 days behind), except that the operator follows the printed hint and adds --apply, and PATH holds
no timedatectl, so clock_synchronized() returns None and the refusal does not fire.
Real CLI (scheduler.main), real history file; only time.time is replaced.
Run from the repo root: python3 docs/reviews/pass3/probes/c1_fix_clock_apply_without_timedatectl.py
"""
import contextlib
import io
import os
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402

T = 1_800_000_000.0
HOUR, DAY = 3600.0, 86400.0
clock = {"now": T}
time.time = lambda: clock["now"]
_draws = iter(range(1, 10_000))
_RealRandom = random.Random
s.random.Random = lambda *args: _RealRandom(next(_draws))


def cli(*args) -> tuple:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = s.main(["--config", str(station / "config.yaml"), *args])
    return code, out.getvalue().strip(), err.getvalue().strip()


with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as empty_bin:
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
    print(f"clock 30 days behind: next exit {code}")
    os.environ["PATH"] = empty_bin                       # no timedatectl, as in the engine image
    print(f"clock_synchronized() with no timedatectl: {s.clock_synchronized()}")
    code, out, _err = cli("fix-clock", "--apply")
    print(f"fix-clock --apply exit {code}: {' / '.join(out.splitlines())}")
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
