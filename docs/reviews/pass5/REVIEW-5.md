# Playout 0.3 - fifth independent review (a short read of the fourth round of fixes)

- Work order: WO-26-12-09-reprise-cold-review-5. Reviewer: Claude Code, Opus 5.5 (claude-opus-5-5), on the review machine.
- Reviewed: commit 9867a29 (main, HEAD), the changes since affe0cd, 2026-12-09, 11:07 to 11:31 EST.
  No tracked file was changed.
- Scope as ordered: U1 and U2 first, U3 to U7 one check each, the documents, a verdict. Not a whole-repo hunt.
- My probes are in docs/reviews/pass5/probes/ and run from the repo root.
  v1 and v2 take a code tree as argument: `.` for HEAD, or a tree of affe0cd made with
  `mkdir -p docs/reviews/pass5/scratch/old && git archive affe0cd playout | tar -x -C docs/reviews/pass5/scratch/old`.
  v4 needs the image "playout" and uses no container name.

## 1. VERDICT

SHIP AFTER

Fix V1 and V4 and correct the three statements in V5 first. All eight findings of the fourth review are fixed for
the case that was reported, and I could not break U3 to U7. The engine now has the user's groups (u3 case A:
8 of 8 on air, was 1 of 8), and a spell of failed picks no longer spends the window (u7: 0 airings back inside
96 h after 20, 30 or 60 minutes of failures, was 80, 20, 16). The unit tests (207), the fuzz (600 runs), the
repo's mutants I re-ran for the try, plan-ahead and restart rules (14 of 14 killed) and the live run all pass. There is no CRITICAL or HIGH finding.
But the U2 fix brought a regression that the tests, the fuzz and simulate cannot see, because none of them
asks whether good episodes still get on air. On a library shorter than its window, once 5 failed picks have
turned the rest into tries, the fallback re-judge hands the engine the same damaged file every 10 seconds for
good (V1). Six damaged new episodes added to a 12-episode station keep the stream on the standby clip for the
whole 6 h measured, with nothing aired; at affe0cd the same station airs 12 episodes in those 6 h. The
watchdog does alert, and the README advises against libraries this small, but the demo station is one. V4 is
U1's defect through another door, and it was there before this round: when root starts run.sh, its
in-container check runs with Docker's default capabilities and the engine runs with none. Files of another
user with mode 640 pass both checks, and the engine cannot open them, so the README's new claim that run.sh
"lists every file the engine may not open" is false for `sudo bash scripts/run.sh`. Both fixes are small (V1:
leave tried episodes out of the re-judged fallback while any untried one remains; V4: give inside() the
engine's `--cap-drop ALL --security-opt no-new-privileges`). With them and V5 done I would send this to a
stranger, with V2 and V3 as known limits. Re-run probes v1 and v4 on the fix; a full new round is not needed.

## 2. EARLIER FINDINGS

| ID | Status | Evidence |
|---|---|---|
| U1 | FIXED for the reported case (residual by another route: V4) | `bash docs/reviews/pass4/probes/u3_group_readable_library.sh` case A (7 of 8 files `12345:100 640`): run.sh exit 0, printed `as the engine sees it: 8 playable episodes`, `distinct episodes aired: ['demo-episode-2', 'demo-episode-4', 'demo-episode-5', 'demo-episode-7']`, `engine log lines 'skipping ... not readable': 0`, report `0 repeats` (was 1 distinct, 4 repeats). Case B (all 8): run.sh exit 0 and 4 distinct aired, which is now right because the engine really can read them. A file this user may not open is listed and counted by `check --durations` (U1ClosedFilesAreNamedTests). `--group-add` with 300 groups, a gid with no name (4242) and a gid of 2000000000: `the process has 303 groups`, docker exit 0 (v4 part 2). The groups widen nothing outside the station: the container has only the two mounts and no devices or sockets (READ, run.sh:38, :74-78). The new "as the engine sees it" line is right and useful: it is the container's own `check` summary with `ok:` renamed. |
| U2 | PARTLY FIXED (the fix introduced V1 and V2) | `python3 docs/reviews/pass4/probes/u7_failed_picks_spend_the_window.py`: 0 airings back inside 96 h after 0, 10, 20, 30 and 60 minutes of failed picks (was 0, 80, 20, 16 at 20, 30, 60). `python3 docs/reviews/pass4/probes/u10_report_during_stall.py`: day of failures `5 episodes, 5.0 h scheduled ... 8638 picked with no on-air report, 0 repeats` (was 8640 episodes, 8619 repeats). The first 5 failed picks of a spell still rest a full window, as AUDIT section 9 says. New faults: V1 (stuck on one damaged file), V2 (an aired pick recorded as a try when reports are lost). |
| U3 | FIXED | `bash docs/reviews/pass4/probes/u2_stall_alert_while_on_air.sh` (real engine, 4 damaged files skipped while g2 is on air): `watchdog --once: exit 0` with no alert (was the stall alert). U3StallAlertTests cover the restart case; mutant `watchdog: an emptied waiting list is taken for recovery` is in mutants.py. By reading, the alert comes at the latest one episode length plus the grace period after trouble starts (watchdog.py:257, scheduler.py:474-481), as AUDIT section 9 says. |
| U4 | FIXED | `python3 docs/reviews/pass4/probes/u4_slow_loop_mixed_lengths.py`: `'stable again' sent 0 times` for lengths 25/150 (15 hang restarts) and 150/25/25 (18), was 7 and 6. By reading (watchdog.py:221-250): on a healthy engine the expected sign of life moves at every new episode, so "stable again" is late by at most one episode length after the hour, never withheld for good. A frozen engine's sign of life does not move after it has settled, so it is not sent. |
| U5 | FIXED | `bash docs/reviews/pass4/probes/u9_prep_start_shapes.sh` case 4 (0.278 s offset, `--cut 20 30`): `prep exit 2: ... picture and sound start 0.28 s apart ... with --cut the sound would slip`; case 3 without a cut keeps the offset as before; cases 1 and 2 refused as before. |
| U6 | FIXED | `bash docs/reviews/pass4/probes/u6_link_walker_shapes.sh` case g: `host check exit 2` and `in-container check exit 2`, both `paths.library_root may not contain '..'`; cases a to f2 unchanged. |
| U7 | FIXED | `python3 scripts/dev/mutants.py --only "discarded by a restart"`: `killed: 1 survived: 0`. The pass4 probe's own text for that mutant no longer exists in the code (`NOT APPLIED` in `u5_extra_mutants.py`); its other four mutants are CAUGHT. |
| U8 | PARTLY FIXED | The seven statements U8 listed are corrected (AUDIT T1 and T4 rows, README alert rows and run.sh lines). Three new statements claim more than is true: V5. |

## 3. NEW FINDINGS

No CRITICAL or HIGH finding. 2 MEDIUM (V1, V4), 3 LOW (V2, V3, V5).

| ID | Severity | File and line | What is wrong | Evidence | Suggested fix | Origin |
|---|---|---|---|---|---|---|
| V1 | MEDIUM | playout/scheduler.py:687-692 (the fallback re-judge), :308-317 (pick_next fallback is deterministic), :436-437 | When the pick made with tries counted is not a normal pick, schedule_next picks again with tries left out (`settled`). Tries never change `settled`, so during a spell every re-judged pick is the same: the longest-rested episode, or, when the only rested ones under `settled` are never-aired episodes, those same few. If that file is damaged, the engine is handed it every 10 s for good, while good files are never offered. This happens on a library shorter than its window once 5 failed picks in a row have made the rest tries. A realistic way in: add a batch of 6 or more new episodes whose files are damaged (an incomplete copy, an export the engine cannot decode) to a small station. New episodes have never aired, so they are picked first, fail, become tries, and the re-judge keeps choosing an untried-looking new one. The stream stays on the standby clip until a person acts; the watchdog alerts. At affe0cd the same station kept airing its good episodes. AUDIT U2 row says the opposite: "A try counts only so that the failing engine is handed a different file each time". Not seen by any test, the fuzz (it checks the window, the report and the heartbeat, not that good files still air) or simulate (it calls pick_next directly and never reaches the re-judge). | REPRODUCED `python3 docs/reviews/pass5/probes/v1_fallback_stuck_on_a_bad_file.py .` case E: `12 good + 6 new damaged, 30 min, window 24 h: in 6 h: 2160 picks, 0 aired, standby 6.00 h; last 50 picks name 1 file(s): ['new03']`; `30 good + 6 new damaged, 60 min, window 48 h: ... 2160 picks, 0 aired, standby 6.00 h`. Same probe on affe0cd (`docs/reviews/pass5/scratch/old`): `12 good + 6 new damaged ...: 18 picks, 12 aired, standby 0.02 h`; `30 good + 6 new damaged ...: 12 picks, 6 aired`. Case D, 12 episodes, 8 damaged, seed 4: HEAD `2160 picks, 0 aired ... ['e07']`, affe0cd `32 picks, 12 aired`. Case B, 10 episodes, 9 damaged: HEAD `1981 picks, 1 aired, standby 5.50 h ... ['e02']`, affe0cd `72 picks, 12 aired`. Control case C (200 episodes, 190 damaged, library longer than the window): HEAD and affe0cd alike, `6 aired`, 50 different files in the last 50 picks. | In the re-judge, keep `settled` for deciding what has rested, but leave out (as extra floor ids) every episode that has a try or failed pick in the current pending run, as long as any enabled episode is left; or, when the re-judged pick is itself not normal, keep the pick made with tries counted (it rotates). Add a test: a library shorter than its window, most files damaged, asserting that a good file is handed out within N picks. | INTRODUCED (U2 fix, the W14 re-judge). |
| V4 | MEDIUM | scripts/run.sh:37-40 (inside() has Docker's default capabilities), :74-78 (the engine has `--cap-drop ALL`); playout/scheduler.py:622 (os.access) | When run.sh is started by root (`sudo bash scripts/run.sh station`, a common habit with Docker), the host check runs as root, which may read anything, and inside() runs `--user 0:0` with Docker's default capabilities, which include reading any file. The engine runs as uid 0 with `--cap-drop ALL`, so it obeys file modes like any user. Library files it cannot open, for example 640 files of the user who owns the library, pass `check`, the in-container `check` and `check --durations`. The engine then skips them, and the station airs what is left over and over with nothing said: the U1 consequence through another door. The README's new line "lists every file the engine may not open" is false in this case. | REPRODUCED premise `bash docs/reviews/pass5/probes/v4_root_check_vs_engine_caps.sh` (one file `-rw-r----- 12345:12345`, the real present_episodes): `as run.sh's inside() runs it (root, default capabilities): present_episodes keeps 1 of 1; open(): opens` and `as the engine runs (root, --cap-drop ALL, no-new-privileges): present_episodes keeps 0 of 1; open(): cannot open (Permission denied)`. The whole run.sh as root was not run (READ for that step: run.sh:30 and :41 run the two checks shown, then start the engine). | Give inside() the same `--cap-drop ALL --security-opt no-new-privileges` as the engine (one shared array for both), or refuse to run as root and say why. | There before (inside() never had the engine's capability flags); this round's README line claims it is covered. |
| V2 | LOW | playout/scheduler.py:462-465 (retrying), :436-437 | retrying() makes a pick a try when 5 or more picks since the last on-air report came, on average, closer than 0.75 of the shortest of their lengths. When on-air reports are lost while episodes air, the run grows by one per episode, and a single damaged file skipped in it (10 s) pulls the average under the line while the run is short. The next pick, which really airs, is recorded as a try. Once reports work again and anything is reported after it, that airing rests nothing, and the episode can come back inside the window. AUDIT section 9 states the trigger ("the engine also asks faster than episodes can play") but not that one skipped file is enough, nor the consequence. | REPRODUCED `python3 docs/reviews/pass5/probes/v2_lost_reports_become_tries.py .` (200 one-hour episodes, 96 h window, 10 damaged files, 12 h of lost reports, 20 seeds): `picks recorded as tries during the 12 h of lost reports that really aired: 3; real airings back inside 96 h: 2 in 1 seeds, shortest gap 34.0 h`. On affe0cd: `0; ... 0 in 0 seeds`. | Count only the picks whose episode length could not have elapsed, rather than the average: for example require that each of the last TRIES_AFTER_PICKS gaps is under the spacing, so one long gap (an airing) breaks the run. Or state the consequence in AUDIT section 9. | INTRODUCED (U2 fix). |
| V3 | LOW | tests/test_review4.py (U2TriesDoNotSpendTheWindowTests); playout/scheduler.py:63-64, :458-465, :692 | The edges of the try rule have no test. Changing TRY_SPACING from 0.75 to 0.95 (aired picks with lost reports on mixed lengths become tries), TRIES_AFTER_PICKS from 5 to 2, judging against the longest instead of the shortest episode, or dropping the count rule (rule 6) from the re-judged fallback pick, leaves all 207 tests passing. The repo's own 14 mutants for these rules are all caught; these four are not among them. | REPRODUCED `python3 docs/reviews/pass5/probes/v3_try_rule_mutants.py`: `SURVIVED TRY_SPACING 0.95: Ran 207 tests ... OK`, `SURVIVED TRIES_AFTER_PICKS 2`, `SURVIVED retrying judged against the longest episode`, `SURVIVED fallback re-judge drops the count rule`; `CAUGHT fallback re-judge only for topic-relaxed picks`. | Add tests at each edge: lost reports on a library of mixed lengths (20 and 60 min) are not tries; 4 failed picks are not tries and the 6th is; a re-judged fallback pick still obeys rule 6. Add the four mutants. | INTRODUCED (new code, incomplete tests). |
| V5 | LOW | docs/AUDIT-0.3.md:5-10 (verdict), :133 (U2 row of section 5), :233-234 (section 9, "If on-air reports fail ..."); README.md:96-98 | Three statements claim more than the code does. (a) AUDIT U2 row: "A try counts only so that the failing engine is handed a different file each time" is false on a library shorter than its window: V1 hands out one file. (b) README "`run.sh` ... lists every file the engine may not open" is false when root runs it: V4. (c) AUDIT section 9 says lost reports plus a fast-asking engine make picks into tries, "Not seen in any test", without saying that one damaged file is enough or that a really aired episode then rests nothing: V2. The verdict "Those two, its six LOW ones ... are fixed" is true for the reported cases; V1 and V2 come from the U2 fix. | Section 4. | Correct each statement and add V1, V2 and V4 to section 5 or section 9 as appropriate. | INTRODUCED (this round's documents). |

Checked and found sound (no finding): history.latest_starts still agrees with the old SQL on 3,000 random
histories without tries (u1: `answers that differ: 0`; one pick on 300,000 rows now 0.33 s, was 0.16 s, because
latest_starts can run twice; irrelevant at real history sizes). mark_aired turns a try that airs into a pick,
and drop_unaired leaves tries alone, so a try that never aired never rests anything after an engine restart. A
pick that airs with its report working is never left as a try: retrying() needs 5 unreported picks in a row,
and any on-air report resets the run. With reports lost and no skipped file, the average gap is at least
(n-1)/n of the shortest length (0.8 at n = 5) against the 0.75 line, so real airings alone are not taken for
tries (test_lost_reports_at_the_pace_of_real_episodes_are_not_tries; V2 is the exception with a skipped file).
Bumpers only lengthen the gaps. A normal pick made with tries counted is also rested without them (tries only
add times; they never set next_report, so leaving them out cannot move any other episode later), so normal
picks are no worse than before. simulate gives byte-identical output at HEAD and affe0cd (demo, 60 days, seed
7), but it never reaches the re-judge. last_end ignores tries, so a spell no longer pushes planned starts out.
The report leaves tries out of episodes, hours and repeats and counts them under "picked with no on-air report"
(u10).

## 4. CLAIMS CHECKED

docs/AUDIT-0.3.md

| Claim | Result | How checked |
|---|---|---|
| Evidence measured on 043b966; the commit after "changes the documents and adds one test (W16); no code" (:3-4) | TRUE | `git diff --stat 043b966 9867a29`: README.md, docs/AUDIT-0.3.md, docs/BUILD-PLAN.md, tests/test_review4.py only. |
| Verdict: four reviews found 15, 7, 10, 8; severity fell; the fourth had no HIGH and said "not today, but close" (:5-8) | TRUE | docs/reviews/pass4/REVIEW-4.md section 1 and 3. |
| "Those two, its six LOW ones, and what the earlier reviewers found are fixed, with a test for each" (:9-10) | TRUE for the reported cases, incomplete | Section 2 above. The U2 fix introduced V1 and V2. |
| "the fourth round of fixes has been read by nobody but its author" (:11) | TRUE at the time written | This review is the first read. |
| Unit tests 206 of 206 on 043b966; 207 now (W16) | TRUE | `python3 -m unittest discover -s tests`: `Ran 207 tests ... OK`. |
| Unit tests in the engine image 206 of 206 | COULD NOT CHECK | Not run (all_checks.sh not in my list). |
| Unit tests on Python 3.10: 200 pass, 6 skipped | COULD NOT CHECK as stated | test_py310.sh needs the network. Local python:3.10-slim, no network, host PyYAML, no ffmpeg: `Python 3.10.22`, `Ran 207 tests ... OK (skipped=25)` (the ffmpeg tests skip). |
| Fuzz 600 runs, 0 with a problem | TRUE | `fuzz: 600 runs of 400 steps, runs with a problem: 0`. It does not look for V1. |
| Mutation check: 210 defects, 209 caught, 1 survived (W16), fixed after | PARTLY CHECKED | `mutants.py --list`: `mutants: 210`. `--only tries` 9 killed, `--only "a try"` 3, `--only plan-ahead` 1 (the W16 mutant), `--only "discarded by a restart"` 1; 0 survived. Full run not repeated. |
| Demo, resilience, probes, soak numbers | COULD NOT CHECK | Not run in this short read. |
| Live run 52 of 52 | TRUE | `bash scripts/dev/live_run.sh`: `LIVE RUN: ALL PASS`, 52 PASS lines. |
| U1 row: engine and checks run with the user's groups; closed files listed and counted; run.sh shows the engine's view; probe case A all 8 on air | TRUE for a non-root user; FALSE when root runs run.sh | u3 A and B; U1ClosedFilesAreNamedTests; v4 (V4). |
| U2 row: 0 airings back inside the window after 20, 30, 60 min (80, 20, 16 before) | TRUE | u7. |
| U2 row: "handed a different file each time" | FALSE on a library shorter than its window | v1 (V1). |
| U2 row: a try "never counts once an episode has aired after it, and never against a pick that would otherwise be a fallback"; a try that airs becomes a pick; tries left out of report numbers | TRUE | Read scheduler.py:436-437, :533-534, :583, :687-692; test_a_try_that_gets_on_air_is_a_pick_from_then_on; u10. |
| U3 row: no alert while on air; recovery only after an airing; `--once` exits 1 on a stall | TRUE | u2 (exit 0, no alert, while on air); U3StallAlertTests; mutants in mutants.py. |
| U4 row: needs an hour and a new sign of life; probe 0 "stable again" (7 before) | TRUE | u4. |
| U5 row: with `--cut`, starts within a frame or refused | TRUE (0.04 s, one frame at 25 fps) | u9 case 4. |
| U6 row: `..` refused in config paths and catalog files; probe case g refused on the host | TRUE (refused in the container too) | u6 case g. |
| U7 row: the reviewer's extra mutant is caught | TRUE in substance | u5's text no longer applies; the same mutant in mutants.py is killed. |
| U8 row: seven statements corrected | TRUE | Read the T1, T2, T4 rows and the README rows. New over-claims: V5. |
| W14, W15, W16 | TRUE as far as checked | W16: the plan-ahead mutant is killed and test_long_episodes_asked_for_at_once_are_not_planned_far_ahead exists. W14: no other test file changed (`git diff --stat affe0cd HEAD`). W15: by reading, the check runs on the raw file name (scheduler.py:217). |
| Tests of the third round changed: the all-clear timing test (U4) and the never-airing tests (U3) | TRUE | `git diff affe0cd HEAD -- tests/test_review3.py`: those tests, adapted to the new rule and the new three-value tuple. One old assertion (after both picks aired, the count is 0) was removed, not replaced in that test; test_review4 covers the new semantics. No test was weakened to pass unchanged code. |
| Section 9: the first 5 failed picks of a spell are ordinary picks and rest a full window | TRUE | u10 (`5 episodes, 5.0 h scheduled` on the day of failures). |
| Section 9: the never-airing alert comes at the latest one episode length plus the grace period after the trouble starts | TRUE | Read watchdog.py:257, scheduler.py:474-481. |
| Section 9: lost reports plus a fast-asking engine make picks into tries, "Not seen in any test" | TRUE, incomplete | v2: one skipped file is enough, and the aired episode then rests nothing (V2). |
| Section 9: the container gets the user's groups; ACLs and network mounts not tested | TRUE, incomplete | Read run.sh:36. Missing: root (V4). |
| Section 8 O5: the fourth round not independently reviewed | TRUE until this review | This review. |
| Section 8: "Container hardening ... all capabilities dropped" | TRUE for the engine, not for the start-up checks | run.sh:38 vs :75 (V4). |

README.md (lines in the diff)

| Claim | Result | How checked |
|---|---|---|
| With `--cut`, picture and sound must start together within a frame, or prep refuses (:85-86) | TRUE | u9 case 4. |
| Write `file` without `..` (:89) | TRUE (it is enforced) | U6NoDotDotTests; read scheduler.py:217-219. |
| run.sh runs `--durations` inside the engine's container and lists every file the engine may not open, cannot read as media, or whose length is off; warns and starts unless none readable (:96-98) | TRUE for a non-root user; FALSE when root runs run.sh | u3 A and B, u8 (pass4); v4 (V4). The problems are printed on stderr, which run.sh keeps; only stdout of `check --durations` goes to /dev/null (run.sh:47). |
| The engine runs as the user who ran run.sh, with that user's groups (:99) | TRUE | Read run.sh:36-39, :77; v4 part 2. |
| Restart-loop row: alert at a second hang and further ones, at most one an hour; one message after an hour without restart and a new sign of life | TRUE | Read watchdog.py:207-250; u4. |
| Never-airing row: alert once the episode on air has ended and 5 more were asked for; hourly; says when an episode airs again; no restart | TRUE | u2; T2NothingOnAirTests; U3StallAlertTests. |
| Never-airing row: "Episodes handed out during such a spell are tries: they rest nothing, so the window survives it" | TRUE for a library longer than its window, with the first 5 failed picks resting as AUDIT section 9 says | u7, u10. On a small library the same spell can keep good files off the air: V1 (not a claim about the window, but the row says nothing of it). |
| Missing or closed file row: `check` reports how many and `check --durations` names each one | TRUE for a non-root user | U1ClosedFilesAreNamedTests; V4 for root. |

## 5. WHAT I RAN

All from .. Docker runs strictly one at a time. Batch logs were kept in
docs/reviews/pass5/scratch/logs/ while working (scratch removed at the end).

| Command | Exit | Result |
|---|---|---|
| `git diff affe0cd HEAD` (code, tests, docs, mutants.py), `git diff --stat 043b966 9867a29` | 0 | Read in full; scripts/dev/live_run.sh did not change since affe0cd. |
| `git archive affe0cd playout \| tar -x -C docs/reviews/pass5/scratch/old` | 0 | affe0cd's code for the side-by-side probes. |
| `python3 docs/reviews/pass5/probes/v1_fallback_stuck_on_a_bad_file.py .` and `... docs/reviews/pass5/scratch/old` | 0, 0 | V1: HEAD stuck on one file (cases B, D seed 4, E); affe0cd airs the good files. |
| `python3 docs/reviews/pass5/probes/v2_lost_reports_become_tries.py .` and `... docs/reviews/pass5/scratch/old` | 0, 0 | V2: 3 aired picks recorded as tries, 2 real repeats (34.0 h) at HEAD; 0 and 0 at affe0cd. |
| `python3 -m unittest discover -s tests` | 0 | `Ran 207 tests in 12.358s OK`. |
| `python3 docs/reviews/pass4/probes/u7_failed_picks_spend_the_window.py` | 0 | 0 airings back inside 96 h for 0 to 60 min of failures. |
| `python3 docs/reviews/pass4/probes/u10_report_during_stall.py` | 0 | Normal day clean; day of failures `5 episodes ... 8638 picked with no on-air report, 0 repeats`. |
| `python3 docs/reviews/pass4/probes/u4_slow_loop_mixed_lengths.py` | 0 | `'stable again' sent 0 times` in both cases. |
| `python3 docs/reviews/pass4/probes/u5_extra_mutants.py` | 0 | 4 CAUGHT, 1 NOT APPLIED (its target text changed). It makes and removes temporary copies under docs/reviews/pass4/scratch/. |
| `python3 docs/reviews/pass4/probes/u1_latest_starts_equiv.py` | 0 | `answers that differ: 0`; 0.33 s and 0.31 s per pick on 300,000 rows. |
| `python3 scripts/dev/fuzz.py` | 0 | `600 runs of 400 steps, runs with a problem: 0` (46 s). |
| `bash docs/reviews/pass4/probes/u3_group_readable_library.sh` | 0 | Case A and B: all 8 playable in the container, 4 distinct aired in 60 s, 0 skipped, 0 repeats. |
| `bash docs/reviews/pass4/probes/u2_stall_alert_while_on_air.sh` | 0 | No stall alert while g2 is on air; `watchdog --once: exit 0`. |
| `bash docs/reviews/pass4/probes/u9_prep_start_shapes.sh` | 0 | Cases 1, 2 refused; 3 accepted, offset kept; 4 (`--cut`) refused. |
| `bash docs/reviews/pass4/probes/u6_link_walker_shapes.sh` | 0 | a to f2 as before; g refused on host and in container for `..`. |
| simulate comparison: `python3 <tree>/playout/scheduler.py --config demo/config.yaml simulate --days 60 --seed 7 \| md5sum` for HEAD and affe0cd | 0, 0 | Identical (75a7b27b...). |
| `python3 docs/reviews/pass5/probes/v3_try_rule_mutants.py` | 0 | 4 SURVIVED, 1 CAUGHT (V3). |
| `bash docs/reviews/pass5/probes/v4_root_check_vs_engine_caps.sh` | 0 | V4 premise reproduced; 303 groups accepted by `--group-add`. A first version mounted the file at /lib, which hid the image's own /lib (`exec /usr/bin/python3: no such file`); fixed to /media2 and re-run. |
| `python3 scripts/dev/mutants.py --list` | 0 | `mutants: 210 not applicable: 0`. |
| `python3 scripts/dev/mutants.py --only tries`, `--only "a try"`, `--only plan-ahead`, `--only "discarded by a restart"` | 0 each | 9, 3, 1, 1 killed; 0 survived. |
| `bash docs/reviews/pass5/probes/v5_unit_tests_py310_offline.sh` (python:3.10-slim, `--network none`, repo copied inside, host PyYAML) | 0 | `Python 3.10.22`, `Ran 207 tests ... OK (skipped=25)`. |
| `bash scripts/dev/live_run.sh` | 0 | `LIVE RUN: ALL PASS`, 52 PASS lines, 0 FAIL (11:23 to 11:30); its stall step shows the new wording and "going on air again". |
| `git status --short`; `docker ps -a` filtered to playout names | 0 | No modified tracked file; nothing new outside docs/reviews/ (ignored) and demo/; no playout container left. |

## 6. WHAT I DID NOT CHECK

- Rootless Docker and userns-remap: not available here. By reading: in both, `--user uid:gid` maps the container's
  user to a sub-uid that cannot open the host user's own files unless they are world-readable (true before this
  round too, and the in-container check would show it). Extra gids given by `--group-add` map to sub-gids and
  grant nothing. UNCERTAIN: a gid above the user namespace's mapped range (directory-service gids such as
  1965800513 are common on domain-joined machines) may make `docker run` fail outright, which would make run.sh
  refuse a station it started before this round. On this machine (rootful Docker) a gid of 2000000000 works.
- The whole of run.sh as root (V4 is shown at the step that differs, with the real code and image).
- An engine that crashes on a damaged file in a loop: by reading, each restart turns the run's ordinary picks
  into dropped picks (which still rest a full window) and empties the run, so every restart would spend 5 more
  episodes. Not run.
- A clock step backward under 300 s during a run of lost reports (it shortens the average gap; by reading it can
  only add to V2).
- run_demo.sh, resilience.sh, audit_probe.sh, soak.sh, all_checks.sh, the engine-image unit tests, the full
  mutation run (about 50 minutes), test_py310.sh with the network.
- Anything against YouTube, real masters, multi-day runs, other hosts.

## 7. LEGEND

- affe0cd / 9867a29: the commit the fourth review read / the commit read here.
- Count rule (rule 6, recent floor): an episode may not return until as many picks as fit in the window have
  been made since it last aired, at most half the library.
- Damaged file: a library file that can be opened but not decoded as media; the engine skips it and asks again
  10 s later.
- Fallback pick: when no episode has rested a full window (a library shorter than its window), the scheduler
  airs the one that has rested longest. This choice is deterministic.
- Lost on-air report: the engine played an episode but `scheduler.py aired` did not record it.
- Mutant: a copy of the code with one deliberate defect; CAUGHT means a test failed on it, SURVIVED that none did.
- Pending run: picks and tries made since the last on-air report (History.pending_run).
- Re-judge: since this round, a non-normal pick is made again with tries left out (`settled`).
- READ / REPRODUCED: found by reading the code only / shown by running the named command.
- Rootless Docker / userns-remap: Docker set up so that container users map to unprivileged sub-ids on the host.
- Standby clip: media/standby.mp4, which airs while no episode is ready.
- Try: a pick recorded while the engine plays nothing (5 or more unaired picks in a row, close together). It rests
  nothing once an episode has aired after it, and becomes an ordinary pick if it airs.
- `--cap-drop ALL`: the container's processes, root included, get no special rights, such as reading files whose
  mode forbids it.
