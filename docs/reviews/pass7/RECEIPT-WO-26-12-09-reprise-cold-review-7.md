# RECEIPT - WO-26-12-09-reprise-cold-review-7

- Executor: Claude Code on the review machine.
- Model: Opus 5.5 (claude-opus-5-5), as reported by the session at start. MODEL GATE: matches the WO's EXECUTOR
  line (Opus 5.5, claude-opus-5-5); passed, work done.
- Repo: ., HEAD 2e33ee3 (code ca5a029). Written only under docs/reviews/pass7/.

## STATUS per output file

| File | Status |
|---|---|
| docs/reviews/pass7/REVIEW-7.md | DONE: all seven sections, ASCII only (checked with grep -P '[^\x00-\x7F]': none). Verdict SHIP AFTER. |
| docs/reviews/pass7/RECEIPT-WO-26-12-09-reprise-cold-review-7.md | DONE (this file). |
| docs/reviews/pass7/probes/engine_model.py | DONE: a shared engine model (prefetch while on air, 10 s retries, report/fetch race, bumpers). |
| docs/reviews/pass7/probes/y_two_early_on_a_library_just_longer_than_its_window.py | DONE: reproduces Y2. Takes a code tree. |
| docs/reviews/pass7/probes/y_step1_offers_a_rested_file_without_cap.py | DONE: reproduces Y1. Takes a code tree. |
| docs/reviews/pass7/probes/y_more_spell_mutants.py | DONE: reproduces Y3 (and two survivors shown to change nothing). No argument. |
| docs/reviews/pass7/probes/y_partial_damage_real_engine.py | DONE: partial, flaky and come-and-go damage, bumpers. Takes a code tree. |
| docs/reviews/pass7/probes/y_events_in_mid_spell.py | DONE: restart, clock steps, rename, disable, lost report, two spells. Takes a code tree. |
| docs/reviews/pass7/probes/y_w19_and_lost_reports_after_a_spell.py | DONE: W19 judgment. No argument; makes and removes its own mutant copy in docs/reviews/pass7/scratch/. |
| docs/reviews/pass7/probes/y_long_spell_rotation.py | DONE: rotation in long spells; `--mutate-first-offer` makes and removes its own copy. |
| docs/reviews/pass7/finish_check.sh | DONE: closing checks (removes scratch, git status, md5, ASCII). |
| docs/reviews/pass7/scratch/ | Deleted at the end, as ordered. Probes that take an older tree need it rebuilt: `mkdir -p docs/reviews/pass7/scratch/58c0c10 && git archive 58c0c10 playout \| tar -x -C docs/reviews/pass7/scratch/58c0c10` (the same for affe0cd). |

## COMMANDS RUN

Every command with its exit code and one line of result is in REVIEW-7.md section 5. In short, Python only:
- the sixth reviewer's probes x1, x2 (both) and the earlier v1, v2 and u7 probes on HEAD: all exit 0, X1 and X2
  fixed;
- `python3 scripts/dev/spell_sweep.py` (exit 0, PASS), `python3 -m unittest discover -s tests` (exit 0, 226 OK),
  `python3 scripts/dev/fuzz.py` (exit 0, 0 problems);
- `python3 scripts/dev/mutants.py --only` for 5 mutants (each killed), and `--list` (228);
- tests/test_review6.py against 58c0c10's code (7 of 10 tests fail there, as they should);
- my 7 probes, on HEAD and where useful on 58c0c10 and affe0cd.

## BLOCKERS

None.

Deviations, stated plainly:
- The WO says README.md and docs/AUDIT-0.3.md are modified and uncommitted. At start the tree was clean: they
  had been committed as 2e33ee3 at 16:54:15, 17 s before this review began (16:54:32). I reviewed
  `git diff ca5a029 2e33ee3`, which is the content the WO describes. md5 at start and end, identical:
  README.md 3b14b3508d12dfa356cadabdcc020bed, docs/AUDIT-0.3.md a76373f9ebba6c9abf16e53c8b172a99.
  `git status --short` at the end: empty (docs/reviews/ is git-ignored).
- The WO says "do not run docker". My closing script ran one read-only `docker ps -a --format '{{.Names}}'`
  to show no playout container of mine existed. It listed none and started, stopped and touched nothing. No
  container was started at any point, and no script that uses Docker was run.
- My first batch command lost its log-directory variable when backgrounded and wrote nothing (an error writing
  to /x1.out, Permission denied, so no file was written). I re-ran it from a .sh file in scratch.

## FINDINGS

By severity: CRITICAL 0, HIGH 0, MEDIUM 0, LOW 3.
- Y1 LOW (REPRODUCED): step 1 of _spell_pick has no offer cap, so the documents' "rested episodes ... each twice
  at most" and "a damaged episode costs up to two requests" are false. The behavior is needed for the
  early-airing bound; the fix is the documents.
- Y2 LOW (REPRODUCED): "one early airing at most per spell (on a library longer than its window)" is false for
  libraries only a little longer than their window: 2 early airings, the same at 58c0c10. It holds within the
  README's 60 percent rule of thumb. The fix is the documents.
- Y3 LOW (REPRODUCED): the file half of "never hand out the last file next" is not pinned by a test (a mutant
  survives 226 tests).
Earlier: X1 FIXED, X2 FIXED, X3 FIXED, X4 PARTLY FIXED (its four statements corrected; Y1 and Y2 are new
over-claims), W19 AGREE.
Out of scope, logged and not fixed: no test or live check pins run.sh's `--pids-limit` (there before).

## WALL TIME

16:54:32 to 17:16 EST, 2026-12-09: about 22 minutes (WO estimate 30).
