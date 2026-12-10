#!/usr/bin/env python3
"""Probe: a watchdog restart loop never raises the DOWN alert.

The real Watch class and assess() rules, driven with a fake clock and a fake container, in
two situations where the engine is running but its heartbeat never catches up:
  1. the scheduler fails inside the container on every pick (for example library_root is an
     absolute path outside the station folder, which the container cannot see) - the engine
     plays the standby clip forever;
  2. catalog duration_s is shorter than the real file (typed in minutes, or stale after an
     edit) - the engine is healthy and is restarted in the middle of every episode.
After each restart the grace period makes the next check OK, which resets the failure count,
so ALERT_AFTER_FAILURES (3) is never reached.

Run from the repo root: python3 docs/reviews/probes/p3_watchdog_silent_loop.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402
from playout import watchdog as w  # noqa: E402

T0 = 1_800_000_000.0


def run(label, heartbeat_for, hours=6):
    state = {"started": T0}
    restarts, alerts = [], []

    def run_docker(action):
        restarts.append(action)
        state["started"] = state["now"]
        return 0, ""

    watch = w.Watch(grace_s=300, container_state=lambda: (True, state["started"]), run_docker=run_docker,
                    station_problem=lambda: None, heartbeat=lambda: heartbeat_for(state),
                    alert=alerts.append, log=lambda m: None)
    for minute in range(hours * 60):
        state["now"] = T0 + 60 * minute
        watch.step(state["now"])
    print(f"{label}: {len(restarts)} restarts in {hours} h, alerts sent: {len(alerts)}")


# 1. scheduler fails in the container: history never moves past the last pick before the failure.
run("1. scheduler failing inside the engine (standby forever)", lambda st: T0 + 600)


# 2. healthy engine, real episodes 75 min long, catalog says duration_s: 75 (minutes typed as seconds).
def wrong_duration(st):
    h = s.History(":memory:")
    ep = s.Episode(id="e1", title="t", file="e1.mp4", duration_s=75.0)
    since_start = st["now"] - st["started"]
    on_air_since = st["started"] + (since_start // 4500) * 4500     # a 75 min episode started here
    h.record(s.Pick(ep, 1, "normal"), started_at=on_air_since, picked_at=on_air_since)
    h.mark_aired("e1", on_air_since)
    h.record(s.Pick(ep, 1, "normal"), started_at=on_air_since + 75, picked_at=on_air_since)
    beat = h.heartbeat()
    h.close()
    return beat


run("2. healthy engine, duration_s typed in minutes", wrong_duration)
