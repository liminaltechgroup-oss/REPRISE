#!/usr/bin/env python3
"""Probe: partial and changing damage under a closer engine model (engine_model.py: prefetch while an episode
is on air, retries every 10 s, report and fetch racing 9 in 42 the wrong way, optional bumpers).

Scenarios (each after 2.5 windows of normal life, all files playing):
  half / nine tenths / all but one of a large library damaged, for good;
  flaky storage: every fetch fails with a chance, whatever the file;
  damage that comes and goes: everything fails for 40 min, plays 1 h, fails 40 min again (two spells
    back to back), then plays;
  short episodes with bumpers.
Measures: airings, distinct episodes aired, standby hours and the longest standby stretch, the same
episode twice in a row on air, the longest run of consecutive early airings and the total early.

Run from the repo root with a code tree: `.` for HEAD, or docs/reviews/pass7/scratch/<commit>.
"""
import random
import sys
from pathlib import Path

CODE = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(CODE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from playout import scheduler as s  # noqa: E402
from engine_model import Engine, library, HOUR  # noqa: E402


def scenario(name, count, minutes, window_h, hours, damage, seed=1, order="mixed", bumper_s=0.0):
    episodes = library(s, count, minutes)
    rules = s.Rules(cooldown_hours=window_h, topic_gap=0)
    engine = Engine(s, episodes, rules, seed=seed, order=order, bumper_s=bumper_s)
    engine.boot()
    engine.run_until(engine.now + window_h * 2.5 * HOUR)
    start = engine.now
    engine.aired_before = len(engine.aired)
    engine.standby_s = 0.0
    engine.longest_standby_s = 0.0
    engine.damaged = damage(episodes, start, random.Random(seed + 99))
    engine.run_until(start + hours * HOUR)
    engine.finish()
    after = [(n, w, e) for n, w, e in engine.aired if w >= start]
    run, total = engine.early_runs(since=start)
    print(f"  {name}: {len(after)} aired ({len({n for n, _w, _e in after})} distinct) in {hours} h; "
          f"standby {engine.standby_s / HOUR:.2f} h, longest {engine.longest_standby_s / HOUR:.2f} h; "
          f"same episode twice in a row {engine.back_to_back_same(since=start)}; "
          f"early airings {total}, longest early run {run}; requests {len([1 for _n, w in engine.handed if w >= start])}")
    engine.history.close()


def fraction_damaged(fraction):
    def make(episodes, start, rng):
        bad = set(rng.sample([e.id for e in episodes], round(fraction * len(episodes))))
        return lambda name, when: name in bad
    return make


def all_but(good_count):
    def make(episodes, start, rng):
        good = set(rng.sample([e.id for e in episodes], good_count))
        return lambda name, when: name not in good
    return make


def flaky(chance):
    def make(episodes, start, rng):
        local = random.Random(rng.random())
        return lambda name, when: local.random() < chance
    return make


def comes_and_goes(episodes, start, rng):
    def bad(name, when):
        t = (when - start) / 60.0
        return t < 40 or 100 <= t < 140
    return bad


print(f"code: {CODE}")
for seed in (1, 2):
    print(f"seed {seed}")
    scenario("200 x 60 min, window 96 h, half damaged", 200, 60, 96, 24, fraction_damaged(0.5), seed)
    scenario("200 x 60 min, window 96 h, nine tenths damaged", 200, 60, 96, 24, fraction_damaged(0.9), seed)
    scenario("200 x 60 min, window 96 h, all but one damaged", 200, 60, 96, 12, all_but(1), seed)
    scenario("200 x 60 min, window 96 h, flaky storage (60 percent of fetches fail)", 200, 60, 96, 24, flaky(0.6), seed)
    scenario("200 x 60 min, window 96 h, all fail 40 min, play 1 h, fail 40 min", 200, 60, 96, 12, comes_and_goes, seed)
    scenario("100 x 60 min, window 60 h, all fail 40 min, play 1 h, fail 40 min, fetch first always", 100, 60, 60, 12,
             comes_and_goes, seed, order="fetch")
    scenario("150 x 20 min, 30 s bumpers, window 30 h, nine tenths damaged", 150, 20, 30, 12, fraction_damaged(0.9),
             seed, bumper_s=30.0)
    scenario("150 x 20 min, 30 s bumpers, window 30 h, all fail 40 min, play 1 h, fail 40 min", 150, 20, 30, 8,
             comes_and_goes, seed, bumper_s=30.0)
