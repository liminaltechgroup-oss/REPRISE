#!/usr/bin/env python3
"""Probe (3c, a fourth watchdog shape): an engine that freezes after every restart, on a library whose
episodes are of DIFFERENT lengths (a real back catalog: 25-minute shorts next to 2.5-hour specials).

The watchdog notices a freeze one episode length plus the grace period after the last sign of life, so
the gap between hangs follows the length of whatever episode was on air. The rewritten rule calls the
engine "stable again" after an hour without a restart, or 1.5 times the gap between the LAST TWO hangs.
After a short gap that is one hour; the next hang, after a long episode, comes later than that.

Same model as the second reviewer's q12 (real Watch, assess and History.heartbeat, fake clock and
container; the engine picks 20 s after each start and freezes). Episode lengths alternate 25 and 150
minutes. 24 hours, checks every minute. Prints every alert with its time and the time of every restart.
Run from the repo root: python3 docs/reviews/pass4/probes/u4_slow_loop_mixed_lengths.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402
from playout import watchdog as w  # noqa: E402

T0 = 1_800_000_000.0


def run(lengths_min, hours=24):
    state = {"started": T0, "now": T0, "lives": 0}
    restarts, alerts = [], []

    def run_docker(action):
        restarts.append((state["now"] - T0) / 3600.0)
        state["started"] = state["now"]
        state["lives"] += 1
        return 0, ""

    def heartbeat():
        length = lengths_min[state["lives"] % len(lengths_min)] * 60.0
        h = s.History(":memory:")
        ep = s.Episode(id="e1", title="t", file="e1.mp4", duration_s=length)
        nxt = s.Episode(id="e2", title="t", file="e2.mp4", duration_s=length)
        asked = state["started"] + 20
        if state["now"] >= asked:
            h.record(s.Pick(ep, 1, "normal"), started_at=asked, picked_at=asked)
            h.mark_aired("e1", asked)
            h.record(s.Pick(nxt, 1, "normal"), started_at=asked + length, picked_at=asked + 5)
        beat = h.heartbeat()
        h.close()
        return beat if beat is not None else state["started"]

    watch = w.Watch(grace_s=300, container_state=lambda: (True, state["started"]), run_docker=run_docker,
                    station_problem=lambda: None, heartbeat=heartbeat,
                    alert=lambda m: alerts.append(((state["now"] - T0) / 3600.0, m)),
                    log=lambda m: None, restart_count=lambda: 0, picks_blocked=lambda: False)
    for minute in range(hours * 60):
        state["now"] = T0 + 60 * minute
        watch.safe_step(state["now"])
    print(f"episode lengths {lengths_min} min, {hours} h: {len(restarts)} hang restarts at hours "
          + ", ".join(f"{r:.2f}" for r in restarts))
    for when, message in alerts:
        print(f"  alert at hour {when:5.2f}: {message[:95]}")
    stable = [when for when, m in alerts if "stable again" in m]
    wrong = [when for when in stable if any(r > when for r in restarts)]
    print(f"  'stable again' sent {len(stable)} times; followed by another hang restart: {len(wrong)}")


run([25, 150])
run([150, 25, 25])
