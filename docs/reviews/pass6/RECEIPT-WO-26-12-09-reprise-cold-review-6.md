# RECEIPT - WO-26-12-09-reprise-cold-review-6

- Executor: Claude Code, running as Opus 5.5 (claude-opus-5-5), on the review machine. MODEL GATE: matched the WO's
  EXECUTOR line (Opus 5.5, claude-opus-5-5) at session start; no ambiguity.
- Repo: ., HEAD 58c0c10 (main), reviewed against 9867a29.
- Verdict: SHIP AFTER (correct the four statements of X4; X1 to X3 may ship as stated limits).

## STATUS per output file

| File | Status |
|---|---|
| docs/reviews/pass6/REVIEW-6.md | WRITTEN, all seven sections, ASCII |
| docs/reviews/pass6/RECEIPT-WO-26-12-09-reprise-cold-review-6.md | WRITTEN (this file) |
| docs/reviews/pass6/probes/x1_good_file_held_by_the_count_rule.py | WRITTEN (X1) |
| docs/reviews/pass6/probes/x2_same_episode_twice_after_a_long_spell.py | WRITTEN (X2) |
| docs/reviews/pass6/probes/x2_early_airings_after_a_spell.py | WRITTEN (X2) |
| docs/reviews/pass6/probes/x_prefetch_order_in_real_history.py | WRITTEN (X2 premise) |
| docs/reviews/pass6/probes/x3_more_second_look_mutants.py | WRITTEN (X3) |
| docs/reviews/pass6/probes/x4_run_sh_rights_as_root.sh | WRITTEN (V4 re-check) |
| docs/reviews/pass6/probes/v3_rerun_copy.py, v4_rerun_copy.sh | WRITTEN: the fifth reviewer's v3 and v4 probes with only their scratch path moved from docs/reviews/pass5/scratch to docs/reviews/pass6/scratch, so that re-running them wrote nothing under docs/reviews/pass5 |
| docs/reviews/pass6/scratch/ | DELETED when done |

## COMMANDS RUN

All are in REVIEW-6.md section 5, with exit codes and results. In short: git diff/show/log/status; git archive of
9867a29 and affe0cd into scratch; the fifth reviewer's v1 and v2 probes; v3 and v4 through the path-moved copies;
pass4 u7 probe; my probes x1, x2 (two), x_prefetch, x3, x4; `python3 -m unittest discover -s tests` (216 OK);
`python3 scripts/dev/fuzz.py` (600 runs, 0 problems); `python3 scripts/dev/mutants.py --list` (219) and `--only`
"second look", "a fallback after a spell", "longest episode" (6 killed, 0 survived); `bash scripts/dev/live_run.sh`
(LIVE RUN: ALL PASS, 52 PASS); `docker run --rm --entrypoint liquidsoap playout --version` (2.4.6). Docker was used
one run at a time; no container name of the WO's list is left.

## BLOCKERS

None.

## FINDINGS (count by severity)

- CRITICAL 0, HIGH 0, MEDIUM 0, LOW 4.
- X1 LOW: with over about 90 percent of the library damaged, the count rule holds every playable file out of reach
  during a spell (1 aired in 72 h with 1 good file of 12; affe0cd aired it hourly). REPRODUCED.
- X2 LOW: after a spell of an hour or more, tries tie on planned start and the fallback hands out one file every
  10 s; with the engine's prefetch (9 of 42 in the real demo history) the same episode can air twice in a row, or
  two episodes early instead of one. INTRODUCED by the V1 fix. REPRODUCED.
- X3 LOW: three plausible mutants of the second look survive (cap 3, topic-relaxed scope, offers by id only).
  REPRODUCED.
- X4 LOW: four statements in README.md and docs/AUDIT-0.3.md claim more than the code does ("one, never more",
  "the rest of the library in turn", "12 aired in every case", a process limit for the start-up checks); the
  VERIFIED sweep is in a git-ignored script.
- Earlier findings: V1, V2, V3, V4 FIXED (V1 for every reported case); V5 FIXED for its three statements; W17
  CORRECT CHANGE (the old assertion encoded the V1 behaviour; no design keeps both for spells of any length).
- Out of scope, logged not acted on: an untracked file scripts/dev/ph002_w17.sh appeared in the repo during this
  review (not written by me); scripts/dev/pickup002.sh, scope6.sh, seat002.sh were untracked when I started.

## WALL TIME

2026-12-09 15:58 to 16:24 EST (clock polled at start and end), about 26 minutes against the 30-minute estimate.
