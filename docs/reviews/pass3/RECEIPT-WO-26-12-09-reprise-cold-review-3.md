# RECEIPT - WO-26-12-09-reprise-cold-review-3

- Executor: Claude Code on the review machine. MODEL GATE: running as Opus 5.5 (claude-opus-5-5), matching the WO's EXECUTOR
  line; checked first, before any work.
- Repo: ., reviewed at commit dac4695 (main, HEAD).

## STATUS per output file

| File | Status |
|---|---|
| docs/reviews/pass3/REVIEW-3.md | WRITTEN. All seven sections (VERDICT, EARLIER FINDINGS, NEW FINDINGS, CLAIMS CHECKED, WHAT I RAN, WHAT I DID NOT CHECK, LEGEND). ASCII only (checked with grep for non-ASCII bytes: none). |
| docs/reviews/pass3/probes/ (12 files) | WRITTEN. a1, c1, c2, e1, e2, f1, g1, h1, h2, m1, t20, w1; each states what it shows and how to run it from the repo root. |
| docs/reviews/pass3/RECEIPT-WO-26-12-09-reprise-cold-review-3.md | WRITTEN (this file). |
| docs/reviews/pass3/scratch/ | DELETED as the WO requires (it held the fresh clone, chain scripts and logs). |

## COMMANDS RUN

Every command, exit code and one-line result is in REVIEW-3.md section 5. In short:
- Unit tests 20 times (168 tests, 20 of 20 OK); fuzz (600 runs, 0 problems); mutants --list (168) and --only for
  hang, fix-clock, recent floor, link, duration (31 run, 31 killed).
- make_demo.sh; run_demo.sh 100 (overlay on and off); resilience.sh; audit_probe.sh; live_run.sh; engine-image unit
  tests: all pass, run twice, counts 12, 26, 24, 43 and 168, matching docs/AUDIT-0.3.md.
- Earlier probes re-run: p3, l1, l3, q1, q2, q3, q8, q11, q12, q13, q14.
- My probes: the 12 listed above.
- Fresh clone at dac4695 into the scratch folder: unit tests, make_demo.sh, run_demo.sh 60 all pass.
- Docker work strictly one command at a time; final `docker ps -a`: no playout container left. Final
  `git status --short`: no modified tracked file; nothing new outside docs/reviews/ and demo/ (both git-ignored).

## BLOCKERS

None. Not done, by the WO's own limits or by choice (listed in REVIEW-3.md section 6): the full 35-minute mutant run
(spot-checks instead), Python 3.10 tests (need the network), the soak, all_checks.sh as one run, anything against
YouTube or real masters.

## FINDINGS count by severity

- CRITICAL 0, HIGH 1 (T2), MEDIUM 1 (T1), LOW 8 (T3 to T10). All REPRODUCED except T10, which is documentation and
  is checked claim by claim in section 4.
- Earlier findings: FIXED S1, S2, S3, S5, S6, R1, R10; PARTLY FIXED S4, S7, R9; NOT FIXED none.
- Must change before sending (my verdict): T2, a station whose files the engine cannot read goes on air on the
  standby clip with no alert, no warning beyond start-up, and a clean daily report; T1, two hangs that both
  recovered produce 21 hourly "keeps failing" alerts; and the documents (T10).

Out-of-scope observations, logged not fixed:
- docs/reviews/pass2/probes/q8 now leaves the container playout-review running, because it assumed run.sh would refuse
  (my next probe in the chain removed it). Whoever re-runs q8 alone should `docker rm -f playout-review` afterwards.
- Running the unit tests creates tests/__pycache__/ (git-ignored); it was left in place as a byproduct of the
  WO-sanctioned test runs.

## WALL TIME

05:37 to 06:26 EST, 2026-12-09 (clock polled at start and at the end): about 50 minutes.
