#!/usr/bin/env python3
"""Probe X3 follow-up: plausible wrong changes to the new spell rules that are not in scripts/dev/mutants.py,
run against the unit tests (226 on HEAD). Same harness as docs/reviews/pass6/probes/x3_more_second_look_mutants.py;
copies under docs/reviews/pass7/scratch/, removed after each run. The mutants run in parallel.

Run from the repo root: python3 docs/reviews/pass7/probes/y_more_spell_mutants.py
"""
import concurrent.futures
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRATCH = ROOT / "docs" / "reviews" / "pass7" / "scratch"
S = "playout/scheduler.py"
MUTANTS = [
    ("the episode handed out last is matched by id only (a renamed file may be handed out next)", S,
     "        return episode.id == spell.newest_id or (spell.newest_file is not None and episode.file == spell.newest_file)",
     "        return episode.id == spell.newest_id"),
    ("a spell remembers when each was FIRST handed out, not last", S,
     "            spell.offered_by_id[episode_id] = max(picked_at, spell.offered_by_id.get(episode_id, picked_at))",
     "            spell.offered_by_id[episode_id] = min(picked_at, spell.offered_by_id.get(episode_id, picked_at))"),
    ("the spell rules judge rest with the tries counted", S,
     "    settled = _starts_by_current_id(history, episodes, tries=False)\n    cooldown_s = rules.cooldown_hours * 3600.0\n    enabled",
     "    settled = _starts_by_current_id(history, episodes, tries=True)\n    cooldown_s = rules.cooldown_hours * 3600.0\n    enabled"),
    ("the episode handed out last is taken from the oldest row of the spell", S,
     "        spell = Spell({}, {}, {}, {}, rows[-1][0], rows[-1][1])",
     "        spell = Spell({}, {}, {}, {}, rows[0][0], rows[0][1])"),
    ("step 1 also caps rested episodes at two offers", S,
     "        return Pick(min(rested_pool, key=order), len(rested_pool), REASON_NORMAL)",
     "        capped = [e for e in rested_pool if offers(e) < RETRIES_PER_EPISODE]\n"
     "        if capped:\n            return Pick(min(capped, key=order), len(capped), REASON_NORMAL)"),
    ("step 1 may hand out an episode inside its window (count rule only)", S,
     "    if rested_pool and last and not rested(last[0]):\n        return Pick(min(rested_pool, key=order)",
     "    if rested_pool and last and not rested(last[0]):\n        return Pick(min([e for e in pool if e.id not in floor_ids], key=order)"),
    ("the order ignores offers (when last handed out only)", S,
     "        return offers(episode), offered(episode), episode.id",
     "        return offered(episode), episode.id"),
]


def run(mutant):
    label, rel, old, new = mutant
    text = (ROOT / rel).read_text(encoding="utf-8")
    if text.count(old) != 1:
        return f"NOT APPLIED  {label}"
    with tempfile.TemporaryDirectory(dir=SCRATCH) as folder:
        work = Path(folder) / "repo"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns("demo", "review", "scratch", ".git", "__pycache__",
                                                                   "*.tar.gz", "*.out"))
        (work / rel).write_text(text.replace(old, new), encoding="utf-8")
        result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=work,
                                capture_output=True, text=True, timeout=1200)
        tail = [line for line in result.stderr.splitlines() if line.startswith(("Ran", "OK", "FAILED"))]
        failed = [line for line in result.stderr.splitlines() if line.startswith(("FAIL:", "ERROR:"))]
        return (f"{'CAUGHT  ' if result.returncode else 'SURVIVED'}  {label}: {' '.join(tail)}"
                + (f" [{failed[0]}{' ...' if len(failed) > 1 else ''}]" if failed else ""))


SCRATCH.mkdir(parents=True, exist_ok=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=len(MUTANTS)) as pool:
    for line in pool.map(run, MUTANTS):
        print(line)
