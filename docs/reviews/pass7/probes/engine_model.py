#!/usr/bin/env python3
"""A closer model of the real engine than tests/test_review5.Station, for the pass-7 probes.

What it models (liquidsoap/playout.liq):
  - request.dynamic prefetch: the next episode is fetched the moment one starts, while it is on air.
  - A fetched file that does not play (damaged) is skipped and the engine asks again 10 s later
    (retry_delay=10.), also while an episode is on air.
  - on_track(synchronous=false): the on-air report and the fetch of the next episode race. The order is
    "report" (report first), "fetch" (fetch first), or "mixed" (fetch first 9 times in 42, as the sixth
    reviewer counted in a real engine's history).
  - fallback(track_sensitive=false): when nothing is ready the standby clip plays, and the first file
    that plays goes on air at once.
  - Optional bumpers: `bumper_s` of bumper after every episode (rotate weights [1, 1]).

Early airing = an airing less than the window after the same episode's previous REAL airing.
Takes the scheduler module as an argument, so the same model runs against any code tree.
"""
import random

HOUR = 3600.0
T0 = 1_800_000_000.0


class Engine:
    def __init__(self, s, episodes, rules, seed=1, order="mixed", bumper_s=0.0, history=None):
        self.s = s
        self.episodes = episodes
        self.rules = rules
        self.rng = random.Random(seed)
        self.order_rng = random.Random(seed + 7)
        self.order = order
        self.bumper_s = bumper_s
        self.history = history if history is not None else s.History(":memory:")
        self.now = T0
        self.damaged = lambda name, when: False     # replaced by each probe
        self.truth = {}                             # id -> time of its last real airing
        self.aired = []                             # (id, start, early)
        self.handed = []                            # (id, when)
        self.on_air_until = None                    # end of the episode (and bumper) on air, None on standby
        self.queued = None                          # a fetched file that plays, waiting for its turn
        self.next_fetch = None                      # time of the next fetch attempt, None while one is queued
        self.standby_s = 0.0
        self.longest_standby_s = 0.0
        self._standby_since = self.now
        self.window_s = rules.cooldown_hours * HOUR

    # -- the scheduler calls
    def _fetch(self, when):
        pick, _ = self.s.schedule_next(self.episodes, self.rules, self.history, when, self.rng)
        name = pick.episode.id
        self.handed.append((name, when))
        if self.damaged(name, when):
            self.next_fetch = when + 10.0
            return None
        self.next_fetch = None
        return pick

    def _start(self, pick, when):
        name = pick.episode.id
        if self.on_air_until is None and self._standby_since is not None:
            gap = when - self._standby_since
            self.standby_s += gap
            self.longest_standby_s = max(self.longest_standby_s, gap)
            self._standby_since = None
        early = name in self.truth and when - self.truth[name] < self.window_s - 1
        self.aired.append((name, when, early))
        self.truth[name] = when
        self.on_air_until = when + pick.episode.duration_s + self.bumper_s
        fetch_first = (self.order == "fetch" or
                       (self.order == "mixed" and self.order_rng.random() < 9 / 42))
        if fetch_first:
            self.queued = self._fetch(when)
            self.history.mark_aired(name, when)
        else:
            self.history.mark_aired(name, when)
            self.queued = self._fetch(when)

    def boot(self):
        """The engine starts on standby and fetches at once."""
        self.queued = self._fetch(self.now)
        if self.queued is not None:
            pick, self.queued = self.queued, None
            self._start(pick, self.now)

    def run_until(self, end):
        while True:
            candidates = []
            if self.queued is not None and self.on_air_until is not None:
                candidates.append((self.on_air_until, "start"))
            if self.on_air_until is not None and self.queued is None:
                candidates.append((self.on_air_until, "end"))
            if self.next_fetch is not None:
                candidates.append((self.next_fetch, "fetch"))
            if not candidates:
                raise RuntimeError("engine model has nothing to do")
            when, what = min(candidates)
            if when > end:
                self.now = end
                return
            self.now = when
            if what == "start":
                pick, self.queued = self.queued, None
                self.on_air_until = None
                self._start(pick, when)
            elif what == "end":
                self.on_air_until = None
                self._standby_since = when
                # the fetch already scheduled carries on (next_fetch)
            else:
                got = self._fetch(when)
                if got is not None:
                    if self.on_air_until is None:
                        self._start(got, when)
                    else:
                        self.queued = got

    def finish(self):
        if self.on_air_until is None and self._standby_since is not None:
            gap = self.now - self._standby_since
            self.standby_s += gap
            self.longest_standby_s = max(self.longest_standby_s, gap)

    # -- measures
    def back_to_back_same(self, since=0.0):
        names = [name for name, when, _e in self.aired if when >= since]
        return sum(a == b for a, b in zip(names, names[1:]))

    def early_runs(self, since=0.0):
        """Longest run of consecutive early airings, and how many early airings in all."""
        longest = run = total = 0
        for _name, when, early in self.aired:
            if when < since:
                continue
            if early:
                run += 1
                total += 1
                longest = max(longest, run)
            else:
                run = 0
        return longest, total


def library(s, count, minutes=60, prefix="e"):
    return [s.Episode(id=f"{prefix}{n:03d}", title="t", file=f"{prefix}{n:03d}.mp4", duration_s=minutes * 60.0)
            for n in range(count)]
