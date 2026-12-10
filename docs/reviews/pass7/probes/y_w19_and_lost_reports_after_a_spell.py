#!/usr/bin/env python3
"""Probe: AUDIT W19 (a mutant dropped as equivalent) and what the spell rules do once a spell is over but its
tries are still "since the last on-air report" because the reports are lost.

W19 says: the mutant "the spell rules used with no try in history" (History.spell: `if not any(kind == TRY
...)` -> `if not rows:`, scripts/dev/fix61.py) is equivalent: "without tries nothing is rested in either view,
and the steps then give the same answer as the ordinary fallback". The ordinary fallback (pick_next) never
hands out an episode of the count rule while another exists; step 4 of the spell rules does, once the others
have had two offers since the last report. With reports lost on a library shorter than its window (every pick
a fallback), offers pile up since the last report, and the two differ.

Case A (W19): 10 one-hour episodes, window 96 h (count rule: the newest 5 picks). Two normal days, then the
on-air reports are lost for 24 h while every episode plays (one request an hour, so no try ever). HEAD vs
HEAD with the W19 mutant applied (a copy in docs/reviews/pass7/scratch/w19_mutant).
Case B (HEAD as it is): the same, but the lost reports start with one short spell: 6 damaged requests 10 s
apart (5 ordinary failed picks, then a try), after which every file plays and the reports stay lost.

Counted: airings of an episode that was among the newest 5 picks (count rule broken), and the shortest
distance in picks between two airings of one episode (5 or more keeps the count rule).
Run from the repo root (no argument).
"""
import importlib.util
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(".").resolve()
T0 = 1_800_000_000.0
HOUR = 3600.0
MUTANT_DIR = ROOT / "docs/reviews/pass7/scratch/w19_mutant"


def load(tree: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, tree / "playout" / "scheduler.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def make_mutant() -> Path:
    if MUTANT_DIR.exists():
        shutil.rmtree(MUTANT_DIR)
    shutil.copytree(ROOT / "playout", MUTANT_DIR / "playout")
    path = MUTANT_DIR / "playout" / "scheduler.py"
    text = path.read_text(encoding="utf-8")
    old = "        if not any(kind == TRY for _id, _file, _picked, kind in rows):"
    assert text.count(old) == 1
    path.write_text(text.replace(old, "        if not rows:"), encoding="utf-8")
    return MUTANT_DIR


def run(s, spell_first, seed=1):
    rng = random.Random(seed)
    episodes = [s.Episode(id=f"e{n:02d}", title="t", file=f"e{n:02d}.mp4", duration_s=HOUR) for n in range(10)]
    rules = s.Rules(cooldown_hours=96, topic_gap=0)
    floor = s.recent_floor(episodes, rules)
    history = s.History(":memory:")
    now = T0
    aired = []
    for _ in range(48):                                   # two normal days
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        history.mark_aired(pick.episode.id, now)
        aired.append(pick.episode.id)
        now += HOUR
    kinds = []
    if spell_first:
        for _ in range(6):                                # a short spell: nothing plays
            pick, _ = s.schedule_next(episodes, rules, history, now, rng)
            now += 10
        kinds.append(history.conn.execute("SELECT dropped FROM plays ORDER BY seq DESC LIMIT 1").fetchone()[0])
    picks_in_order = list(aired)
    broken = 0
    reasons = {}
    for _ in range(24):                                   # every file plays; the on-air reports are lost
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        name = pick.episode.id
        reasons[pick.reason] = reasons.get(pick.reason, 0) + 1
        if name in picks_in_order[-floor:]:
            broken += 1
        picks_in_order.append(name)
        now += HOUR
    gaps = []
    last_seen = {}
    for n, name in enumerate(picks_in_order[48:], start=48):
        if name in last_seen:
            gaps.append(n - last_seen[name])
        last_seen[name] = n
    history.close()
    return broken, (min(gaps) if gaps else None), reasons, picks_in_order[48:], kinds, floor


head = load(ROOT, "sched_head")
mutant = load(make_mutant(), "sched_w19")
print("case A: 10 x 60 min, window 96 h, 24 h of lost reports, no try (W19)")
for label, module in (("HEAD", head), ("HEAD + W19 mutant", mutant)):
    for seed in (1, 2, 3):
        broken, shortest, reasons, seq, _kinds, floor = run(module, spell_first=False, seed=seed)
        print(f"  {label:17s} seed {seed}: count rule ({floor} picks) broken {broken} times in 24 picks; "
              f"shortest distance between two airings of one episode {shortest} picks; reasons {reasons}")
print("case B: HEAD, the lost reports start with one short spell (6 failed requests, the last a try)")
for seed in (1, 2, 3):
    broken, shortest, reasons, seq, kinds, floor = run(head, spell_first=True, seed=seed)
    print(f"  HEAD seed {seed}: last spell pick recorded as {'a try' if kinds and kinds[0] == 2 else kinds}; "
          f"count rule ({floor} picks) broken {broken} times in 24 picks; shortest distance {shortest} picks; "
          f"reasons {reasons}; airings {' '.join(seq)}")
shutil.rmtree(MUTANT_DIR)
