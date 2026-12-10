#!/usr/bin/env python3
"""Probe X3: four more plausible wrong changes to the V1 fix, run against the unit tests.

Same harness as docs/reviews/pass5/probes/v3_try_rule_mutants.py (copies under docs/reviews/pass6/scratch/, removed).
Run from the repo root: python3 docs/reviews/pass6/probes/x3_more_second_look_mutants.py
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRATCH = ROOT / "docs" / "reviews" / "pass6" / "scratch"
S = "playout/scheduler.py"
MUTANTS = [
    ("the second look counts offers by id only (a renamed file starts again at 0)", S,
     "        return max(by_id.get(episode.id, 0), by_file.get(episode.file, 0))",
     "        return by_id.get(episode.id, 0)"),
    ("the second look ignores which episode was tried longest ago", S,
     "    chosen = min(fresh, key=lambda e: (offers(e), with_tries.get(e.id, float(\"-inf\")), e.id))",
     "    chosen = min(fresh, key=lambda e: (offers(e), e.id))"),
    ("the second look also replaces topic-relaxed picks", S,
     "        if pick.reason == REASON_COOLDOWN_EXHAUSTED:\n            again",
     "        if pick.reason != REASON_NORMAL:\n            again"),
    ("three offers per rested episode instead of two", S,
     "RETRIES_PER_EPISODE = 2 ", "RETRIES_PER_EPISODE = 3 "),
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
