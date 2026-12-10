#!/usr/bin/env python3
"""Probe (R1 follow-up): the restart-loop alert counts restarts inside one hour, but the watchdog can
only call an engine hung one episode length plus the grace period after its last sign of life.

So an engine that freezes shortly after every restart, on a library of hour-long episodes, is
restarted about every 65 minutes: never 3 restarts inside an hour, never 3 failed checks in a row
(each restart is followed by an OK check inside the grace period). It is restarted forever and
nobody is told. the channel it was built for episodes are about an hour or longer.

The real Watch class, assess() and History.heartbeat(), with a fake clock and container, as in the
first review's p3 probe. The engine, after each (re)start, asks for an episode (a real pick row with
an on-air report and the prefetched next pick) 20 s after starting and freezes 60 s after starting.
The YouTube check is off (the default; it needs an API key). Twelve hours, checks every minute.
Episode lengths tried: 20, 40, 55, 60 and 90 minutes.
Run from the repo root: python3 docs/reviews/pass2/probes/q12_hang_after_each_restart_long_episodes.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402
from playout import watchdog as w  # noqa: E402

T0 = 1_800_000_000.0


def run(episode_minutes: int, hours: int = 12) -> str:
    length = episode_minutes * 60.0
    state = {"started": T0, "now": T0}
    restarts, alerts = [], []

    def run_docker(action):
        restarts.append(action)
        state["started"] = state["now"]
        return 0, ""

    def heartbeat():
        h = s.History(":memory:")
        ep = s.Episode(id="e1", title="t", file="e1.mp4", duration_s=length)
        nxt = s.Episode(id="e2", title="t", file="e2.mp4", duration_s=length)
        asked = state["started"] + 20                     # the engine's last sign of life before it froze
        if state["now"] >= asked:
            h.record(s.Pick(ep, 1, "normal"), started_at=asked, picked_at=asked)
            h.mark_aired("e1", asked)
            h.record(s.Pick(nxt, 1, "normal"), started_at=asked + length, picked_at=asked + 5)
        beat = h.heartbeat()
        h.close()
        return beat if beat is not None else state["started"]

    watch = w.Watch(grace_s=300, container_state=lambda: (True, state["started"]), run_docker=run_docker,
                    station_problem=lambda: None, heartbeat=heartbeat, alert=alerts.append,
                    log=lambda m: None, restart_count=lambda: 0, picks_blocked=lambda: False)
    for minute in range(hours * 60):
        state["now"] = T0 + 60 * minute
        watch.safe_step(state["now"])
    frozen_minutes = hours * 60 - len(restarts) * 1     # it plays about one minute after each start
    return (f"episodes {episode_minutes:3d} min: {len(restarts):3d} restarts in {hours} h, "
            f"alerts sent: {len(alerts)}, stream frozen for about {frozen_minutes / 60:.1f} of {hours} h"
            + (f"  first alert: {alerts[0][:70]}" if alerts else ""))


for minutes in (20, 40, 55, 60, 90):
    print(run(minutes))
