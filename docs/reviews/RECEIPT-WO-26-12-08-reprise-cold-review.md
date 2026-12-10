# RECEIPT - WO-26-12-08-reprise-cold-review

## STATUS per output file

| File | Status |
|---|---|
| docs/reviews/REVIEW.md | DONE. All six sections (VERDICT, FINDINGS, CLAIMS CHECKED, WHAT I RAN, WHAT I DID NOT CHECK, LEGEND), ASCII only. |
| docs/reviews/probes/ (11 scripts) | DONE. The reproduction commands cited by REVIEW.md, kept so the orchestrator can re-run every REPRODUCED finding. All ASCII. |
| docs/reviews/scratch/ | DELETED as the WO requires (including the fresh clone). |
| This receipt | DONE. |

## MODEL

Ran as Opus 5.5 (claude-opus-5-5), which matches the WO's EXECUTOR line. The MODEL GATE passed at session start.

## COMMANDS RUN

Full table with exit codes and one-line results: REVIEW.md section 4. In short:
- `python3 -m unittest discover -s tests`: exit 0, 104 tests OK.
- `python3 scripts/dev/mutants.py`: exit 0, 95 of 95 killed.
- `bash scripts/dev/make_demo.sh`, `bash scripts/dev/run_demo.sh 100`, `bash scripts/dev/resilience.sh`,
  `bash scripts/dev/audit_probe.sh`, `bash scripts/dev/live_run.sh`: all exit 0, all checks PASS. These ran
  one at a time, never two docker scripts at once.
- Fresh clone in docs/reviews/scratch/clone: unit tests, make_demo, run_demo 60, all exit 0. git status showed only
  ignored files. Tests and mutant counts were also taken at commits 7ffcdaf and a4793c1.
- Reviewer probes: docs/reviews/probes/p1, p2, p3, p4, p5, p6, p8 (no containers) and l1, l2, l3, l4 (live engine,
  one at a time; l2 was run twice, the second time after making the script ASCII-only). A CRLF .env probe was
  run and then deleted because it showed no defect.

## BLOCKERS

None. Limits are listed in REVIEW.md section 5: no YouTube, no real masters, no runtime check on Python 3.10 or
3.11 (no PyYAML there, and installs are forbidden), overlay off not run, soak not run.

## FINDINGS count by severity

15 findings: CRITICAL 0, HIGH 3 (R1 to R3), MEDIUM 6 (R4 to R9), LOW 6 (R10 to R15). 12 are REPRODUCED by a
named command, 2 are READ (R12, R13), and R15 mixes both.

Out of scope, logged and not touched:
- scripts/dev/dispatch.sh and scripts/dev/dispatch2.sh were already untracked in the repo when the session
  started. They are not mine. I did not read or change them.
- docs/reviews/ is listed in the repo's .gitignore, so `git status` will not show this write zone.

## ACCEPTANCE STATE at hand-off (22:40 EST)

- `git status --short` shows only the two untracked dispatch scripts listed above. No tracked file is modified,
  and nothing new is outside docs/reviews/ (demo/ is ignored).
- `docker ps -a` lists no container named playout, playout-demo, playout-probe, playout-soak or playout-review.

## WALL TIME

22:09:01 to about 22:41 EST, 2026-12-08: about 32 minutes against the 40-minute estimate.
