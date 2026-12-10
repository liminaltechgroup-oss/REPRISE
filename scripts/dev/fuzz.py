#!/usr/bin/env python3
"""Wide fuzz: the simulated engine from tests/test_pass3.py, over many more random lives.

Each run invents a library and a window, then plays hundreds of steps against the real scheduler
and history with random engine deaths, bumpers, lost on-air reports and damaged files. A run has
a problem if any episode really aired inside the window, the report disagrees with the truth, or
the watchdog's expected sign of life would come before the episode on air has ended.
Usage: python3 scripts/dev/fuzz.py [RUNS_PER_MODE] [STEPS]      (default 300 and 400)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import test_pass3 as engine  # noqa: E402


def main() -> int:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    steps = int(sys.argv[2]) if len(sys.argv) > 2 else 400
    bad = 0
    for damaged_found_at_fetch in (True, False):
        for seed in range(100, 100 + runs):
            problems = engine.SimulatedEngine(seed, damaged_found_at_fetch).run(steps=steps)
            if problems:
                bad += 1
                if bad <= 5:
                    print(f"seed {seed}, damaged files noticed at {'fetch' if damaged_found_at_fetch else 'play'} "
                          f"time: {problems[:2]}")
    print(f"fuzz: {2 * runs} runs of {steps} steps, runs with a problem: {bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
