# RECEIPT - WO-26-12-08-reprise-cold-review-2

- Executor: Claude Code on the review machine. Model run as: Opus 5.5 (claude-opus-5-5). MODEL GATE: matched the WO's
  EXECUTOR line at the first action; no mismatch, no ambiguity.
- Repo: . at commit bcf444e (main). Reviewed 2026-12-09 00:00 to 00:31 EST.

## STATUS per output file

| File | Status |
|---|---|
| docs/reviews/pass2/REVIEW-2.md | WRITTEN. ASCII only, all seven sections (VERDICT, FIRST-REVIEW FINDINGS, NEW FINDINGS, CLAIMS CHECKED, WHAT I RAN, WHAT I DID NOT CHECK, LEGEND). |
| docs/reviews/pass2/probes/ (13 scripts, q1 to q14 without q7) | WRITTEN. Each REPRODUCED finding names its probe and the output it prints. q7 (cover-art master) was deleted: ffmpeg would not build the master it needed, so it proved nothing. |
| docs/reviews/pass2/scratch/ | DELETED when done, as the WO requires (it held the chain logs and the fresh clone). |
| This receipt | WRITTEN. |

Acceptance self-check: `git status --short` shows no modified tracked file and nothing new outside docs/reviews/ (docs/reviews/
and demo/ are git-ignored). No container named playout, playout-demo, playout-probe, playout-soak, playout-review or
playout-crashloop is left (checked with `docker ps -a` at 00:30). Nothing under docs/reviews/ written by the first reviewer
was changed. No commits.

## COMMANDS RUN

All from the repo root; every Docker run one at a time (two serial background chains, then single runs).
- `python3 -m unittest discover -s tests` (exit 0, 146 OK)
- `python3 scripts/dev/fuzz.py` (exit 0, 600 runs, 0 problems)
- `python3 scripts/dev/mutants.py` (exit 0, 147 killed of 147, 17 min 15 s)
- `bash scripts/dev/make_demo.sh` (0); `bash scripts/dev/run_demo.sh 100` (0, 12 PASS); `bash scripts/dev/resilience.sh`
  (0, 26 PASS); `bash scripts/dev/audit_probe.sh` (0, 24 PASS); `bash scripts/dev/live_run.sh` (0, 37 PASS)
- engine-image unit tests, the image_tests command from scripts/dev/all_checks.sh (0, 146 OK)
- first review probes: p1 (exit 1: IndexError because the fixed scheduler never draws X, as expected), p2, p3, p4, p5,
  p6, p8, l1, l2, l3, l4 (all 0)
- my probes: q1, q2, q3, q4, q5, q6, q8, q9, q10, q11 (run twice; the first run had a file-name clash in my own
  script), q12, q13 (run twice to find the truncation the tolerance accepts), q14 (all 0)
- fresh clone: `git clone` into docs/reviews/pass2/scratch/clone; unit tests (0, 146); `git checkout 1e08d7c` tests (143)
  and `mutants.py --list` (141), back to main (147); `bash scripts/dev/make_demo.sh` (0); `bash scripts/dev/run_demo.sh 60`
  (0, ALL PASS); `git status --short --ignored` (only demo/ and __pycache__/)
- `git diff b60c198 HEAD` (the fixes), `git status --short`, `docker ps -a`, `date`
Not run: scripts/dev/test_py310.sh (installs packages from the network), scripts/dev/soak.sh (not in the WO list),
the overlay-off demo, and all_checks.sh as one run (its parts were run separately).

## BLOCKERS

None.

## FINDINGS count by severity

New findings (REVIEW-2.md section 3): CRITICAL 0, HIGH 1 (S1), MEDIUM 2 (S2, S3), LOW 4 (S4 to S7). All 7 REPRODUCED.
First-review findings (REVIEW-2.md section 2): 12 FIXED (R2 to R8, R11 to R15), 3 PARTLY FIXED (R1, R9, R10),
0 NOT FIXED.

## WALL TIME

00:00:37 to about 00:32 EST, 2026-12-09: about 32 minutes (WO estimate 45).
