# RECEIPT - WO-26-12-09-reprise-cold-review-5

- Executor: Claude Code on the review machine, running as Opus 5.5 (claude-opus-5-5). MODEL GATE: passed (the WO's EXECUTOR
  line names Opus 5.5; the session reports claude-opus-5-5).
- Repo: . at 9867a29 (main). Read only; nothing committed.

## STATUS per output file

| File | Status |
|---|---|
| docs/reviews/pass5/REVIEW-5.md | WRITTEN. Seven sections, ASCII only (checked with grep for non-ASCII bytes: none). Verdict: SHIP AFTER (fix V1 and V4, correct V5). |
| docs/reviews/pass5/probes/v1_fallback_stuck_on_a_bad_file.py | WRITTEN. V1, run on HEAD and on affe0cd. |
| docs/reviews/pass5/probes/v2_lost_reports_become_tries.py | WRITTEN. V2, run on HEAD and on affe0cd. |
| docs/reviews/pass5/probes/v3_try_rule_mutants.py | WRITTEN. V3 (makes and removes copies under docs/reviews/pass5/scratch/). |
| docs/reviews/pass5/probes/v4_root_check_vs_engine_caps.sh | WRITTEN. V4 and the --group-add check. |
| docs/reviews/pass5/probes/v5_unit_tests_py310_offline.sh | WRITTEN. Unit tests on the local python:3.10-slim image without network. |
| docs/reviews/pass5/scratch/ | DELETED when done, as the WO asks. To re-run v1 and v2 against affe0cd, recreate it with the command in REVIEW-5's header. |
| docs/reviews/pass5/RECEIPT-WO-26-12-09-reprise-cold-review-5.md | This file. |

## COMMANDS RUN

All from the repo root. Full list with exit codes and results: REVIEW-5.md section 5. In short:
- `git diff affe0cd HEAD` (all changed files), `git diff --stat 043b966 9867a29`, `git archive affe0cd playout` into scratch.
- My probes: v1 and v2 on HEAD and on affe0cd, v3, v4, v5.
- `python3 -m unittest discover -s tests` (207 OK); `python3 scripts/dev/fuzz.py` (600 runs, 0 problems).
- `python3 scripts/dev/mutants.py --list` (210) and `--only tries`, `--only "a try"`, `--only plan-ahead`,
  `--only "discarded by a restart"` (14 killed, 0 survived). The full list was not run, as the WO says.
- Earlier reviewers' probes: pass4 u7, u10, u4, u5, u1, u3, u2, u9, u6 (all exit 0).
- simulate on the demo station at HEAD and affe0cd (identical output).
- `bash scripts/dev/live_run.sh` (LIVE RUN: ALL PASS, 52 checks).
- Docker strictly one at a time. Final checks: `git status --short` (clean), `docker ps -a` (no playout container).

## BLOCKERS

None.

## FINDINGS (count by severity)

- CRITICAL 0, HIGH 0, MEDIUM 2 (V1, V4), LOW 3 (V2, V3, V5). V1 and V2 were introduced by the U2 fix; V4 was
  there before this round (the README line added in this round claims it is covered).
- Earlier findings: U1, U3, U4, U5, U6, U7 FIXED; U2 and U8 PARTLY FIXED.
- Notes for the orchestrator, outside the findings:
  - The WO's INPUTS line names "docs/reviews/pass5/REVIEW-4.md". The file is docs/reviews/pass4/REVIEW-4.md; I read that one.
  - The WO lists scripts/dev/live_run.sh as changed; it did not change between affe0cd and HEAD.
  - docs/reviews/pass4/probes/u5_extra_mutants.py (allowed to run) makes and removes temporary copies under
    docs/reviews/pass4/scratch/. That folder was empty after the run. Nothing an earlier reviewer wrote was changed.
  - v3 re-creates docs/reviews/pass5/scratch/ while it runs and removes its copies; delete the empty folder after.

## WALL TIME

11:07 to 11:31 EST on 2026-12-09 (clock polled at start and end), about 24 minutes against an estimate of 30.
