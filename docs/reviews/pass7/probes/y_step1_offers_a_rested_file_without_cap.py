#!/usr/bin/env python3
"""Probe: step 1 of _spell_pick has no offer cap.

README never-airing row: "Rested episodes are offered first, each twice at most". AUDIT section 11: "So a
damaged episode costs up to two requests (about 10 seconds of standby clip each) before others are tried".
Step 1 ("after an episode inside its window has been handed out, the next is a rested one when one exists")
does not look at offers. Once the rested episodes have had their two offers and the spell moves on to
episodes inside their window, every such hand-out is followed by a rested one again: the rested (damaged)
files are handed out every other request for the rest of the spell.

Model: the station of tests/test_review6.large_station_in_a_spell (no engine prefetch needed): N one-hour
episodes, normal days, then every file fails for `minutes`. Counts how often each episode is handed out
during the spell, split into rested-by-real-airings and the rest.

Run from the repo root with a code tree: `.` for HEAD, or docs/reviews/pass7/scratch/<commit>.
"""
import random
import sys
from pathlib import Path

CODE = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(CODE))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
HOUR = 3600.0


def run(count, window_h, minutes, good=(), seed=1):
    rng = random.Random(seed)
    episodes = [s.Episode(id=f"e{n:03d}", title="t", file=f"e{n:03d}.mp4", duration_s=HOUR) for n in range(count)]
    rules = s.Rules(cooldown_hours=window_h, topic_gap=0)
    history = s.History(":memory:")
    truth, now = {}, T0
    for _ in range(int(window_h * 2.5)):
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        history.mark_aired(pick.episode.id, now)
        truth[pick.episode.id] = now
        now += HOUR
    rested_at_start = {e.id for e in episodes if e.id not in truth or now - truth[e.id] >= window_h * HOUR}
    handed = []
    aired_at = None
    for n in range(minutes * 6):
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        handed.append(pick.episode.id)
        if pick.episode.id in good:
            aired_at = n
            break
        now += 10
    history.close()
    counts = {}
    for name in handed:
        counts[name] = counts.get(name, 0) + 1
    rested_counts = sorted((counts.get(name, 0) for name in rested_at_start), reverse=True)
    other = sorted((c for name, c in counts.items() if name not in rested_at_start), reverse=True)
    pattern = "".join("R" if name in rested_at_start else "w" for name in handed)
    return handed, rested_counts, other, pattern, aired_at, len(rested_at_start)


print(f"code: {CODE}")
for count, window_h, minutes in ((200, 96, 120), (100, 80, 120), (60, 24, 60)):
    handed, rested_counts, other, pattern, _aired, nrested = run(count, window_h, minutes)
    print(f"{count} x 60 min, window {window_h} h, every file damaged for {minutes} min: {len(handed)} requests; "
          f"{nrested} episodes rested at the start; offers of each rested episode, most first: {rested_counts[:8]}; "
          f"most offers of any other episode: {other[:3]}")
    print(f"  the last 40 requests (R = rested by real airings, w = inside its window): {pattern[-40:]}")
# How long until the one playable file is reached, when it sits inside the window (the newest airing).
for count, window_h in ((200, 96), (100, 80), (60, 24)):
    # the playable file: the episode that aired last before the spell (inside the count rule); the same
    # seed as run() replays the same normal life, so this is the episode run() sees airing last
    rng = random.Random(1)
    episodes = [s.Episode(id=f"e{n:03d}", title="t", file=f"e{n:03d}.mp4", duration_s=HOUR) for n in range(count)]
    rules = s.Rules(cooldown_hours=window_h, topic_gap=0)
    history = s.History(":memory:")
    now = T0
    last = None
    for _ in range(int(window_h * 2.5)):
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        history.mark_aired(pick.episode.id, now)
        last = pick.episode.id
        now += HOUR
    history.close()
    handed, rested_counts, other, pattern, aired, nrested = run(count, window_h, 600, good={last})
    rested_share = pattern.count("R") / max(1, len(pattern))
    print(f"{count} x 60 min, window {window_h} h, only the newest airing ({last}) plays: reached at request "
          f"{aired + 1 if aired is not None else 'never'} = {((aired or 0) + 1) * 10 / 60:.1f} min of standby "
          f"({(aired or 0) + 1} / {count} = {((aired or 0) + 1) / count:.1f} requests per episode); share of "
          f"requests that went to rested episodes: {rested_share:.2f}")
