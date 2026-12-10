#!/usr/bin/env python3
"""Probe R-core: can an episode really air inside the cooldown window?

Part A re-runs the author's own SimulatedEngine (tests/test_pass3.py) with one change:
the check that flags a repeat uses the real window, not "window minus one bumper".
Part B builds the shortest deterministic case by hand, against the real History and
schedule_next: a bumper delays an episode, its on-air report is lost, the engine restarts,
and the same episode airs again before the window has passed.

Run from the repo root: python3 docs/reviews/probes/p1_window_breach.py
"""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from playout import scheduler as s  # noqa: E402
import test_pass3 as t3  # noqa: E402


class StrictEngine(t3.SimulatedEngine):
    """Same engine model, but a repeat is any airing sooner than the window."""

    def start(self, episode):
        times = self.truth.setdefault(episode.id, [])
        if times and self.t - times[-1] < self.rules.cooldown_hours * 3600.0 - 1e-6:
            short = self.rules.cooldown_hours * 3600.0 - (self.t - times[-1])
            self.problems.append(f"{episode.id} aired {short:.0f} s inside the window")
        times.append(self.t)
        if self.rng.random() >= 0.03:
            self.history.mark_aired(episode.id, self.t)


def part_a(bumper_s):
    StrictEngine.BUMPER_S = bumper_s
    breaches, seeds_hit = [], 0
    for seed in range(200):
        for at_fetch in (True, False):
            found = [p for p in StrictEngine(seed, at_fetch).run(steps=150) if "inside the window" in p]
            if found:
                seeds_hit += 1
                breaches += found
    worst = max((float(p.split(" aired ")[1].split(" s")[0]) for p in breaches), default=0.0)
    print(f"A. bumper {bumper_s:5.0f} s: {seeds_hit} of 400 simulated runs aired an episode inside the window; "
          f"{len(breaches)} breaches, worst {worst:.0f} s early")


def part_b():
    T0 = 1_800_000_000.0
    hour = 3600.0
    eps = [s.Episode(id=name, title=name, file=f"{name}.mp4", duration_s=hour) for name in ("X", "Y", "Z", "W")]
    rules = s.Rules(cooldown_hours=3.0, topic_gap=0)
    h = s.History(":memory:")
    bumper = 300.0                               # a 5-minute promo clip in media/bumpers/

    def only(name):                              # steer the random draw: the other ids are disabled
        return [e if e.id == name else s.Episode(**{**e.__dict__, "enabled": False}) for e in eps]

    rng = random.Random(1)
    t = T0
    s.schedule_next(only("Y"), rules, h, t, rng); h.mark_aired("Y", t)          # Y airs at T0
    s.schedule_next(only("X"), rules, h, t + 1, rng)                            # X fetched while Y plays
    real_x = t + hour + bumper                    # Y ends, a bumper plays, then X goes on air
    print(f"B. X planned start {s._stamp(h.rows()[0][2])}, real start {s._stamp(real_x)} (bumper {bumper:.0f} s)")
    print("   X on-air report lost (scheduler call timed out, or config.yaml briefly broken)")
    s.schedule_next(only("Z"), rules, h, real_x + 1, rng); h.mark_aired("Z", real_x + hour + bumper)
    # Engine restarts; the next pick airs at once (no prefetch lead after a restart).
    restart = T0 + hour + 3 * hour                # 3 h after X's PLANNED start, 5 min short of its real start + 3 h
    h.drop_unaired(restart)
    pool = [e.id for e in eps if e.id not in h.last_played() or restart - h.last_played()[e.id] >= 3 * hour]
    seeds = [n for n in range(100) if s.pick_next(eps, rules, h.last_played(), h.recent_ids(1), restart,
                                                  random.Random(n)).episode.id == "X"]
    print(f"   at the restart the rested pool is {pool}; X is drawn for {len(seeds)} of 100 seeds")
    pick, _ = s.schedule_next(eps, rules, h, restart, random.Random(seeds[0]))
    gap = restart - real_x
    print(f"   after the restart X is picked ({pick.reason}) and airs at once: real gap {gap / 3600:.3f} h "
          f"against a {rules.cooldown_hours:g} h window -> {'BREACH' if gap < rules.cooldown_hours * 3600 else 'ok'}")
    rows = h.rows()
    print(f"   scheduler's own report counts {s.repeats_inside_window(rows, rules.cooldown_hours)} repeats")
    h.close()


if __name__ == "__main__":
    for bumper in (30.0, 300.0):
        part_a(bumper)
    part_b()
