#!/usr/bin/env python3
"""Probe: things that happen in the middle of a spell, against the three claims (a playable file is always
reached; at most one early airing per spell on a library longer than its window; never the same episode
twice in a row).

200 one-hour episodes, window 96 h (the sweep's own library), 2.5 windows of normal life, then every file
fails. At request `at` of the spell one event happens; the spell goes on to request `at + 60`, then the files
play again and the spell is ended the way spell_sweep.py ends it, in both engine orders.
Events: an engine restart (engine-start: drop_unaired); the clock jumping 2 h ahead; the clock stepping
200 s back (inside CLOCK_SLACK_S); the episode handed out last renamed (new id, same file); the episode
handed out last disabled; the on-air report of the first airing lost (the next pick is then made with the
spell still open). Also two spells back to back (one airing between them).
Any exception is printed: a crash in `next` is the worst outcome (standby until a person acts).

Run from the repo root with a code tree: `.` for HEAD, or docs/reviews/pass7/scratch/<commit>.
"""
import dataclasses
import random
import sys
import traceback
from pathlib import Path

CODE = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(CODE))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
HOUR = 3600.0
WINDOW_H = 96


def base(seed):
    rng = random.Random(seed)
    episodes = [s.Episode(id=f"e{n:03d}", title="t", file=f"e{n:03d}.mp4", duration_s=HOUR) for n in range(200)]
    rules = s.Rules(cooldown_hours=WINDOW_H, topic_gap=0)
    history = s.History(":memory:")
    truth, now = {}, T0
    for _ in range(int(WINDOW_H * 2.5)):
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        history.mark_aired(pick.episode.id, now)
        truth[pick.episode.id] = now
        now += HOUR
    return episodes, rules, history, truth, now, rng


def by_file(truth_by_id, episodes):
    return {e.file: truth_by_id[e.id] for e in episodes if e.id in truth_by_id}


def run(event, at, seed, fetch_first):
    episodes, rules, history, truth, now, rng = base(seed)
    truth_files = by_file(truth, episodes)          # early is judged by file, so a rename stays the same episode
    handed = []
    lose_first_report = False
    for n in range(at + 60):
        if n == at:
            if event == "restart":
                history.drop_unaired(now)
                now += 60
            elif event == "clock +2 h":
                now += 2 * HOUR
            elif event == "clock -200 s":
                now -= 200
            elif event in ("rename last", "disable last") and handed:
                last = handed[-1]
                idx = next(i for i, e in enumerate(episodes) if e.file == last.file)
                episodes = list(episodes)
                if event == "rename last":
                    episodes[idx] = dataclasses.replace(episodes[idx], id=episodes[idx].id + "-renamed")
                else:
                    episodes[idx] = dataclasses.replace(episodes[idx], enabled=False)
            elif event == "lost report":
                lose_first_report = True
            elif event == "two spells":
                pick, _ = s.schedule_next(episodes, rules, history, now, rng)   # one file plays, then all fail again
                history.mark_aired(pick.episode.id, now)
                truth_files[pick.episode.file] = now
                now += HOUR
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        handed.append(pick.episode)
        now += 10
    # the files play again: end the spell here
    first, _ = s.schedule_next(episodes, rules, history, now, rng)
    if fetch_first:
        second, _ = s.schedule_next(episodes, rules, history, now, rng)
        if not lose_first_report:
            history.mark_aired(first.episode.id, now)
        history.mark_aired(second.episode.id, now + HOUR)
    else:
        if not lose_first_report:
            history.mark_aired(first.episode.id, now)
        second, _ = s.schedule_next(episodes, rules, history, now + HOUR, rng)
        history.mark_aired(second.episode.id, now + HOUR)
    third, _ = s.schedule_next(episodes, rules, history, now + 2 * HOUR, rng)
    history.close()
    window = WINDOW_H * HOUR
    seen = dict(truth_files)
    early = 0
    names = []
    for pick, when in ((first, now), (second, now + HOUR), (third, now + 2 * HOUR)):
        f = pick.episode.file
        early += f in seen and when - seen[f] < window - 1
        seen[f] = when
        names.append(f)
    same = sum(a == b for a, b in zip(names, names[1:]))
    return early, same, names


print(f"code: {CODE}")
EVENTS = ("restart", "clock +2 h", "clock -200 s", "rename last", "disable last", "lost report", "two spells")
for event in EVENTS:
    worst = {False: 0, True: 0}
    same_total = {False: 0, True: 0}
    errors = 0
    example = None
    for at in range(0, 361, 6):                    # every minute of the first hour of the spell
        for fetch_first in (False, True):
            try:
                early, same, names = run(event, at, seed=at + 1, fetch_first=fetch_first)
            except Exception:                      # noqa: BLE001 - a crash is a finding
                errors += 1
                if errors == 1:
                    traceback.print_exc()
                continue
            if early > worst[fetch_first]:
                worst[fetch_first] = early
                example = (at, fetch_first, names)
            same_total[fetch_first] += same
    print(f"  {event:13s}: event at request 0 to 360 of the spell (61 points), first three airings after it: "
          f"most early report first {worst[False]}, fetch first {worst[True]}; same file twice in a row "
          f"{same_total[False]}, {same_total[True]}; crashes {errors}"
          + (f"; worst at request {example[0]} ({'fetch' if example[1] else 'report'} first): {example[2]}"
             if example else ""))
