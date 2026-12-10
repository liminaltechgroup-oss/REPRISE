#!/usr/bin/env python3
"""Probe V3: deliberate defects at the edges of the U2 try rule that scripts/dev/mutants.py does not
contain, run against the full unit test suite the way mutants.py does (a copy of the repo, one change).
A SURVIVED line means no test watches that edge.

 1. TRY_SPACING 0.75 -> 0.95: lost reports at the pace of real episodes of mixed length become tries
    (an aired episode then rests nothing once a report comes back).
 2. TRIES_AFTER_PICKS 5 -> 2: a short run of failed picks is already tries.
 3. retrying() judges against the LONGEST episode of the run instead of the shortest.
 4. The fallback re-judge drops the count rule (rule 6) for its second pick.
 5. The fallback re-judge happens for topic-relaxed picks only, not for cooldown-exhausted ones.
Copies live under docs/reviews/pass5/scratch/ and are removed. Run from the repo root:
    python3 docs/reviews/pass5/probes/v3_try_rule_mutants.py
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRATCH = ROOT / "docs" / "reviews" / "pass5" / "scratch"
S = "playout/scheduler.py"
MUTANTS = [
    ("TRY_SPACING 0.95", S, "TRY_SPACING = 0.75 ", "TRY_SPACING = 0.95 "),
    ("TRIES_AFTER_PICKS 2", S, "TRIES_AFTER_PICKS = 5\n", "TRIES_AFTER_PICKS = 2\n"),
    ("retrying judged against the longest episode", S,
     "MIN(picked_at), MIN(duration_s) FROM plays WHERE dropped IN (0, 2)",
     "MIN(picked_at), MAX(duration_s) FROM plays WHERE dropped IN (0, 2)"),
    ("fallback re-judge drops the count rule", S,
     "pick = pick_next(episodes, rules, settled, recent, now, rng, floor_ids=frozenset(recent[:floor]))",
     "pick = pick_next(episodes, rules, settled, recent, now, rng, floor_ids=frozenset())"),
    ("fallback re-judge only for topic-relaxed picks", S,
     "        if pick.reason != REASON_NORMAL:\n",
     "        if pick.reason == REASON_TOPIC_RELAXED:\n"),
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
