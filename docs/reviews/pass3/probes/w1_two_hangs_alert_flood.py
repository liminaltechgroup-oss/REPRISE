#!/usr/bin/env python3
"""Probe (S1 fix): what the new repeated-hang alert does after two hangs that each recovered.

The real Watch class and assess(), with a fake clock and container. The engine is healthy (its
heartbeat is always ahead of the clock) except that it freezes twice, at the given hours. A frozen
engine's heartbeat stops moving: it is noticed one episode length (60 min) plus the grace period
(300 s) later and restarted, after which it is healthy again for the rest of the run.

docs/AUDIT-0.3.md S1 says: "A second hang inside a day is reported, and again at each further hang
(at most once an hour)." The README says: "a second message when it is stable again".
This prints every alert with the hour it was sent, so the claim can be compared with what happens.
Run from the repo root: python3 docs/reviews/pass3/probes/w1_two_hangs_alert_flood.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from playout import watchdog as w  # noqa: E402

T0 = 1_800_000_000.0
EPISODE_S = 3600.0


def run(freeze_hours, total_hours=30):
    state = {"started": T0 - 7200, "frozen_at": None, "now": T0}
    freezes = [T0 + h * 3600 for h in freeze_hours]
    alerts, restarts = [], []

    def run_docker(action):
        restarts.append((state["now"], action))
        state["started"] = state["now"]
        state["frozen_at"] = None
        return 0, ""

    def heartbeat():
        if state["frozen_at"] is not None:
            return state["frozen_at"] + EPISODE_S       # nothing new after the freeze
        return state["now"] + 600                        # healthy: the next sign of life is ahead

    watch = w.Watch(grace_s=300, container_state=lambda: (True, state["started"]), run_docker=run_docker,
                    station_problem=lambda: None, heartbeat=heartbeat,
                    alert=lambda m: alerts.append((state["now"], m)), log=lambda m: None,
                    restart_count=lambda: 0, picks_blocked=lambda: False)
    for minute in range(total_hours * 60):
        state["now"] = T0 + 60 * minute
        if freezes and state["now"] >= freezes[0]:
            state["frozen_at"] = freezes.pop(0)
        watch.safe_step(state["now"])
    print(f"freezes at hours {freeze_hours}; {total_hours} h watched")
    for moment, action in restarts:
        print(f"  restart ({action}) at hour {(moment - T0) / 3600:5.2f}")
    print(f"  alerts sent: {len(alerts)}")
    for moment, message in alerts:
        print(f"  alert at hour {(moment - T0) / 3600:5.2f}: {message[:90]}")
    print()


run([1, 4])          # two unrelated hangs, three hours apart, healthy otherwise
run([1, 22])         # two hangs 21 hours apart
