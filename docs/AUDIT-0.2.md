# Playout 0.2 - Fix Record and Second Audit

> HISTORY. This describes version 0.2, under the working name Playout. Some statements here were
> later found wrong. The current record is docs/AUDIT-0.3.md.

- Date: 2026-12-08. Scope: version 0.2, which is version 0.1 with the first audit's findings fixed.
- Verdict: nothing found by either audit that can be fixed or proven on a test bench remains open.
  What remains needs YouTube or real episodes: the live check has never spoken to YouTube (O1), and
  nothing has run against a real ingest, real masters or for days (O2). Read section 4 before trusting it.
- Limits of this audit: same author, same session as the code. It is backed by tests anyone can
  re-run, but it is not an independent review (O4).
- Tags: VERIFIED = a test, probe or proof script in this repo showed it. INFERRED = concluded from
  reading the code. LIKELY = expected from how the tool is documented to behave, not run.

## 1. Evidence for version 0.2 (all VERIFIED, 2026-12-08, final code)

| Check | Result | Re-run |
|---|---|---|
| Unit tests | 91 of 91 pass | `python3 -m unittest discover -s tests` |
| Mutation check | 79 deliberate defects, 79 caught, 0 survived | `python3 scripts/dev/mutants.py` |
| Demo stream | 11 of 11 checks pass, overlay on and off | `bash scripts/dev/run_demo.sh 100` |
| Resilience | 26 of 26 checks pass across 5 scenarios | `bash scripts/dev/resilience.sh` |
| Audit probes | 24 of 24 checks pass across 8 probes | `bash scripts/dev/audit_probe.sh` |

Version 0.1 for comparison: 38 tests, 36 mutants of which 11 survived.

## 2. First-audit findings: what was done

| ID | Finding in 0.1 | Status | What changed, and the proof |
|---|---|---|---|
| H1 | A dead stream could look healthy | BUILT, NOT PROVEN LIVE | Watchdog can ask YouTube whether the broadcast is live; after 3 "no" answers it restarts once and alerts. Tested against canned answers only. See O1. |
| H2 | A typo made the watchdog restart the engine every 5 minutes | FIXED | Watchdog names the exact error and does not restart; a broken catalog falls back to the last good copy. Resilience C and D. |
| H3 | Three prep safety tests passed for the wrong reason | FIXED | Tests rebuilt on a real clip; the three mutants are now caught. |
| M1 | `enabled: 'false'` in quotes aired the episode | FIXED | Only true or false is accepted; the error names the episode. Probe P1. |
| M2 | Start-up check passed with no playable file | FIXED | `scheduler.py check`, used by run.sh. Probe P3. |
| M3 | `--force` left a stale duration | FIXED | Duration line rewritten in place. Probe P6. |
| M4 | Report, history and watchdog loop untested | FIXED | New tests for both commands and the loop; every related mutant caught. |
| M5 | Hang detection took up to two episode lengths | FIXED | Now one episode length plus the grace period. Test `test_heartbeat_...`. |
| M6 | History recorded picks, not airings | FIXED | Engine reports each airing; picks never played are dropped at engine start. Resilience E. |
| M7 | One-pass loudness | FIXED | Measure, then apply. Demo: 8 masters from -3 dB to -24 dB all land at -16.0 LUFS within 0.05. |
| M8 | Real-world behavior unproven | OPEN | See O2. |
| L1 | Unsafe episode ids broke the engine line | FIXED | Ids limited to letters, digits, dot, dash, underscore. Probe P2. |
| L2 | Simultaneous picks could collide | FIXED | Pick and record happen under one lock. Probe P5 (40 of 40 distinct) and a lock test. |
| L3 | Silent master failed with a raw ffmpeg message | FIXED | Refused up front with a plain reason. Probe P6. |
| L4 | Host networking; image pinned by tag only | FIXED IN PART | run.sh no longer uses host networking; base image pinned by digest. Packages added to the image are still unpinned. See O3. |
| L5 | Quoted values in .env | FIXED | run.sh refuses and says why. Probe P4. |
| L6 | Long titles untested | FIXED | Titles over 60 characters are shortened, counted in characters. Probe P7 frame. |
| L7 | Standby played at every start; two manual steps to make it | FIXED | Standby is left the moment an episode is ready (about 1 s at start); `prep.py standby` makes it in one step. |
| L8 | Liquidsoap 2.4.0 | FIXED | 2.4.6, pinned by digest. |
| L9 | Two harmless surviving mutants | FIXED | One got a test (tie case); the other was dead code and was removed. |

## 3. New findings in the second audit

| ID | Sev | Finding | Status |
|---|---|---|---|
| N1 | HIGH | `--cut` removed the stretch from the picture but not the sound. Present in 0.1; the first audit missed it because nothing ran the cut on a real file. Found by the new real-clip test. | FIXED: trim and rejoin per stream; test checks both stream lengths. |
| N2 | MEDIUM | An on-air report was credited to the oldest waiting pick of that episode. After a lost report this made the daily report show a repeat that never happened on air. Found by the resilience run. | FIXED: credited to the newest; test added. |
| N3 | MEDIUM | The cooldown was judged against the planned start. After a restart an episode can start up to one episode length earlier than planned, so it could air slightly inside the window. | FIXED: judged at pick time, which can only make the gap longer. Test added. |
| N4 | MEDIUM | With a config problem present, the watchdog stopped checking for hangs and stopped asking YouTube. | FIXED: only the pointless restart is suppressed. Test added. |
| N5 | LOW | Scheduler warnings (for example "using the last good copy") never reached the engine log. | FIXED. |
| N6 | LOW | `watchdog.py --once` exited 0 while a config problem was outstanding. | FIXED. |
| N7 | LOW | Loudness fallback to one pass was silent. | FIXED: prints a note. |
| N8 | LOW | Nothing kept the watchdog itself running. | FIXED: systemd unit example. |
| N9 | LOW | Three tests were too weak (3 mutants survived the first 0.2 run), and the lock test relied on luck. | FIXED: all 79 now caught. |
| N10 | INFO | A damaged library file is skipped by the engine with no visible break. Nobody is told at the moment it happens. | HANDLED: counted in the daily report as "picked with no on-air report". Probe P7. |

## 4. Still open

| ID | What | Why it is open |
|---|---|---|
| O1 | The YouTube live check has never been run against YouTube. | Needs an API key and a real broadcast. Until then treat H1 as not fixed. |
| O2 | No real ingest, no real episode masters, no multi-day run, no CPU measurement. | Needs a channel and real files. The first unlisted test stream answers all four. |
| O3 | Packages added to the engine image (python3, ffmpeg, fonts) are not version-pinned. | Pinning Debian package versions breaks rebuilds when the archive moves on. Accepted risk; the base image is pinned. |
| O4 | No independent review. | Both audits were done by the author of the code. |

## 5. Known limits (by design, not defects)

- The real gap between two airings is the window plus up to one episode, never less than the window.
- A hung engine is noticed within one episode length plus the grace period (default 5 minutes), not sooner.
- If an on-air report is lost (for example during a config outage), that pick keeps its planned time and
  shows in the report as "picked with no on-air report".
- Prep uses the first audio track of a master and does not deinterlace or convert HDR. INFERRED.
- If the loudness target cannot be reached without clipping, ffmpeg quietly reverts to its one-pass mode. LIKELY.
- The engine prints one harmless cache warning at each start.
- The prep safety tests need ffmpeg; without it they are skipped, not failed.

## 6. How this audit was done

1. Fixes were written with tests first where the finding was a behavior (M1, L1, M3, cut, loudness).
2. Every proof script was changed from printing numbers to asserting them, so each exits non-zero on failure.
3. The mutation list was extended from 36 to 79 defects covering the new code; survivors were treated as
   findings (N9), not waved through.
4. The new code was read line by line for failure behavior (N4 to N8 came from this).
5. All proofs were re-run from scratch on the final code after the last change.

## Words used here

- Mutant: a copy of the code with one deliberate defect. A good test suite fails on it.
- Probe: a small experiment aimed at one suspected weakness.
- On-air report: the engine telling the scheduler that an episode has started playing.
- Last good copy: the most recent catalog that loaded without error.
- Grace period: how long the watchdog waits past the expected sign of life before calling the engine hung.
- LUFS: the standard unit of perceived loudness for broadcast audio.
- Other terms: see the README word list.
