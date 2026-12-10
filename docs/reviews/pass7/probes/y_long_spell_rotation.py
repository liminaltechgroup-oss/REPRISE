#!/usr/bin/env python3
"""Probe: does a long spell (past step 4, into step 5, "the whole library in turn") really rotate?

Used to judge whether the surviving mutant "a spell remembers when each was FIRST handed out, not last"
(y_more_spell_mutants.py) changes behavior. Every file fails for `hours`; prints how many different files
the last 60 requests named, and the most requests any one file got in the last 600.

Run from the repo root with a code tree: `.` for HEAD, or a mutated copy made with --mutate-first-offer
(written to docs/reviews/pass7/scratch/first_offer, removed at the end).
"""
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(".").resolve()
arg = sys.argv[1] if len(sys.argv) > 1 else "."
MUT = ROOT / "docs/reviews/pass7/scratch/first_offer"
if arg == "--mutate-first-offer":
    if MUT.exists():
        shutil.rmtree(MUT)
    shutil.copytree(ROOT / "playout", MUT / "playout")
    path = MUT / "playout/scheduler.py"
    text = path.read_text(encoding="utf-8")
    old = "            spell.offered_by_id[episode_id] = max(picked_at, spell.offered_by_id.get(episode_id, picked_at))"
    assert text.count(old) == 1
    path.write_text(text.replace(old, old.replace("max(", "min(")), encoding="utf-8")
    CODE = MUT
else:
    CODE = Path(arg).resolve()
sys.path.insert(0, str(CODE))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
HOUR = 3600.0


def run(count, window_h, hours, seed=1):
    rng = random.Random(seed)
    episodes = [s.Episode(id=f"e{n:03d}", title="t", file=f"e{n:03d}.mp4", duration_s=HOUR) for n in range(count)]
    rules = s.Rules(cooldown_hours=window_h, topic_gap=0)
    history = s.History(":memory:")
    now = T0
    for _ in range(int(window_h * 2.5)):
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        history.mark_aired(pick.episode.id, now)
        now += HOUR
    handed = []
    for _ in range(int(hours * 360)):
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        handed.append(pick.episode.id)
        now += 10
    history.close()
    tail = handed[-600:]
    most = max(tail.count(name) for name in set(tail))
    return len(set(handed[-60:])), most


print(f"code: {CODE}")
for count, window_h, hours in ((200, 96, 4), (12, 24, 1), (60, 24, 2)):
    distinct, most = run(count, window_h, hours)
    print(f"  {count} x 60 min, window {window_h} h, every file fails for {hours} h: last 60 requests name "
          f"{distinct} file(s); most requests for one file in the last 600: {most}")
if arg == "--mutate-first-offer":
    shutil.rmtree(MUT)
