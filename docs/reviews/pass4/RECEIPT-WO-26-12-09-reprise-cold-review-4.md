# RECEIPT - WO-26-12-09-reprise-cold-review-4

## STATUS per output file
- docs/reviews/pass4/REVIEW-4.md: DONE. ASCII only, seven sections (VERDICT,
  EARLIER FINDINGS, NEW FINDINGS, CLAIMS CHECKED, WHAT I RAN, WHAT I DID NOT CHECK, LEGEND).
- docs/reviews/pass4/probes/: DONE. 11 probes (u1 to u11), each with its purpose
  and run line in its header. Temporary files go under docs/reviews/pass4/scratch/ and are removed on exit (u2, u3, u6
  recreate the empty scratch folder when run).
- docs/reviews/pass4/scratch/: deleted when done, as the WO requires (it held the
  run outputs, the docker chain script, the fresh clone and a clone at dac4695 used for one comparison).
- This receipt: DONE.

## MODEL
Ran as Opus 5.5 (claude-opus-5-5), matching the WO's EXECUTOR line. MODEL GATE passed at the start, before any work.

## COMMANDS RUN
Full table with exit codes and results: REVIEW-4.md section 5. In short:
- Unit tests 20 times (docs/reviews/pass3/probes/t20_unit_tests_20_times.sh): 20 of 20 `Ran 191 tests ... OK`.
- python3 scripts/dev/fuzz.py: 600 runs, 0 with a problem.
- mutants.py --list (190); --only hangs, never-airing, unread, link: 3, 3, 3, 7 killed, 0 survived.
- make_demo.sh; run_demo.sh 100; resilience.sh; audit_probe.sh; live_run.sh: all exit 0, ALL PASS (12, 26, 24, 52).
- Earlier reviewers' probes re-run: e1, e2, c1, f1, g1, m1, w1 (pass3); q3, q8, q11, q12 (pass2); p3 (pass1).
- My probes u1 to u11; u3 case A also from a clone at dac4695.
- Engine-image unit tests (191 OK); Python 3.10 from the local python:3.10-slim image with the host's PyYAML
  (191 run, 25 skipped without ffmpeg, OK).
- Fresh clone into docs/reviews/pass4/scratch/clone: unit tests OK, make_demo.sh OK, run_demo.sh 60 ALL PASS.
- Docker strictly one at a time; container names used: playout-review, playout-demo, playout-probe, playout,
  playout-crashloop (the last four by the repo's own scripts). None left running.

## BLOCKERS
None. Not run, by the WO's limits: test_py310.sh as written (needs the network), the soak, the full mutation run.

## FINDINGS count by severity
- CRITICAL: 0
- HIGH: 0
- MEDIUM: 2 (U1 introduced: a group-readable library airs only what the container can open, silently; U2 there
  before: a spell of failed picks spends the no-repeat window for days)
- LOW: 6 (U3 to U8)
- Earlier findings: T2, T3, T5, T6, T7, T8, T9, S4, S7 FIXED; T4 FIXED for the reported shapes; T1 and T10 PARTLY FIXED.
- Verdict: not today, but close. Fix U1, fix or document U2, correct the documents; then sendable with U3 to U7
  as known limits.
- No fixes were made; nothing outside the write zone was written. Acceptance self-check: `git status --short`
  empty; nothing new outside docs/reviews/ and demo/; no playout container running.

## WALL TIME
08:12 to 08:57 EST, 2026-12-09: 45 minutes (WO estimate 50).
