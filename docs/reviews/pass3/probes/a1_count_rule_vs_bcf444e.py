#!/usr/bin/env python3
"""Probe (R10 fix, new count rule): does the new recent_floor starve the pool or force fallback picks
that the old rule (commit bcf444e) did not, on libraries chosen to be awkward?

Runs scheduler.simulate() from HEAD and from bcf444e (extracted with git show into a temp folder)
on the same libraries and seeds, 60 simulated days x 10 seeds each, and prints fallback picks,
topic-relaxed picks, the shortest repeat gap and back-to-back repeats.
Run from the repo root: python3 docs/reviews/pass3/probes/a1_count_rule_vs_bcf444e.py
"""
import importlib.util
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def load(name, source_text, folder):
    path = Path(folder) / f"{name}.py"
    path.write_text(source_text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def libraries(m):
    E, R = m.Episode, m.Rules
    rnd = random.Random(7)
    out = []
    eps = [E(id=f"s{n}", title="t", file=f"s{n}.mp4", duration_s=600) for n in range(60)]
    eps += [E(id=f"l{n}", title="t", file=f"l{n}.mp4", duration_s=7200) for n in range(59)]
    out.append(("uneven: 60 x 10 min + 59 x 2 h, 96 h window", eps, R(cooldown_hours=96, topic_gap=0)))
    eps = [E(id=f"e{n}", title="t", file=f"e{n}.mp4", duration_s=3600, enabled=n % 4 == 0) for n in range(200)]
    out.append(("200 episodes, 150 disabled, 1 h each, 30 h window", eps, R(cooldown_hours=30, topic_gap=0)))
    eps = [E(id=f"e{n}", title="t", file=f"e{n}.mp4", duration_s=3600) for n in range(160)]
    out.append(("160 x 1 h, 96 h window (60 percent of library hours)", eps, R(cooldown_hours=96, topic_gap=0)))
    eps = [E(id=f"e{n}", title="t", file=f"e{n}.mp4", duration_s=3600, topics=frozenset({f"t{n % 4}"}))
           for n in range(160)]
    out.append(("same, 4 topics, topic_gap 3", eps, R(cooldown_hours=96, topic_gap=3)))
    eps = [E(id=f"e{n}", title="t", file=f"e{n}.mp4", duration_s=rnd.choice([1200, 2700, 3600, 5400, 7200]))
           for n in range(120)]
    out.append(("120 episodes of 20 to 120 min, 96 h window", eps, R(cooldown_hours=96, topic_gap=0)))
    eps = [E(id=f"e{n}", title="t", file=f"e{n}.mp4", duration_s=3600) for n in range(9)]
    out.append(("9 x 1 h, 4 h window (small library)", eps, R(cooldown_hours=4, topic_gap=0)))
    return out


def summary(m, episodes, rules):
    fallback = relaxed = back = 0
    gaps = []
    for seed in range(10):
        r = m.simulate(episodes, rules, 60, seed)
        fallback += r["reasons"].get("cooldown_exhausted", 0)
        relaxed += r["reasons"].get("topic_gap_relaxed", 0)
        back += r["back_to_back"]
        if r["min_repeat_gap_hours"] is not None:
            gaps.append(r["min_repeat_gap_hours"])
    return (f"floor {m.recent_floor(episodes, rules) if 'rules' in m.recent_floor.__code__.co_varnames else m.recent_floor(sum(1 for e in episodes if e.enabled))}, "
            f"fallback {fallback}, topic relaxed {relaxed}, back-to-back {back}, "
            f"shortest gap {min(gaps) if gaps else 0:.1f} h")


with tempfile.TemporaryDirectory() as folder:
    old_text = subprocess.run(["git", "-C", str(ROOT), "show", "bcf444e:playout/scheduler.py"],
                              capture_output=True, text=True, check=True).stdout
    old = load("sched_bcf444e", old_text, folder)
    new = load("sched_head", (ROOT / "playout" / "scheduler.py").read_text(encoding="utf-8"), folder)
    for (name, eps_new, rules_new), (_n, eps_old, rules_old) in zip(libraries(new), libraries(old)):
        print(name)
        print(f"   bcf444e: {summary(old, eps_old, rules_old)}")
        print(f"   HEAD:    {summary(new, eps_new, rules_new)}")
