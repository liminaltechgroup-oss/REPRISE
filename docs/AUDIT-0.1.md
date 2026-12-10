# Playout 0.1 - Code Audit

> HISTORY. This describes version 0.1, under the working name Playout. Some statements here were
> later found wrong. The current record is docs/AUDIT-0.3.md.

- Date: 2026-12-08. Scope: commit of version 0.1 (scheduler, prep, watchdog, engine script, run script, tests).
- Verdict: 0 critical, 3 high, 8 medium, 9 low. Do not hand 0.1 to anyone to run a public stream until the
  high findings and M1 to M4 are fixed. The core scheduling rules held up: 13 of the 15 mutants aimed at them were caught, and the other 2 are harmless (L9).
- Limits of this audit: it was done by the same author, in the same session, that wrote the code. It is a
  hard second look backed by tests anyone can re-run, not an independent review.
- Tags: VERIFIED = a probe or test in this repo showed it. INFERRED = concluded from reading the code, not run.
  LIKELY = expected from how the tool is documented to behave, not run.

## How it was audited

1. Mutation check (`python3 scripts/dev/mutants.py`): 36 deliberate breaks, one at a time. 25 were caught by
   the tests, 11 were not.
2. Probes (`bash scripts/dev/audit_probe.sh`): nine targeted experiments on suspected weak points.
3. Line-by-line read for security, data safety and failure behavior.

## High

| ID | Finding | Evidence | Fix |
|---|---|---|---|
| H1 | A dead stream can look healthy. If YouTube rejects the stream (wrong key, ended broadcast, policy action) the engine retries forever and the watchdog sees a running engine and a moving history. Nobody is alerted. | INFERRED: watchdog.py checks only the container and history.db. | Ask the YouTube API for stream status in the watchdog. Needs API access to the channel, so it follows the first real YouTube test. |
| H2 | A typo in catalog.yaml or config.yaml makes things worse than necessary. Every pick fails, history stops moving, and after the grace period the watchdog treats the engine as hung and restarts it about every 5 minutes, dropping the stream each time. The alert says "DOWN", not "catalog error". | INFERRED from `assess()`; its own test `test_engine_that_stopped_scheduling_is_restarted` shows the rule. The 50 s outage in resilience.sh is shorter than the grace period, so the loop never showed there. | Watchdog validates config and catalog each cycle; on error it alerts with the real message and does not restart. Scheduler falls back to the last catalog that loaded cleanly. |
| H3 | Three safety promises in prep are not actually proven. Tests for "master is never overwritten", "existing file needs --force" and "no partial file left behind" pass even with the guard removed, because their fake master makes ffmpeg fail first. | VERIFIED: mutants "master may be overwritten", "force not required", "partial file left" all survived. | Rewrite those tests around a real two-second clip so the guard is the only thing standing between the test and a failure. |

## Medium

| ID | Finding | Evidence | Fix |
|---|---|---|---|
| M1 | `enabled: 'false'` (in quotes) is read as "on" and the episode airs. | VERIFIED: probe P3, episode aired 72 times. | Accept only true or false; anything else is a config error naming the episode. |
| M2 | The pre-flight in run.sh passes when no library file exists; the stream would go live looping the standby clip. | VERIFIED: probe P7, exit 0. | Pre-flight must require at least one playable episode (use a dry-run pick). |
| M3 | Rebuilding an episode with `--force` leaves the old duration in the catalog. Planned times and reports for that episode are then wrong. | VERIFIED: probe P6, catalog 4.1 s vs file 9.1 s. | Update `duration_s` in place on rebuild. |
| M4 | The `report` and `history` commands and the watchdog loop have no tests. The daily "0 repeats" line is the health signal and nothing proves it counts correctly. | VERIFIED: 6 mutants survived (report never counts repeats, report ignores fallbacks, history order, repeat boundary, alert threshold, failure counter). | Add tests for both commands and for the loop's counting and alert logic. |
| M5 | A hung engine can take up to about two episode lengths to detect, because history runs one episode ahead of what is on air. | INFERRED from `schedule_next` and `assess`. | Have the engine report "now on air" to the scheduler at each track start; watchdog keys on that. |
| M6 | History records what was picked, not what aired. A pick fetched just before an engine restart is logged as aired though it never played. | INFERRED. | Same fix as M5: mark a pick aired when the engine starts it. |
| M7 | Loudness is normalized in one pass. Two-pass normalization is more accurate and does not alter dynamics. | INFERRED (ffmpeg loudnorm behavior). | Measure first, then apply. Doubles prep time per episode. |
| M8 | Still unproven: real YouTube ingest, real long masters, multi-day picture and sound sync, CPU load. | Stated in README. | Unlisted soak on a test channel. |

## Low

| ID | Finding | Evidence |
|---|---|---|
| L1 | An episode id containing a quote or comma breaks the line handed to the engine. Control characters in titles are not removed. | VERIFIED: probe P4. |
| L2 | Two engines sharing one station can pick the same episode at the same moment. | VERIFIED: probe P9, 1 duplicate in 40 simultaneous picks. |
| L3 | A master with no audio track fails with a raw ffmpeg message. It fails cleanly: exit code 2, nothing left in the library. | VERIFIED: probe P5. |
| L4 | The engine container uses host networking, which it does not need to send a stream out. The image is pinned by tag, not digest, and its added packages are unpinned. | INFERRED. |
| L5 | Quotes around a value in .env become part of the value (Docker env-file behavior), so `STREAM_KEY="abc"` would fail to authenticate. | LIKELY. |
| L6 | Titles longer than the screen are not shortened. The probe frame landed on a bumper, so this is untested. | Not verified. |
| L7 | The standby clip plays once at every engine start. Making the standby clip takes two manual steps. | VERIFIED in engine log (start), README (steps). |
| L8 | The image uses Liquidsoap 2.4.0; 2.4.6 is listed upstream. | VERIFIED (changelog). |
| L9 | Two surviving mutants look harmless (the fallback candidate list, the pool sort): removing either changes nothing a test can see. Either the code is unnecessary or a test is missing. | VERIFIED: survived. |

## Checked and found sound

- Core rules: 13 of 15 mutants against cooldown, topic spacing, back-to-back, fallback order, weights,
  freshness, disabled episodes, planned start, plan-ahead clamp and missing files were caught. The 2 that
  survived are L9.
- Stream key: read from the environment only; did not appear in the engine log during connection failures (probe P2).
- Command execution: ffmpeg, ffprobe and docker are called with argument lists, not shell strings. The one shell
  string (engine calling the scheduler) quotes its two paths.
- Container runs as a non-root user with the code mounted read-only.
- Bumper rotation and overlay-off paths, not exercised before this audit, both ran clean (probe P8: 0 gaps, 0 errors).
- A failed prep leaves no partial file in the library (probe P5), though no test locks that in (H3).

## Proposed fix order

1. Now, no outside access needed: H2, H3, M1, M2, M3, M4, M5 and M6 together, L1, L2, L3, L4, L7.
2. After the first unlisted YouTube test: H1, M8, L5, L6, L8.
3. Optional quality: M7.

## Words used here

- Mutant: a copy of the code with one deliberate defect. A good test suite fails on it ("kills" it).
- Probe: a small experiment aimed at one suspected weakness.
- Grace period: how long the watchdog waits before calling the engine hung (default 300 s).
- Pre-flight: the checks run.sh makes before starting the engine.
- Soak: a long unattended run to expose slow failures.
- Other terms: see the README word list.
