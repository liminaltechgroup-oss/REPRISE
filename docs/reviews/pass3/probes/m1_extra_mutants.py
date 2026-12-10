#!/usr/bin/env python3
"""Probe: deliberate defects that scripts/dev/mutants.py does not contain, run against the unit tests
the same way mutants.py does (a copy of the repo, one change, the full test suite).

 1. simulate() ignores the count rule. The test that covered it (test_simulation_applies_the_same_floor)
    was removed in this round; `simulate` is what the README tells people to run to judge a library.
 2. The repeated-hang alert keeps firing for 24 hours after two hangs (the current behavior) versus
    a version that only alerts at the hang itself: does any test tell the two apart? Mutant 2 makes
    the alert fire only in the check where a new hang was recorded. If the tests pass with it, no test
    pins down what happens in the hours after the second hang.
 3. check --durations prints every problem instead of the first five (the AUDIT says it "lists every
    problem"): with the cut removed, do the tests notice? (They should not need to; shown for scope.)
Run from the repo root: python3 docs/reviews/pass3/probes/m1_extra_mutants.py
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
S, W = "playout/scheduler.py", "playout/watchdog.py"
MUTANTS = [
    ("simulate ignores the count rule", S,
     "pick = pick_next(episodes, rules, last_played, newest_first, now, rng,\n                         floor_ids=frozenset(newest_first[:floor]))",
     "pick = pick_next(episodes, rules, last_played, newest_first, now, rng)"),
    ("hang alert only at the moment of a hang", W,
     "        hanging = len(self.hangs) >= HANGS_BEFORE_ALERT\n",
     "        hanging = len(self.hangs) >= HANGS_BEFORE_ALERT and self.hangs[-1] == now\n"),
    ("check --durations prints every problem", S,
     "raise ConfigError(\"; \".join(problems[:5]) + more",
     "raise ConfigError(\"; \".join(problems) + more"),
]
for label, rel, old, new in MUTANTS:
    source = (ROOT / rel).read_text(encoding="utf-8")
    if source.count(old) != 1:
        print(f"NOT APPLIED  {label}")
        continue
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder) / "repo"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns("demo", "review", ".git", "__pycache__",
                                                                   "*.tar.gz", "*.out"))
        (work / rel).write_text(source.replace(old, new), encoding="utf-8")
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                                cwd=work, capture_output=True, text=True, timeout=600)
        tail = [line for line in result.stderr.splitlines() if line.startswith(("Ran", "OK", "FAILED"))]
        print(f"{'CAUGHT  ' if result.returncode else 'SURVIVED'}  {label}: {' '.join(tail)}")
