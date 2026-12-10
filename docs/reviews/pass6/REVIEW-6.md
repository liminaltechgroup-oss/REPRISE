# Playout 0.3 - sixth independent review (a short read of the fifth round of fixes)

- Work order: WO-26-12-09-reprise-cold-review-6. Reviewer: Claude Code, Opus 5.5 (claude-opus-5-5), on the review machine.
- Reviewed: commit 58c0c10 (main, HEAD), the changes since 9867a29 (code d5e18d8, documents 930f490 and
  58c0c10), 2026-12-09, 15:58 to 16:25 EST. No tracked file was changed.
- Scope as ordered: V1 first, then the W17 test change, V2 to V4 one check each, the documents, a verdict.
- My probes are in docs/reviews/pass6/probes/ and run from the repo root.
  The Python probes take a code tree as argument: `.` for HEAD, or a tree of an older commit made with
  `mkdir -p docs/reviews/pass6/scratch/r4 && git archive 9867a29 playout | tar -x -C docs/reviews/pass6/scratch/r4`
  (and `affe0cd` into `docs/reviews/pass6/scratch/r3`). The shell probe needs the image "playout" and a built
  demo/ (bash scripts/dev/make_demo.sh) and uses no container name.

## 1. VERDICT

SHIP AFTER

Correct the statements in X4 first (documents only); X1 to X3 may ship as stated limits. The fifth round fixed
what it was asked to fix: V1 for every case the fifth reviewer reported (its probe now airs the good files in
all cases, 12 of 12 where 12 fit), V2 (0 aired picks recorded as tries in 20 runs), V4 (run.sh's own check
lines, run as root, now name the file the engine cannot open), and V3 (the mutants are real and caught). The
W17 test change is correct: the old assertion could only hold by never offering an episode inside its window
while nothing plays, which is V1 itself. There is no CRITICAL, HIGH or MEDIUM finding. But the new rule does not
do everything the README and the audit now promise. (X1) When nearly the whole library is damaged (playable
files at most about one sixth of the count rule, so over about 90 percent damaged), the count rule keeps every
playable file out of reach for the whole spell: 1 aired in 72 h with 1 good file of 12, where affe0cd aired it
every hour. (X2) After a spell of an hour or more in which nothing plays, ties in planned start make the
fallback hand out one file every 10 s, and because the real engine fetches the next episode as it reports the
current one (9 of 42 times in the demo history the fetch came first), the first two episodes back on air can
be the same episode, back to back. So the audit's "one, never more" early airing and the README's "the rest of
the library in turn, so damaged files cannot keep playable ones off the air" are false. All three need a rare
trigger and come after the never-airing alert has fired; none touches a healthy station. I would send this to a
stranger once the four statements in X4 say what the code does. Fixing X2 is small (order tries by when they
were made, and treat the newest pick of any kind as "the episode that just aired"), but it is scheduling code
again: if it is done, re-run probes x1 and x2 and the earlier ones, and a full new round is not needed.

## 2. EARLIER FINDINGS

| ID | Status | Evidence |
|---|---|---|
| V1 | FIXED for every reported case; a narrower case remains (X1), and the new fallback brings X2 | `python3 docs/reviews/pass5/probes/v1_fallback_stuck_on_a_bad_file.py .`: case A (5 good of 12) 12 aired in 6 h in all four seeds, 12 files in the last 50 picks; case B (1 good of 10) `72 picks, 12 aired (1 distinct), standby 0.17 h`; case D 12 aired in all 8 runs; case E `12 good + 6 new damaged ... 20 picks, 12 aired, standby 0.02 h` (was 0 aired), `30 good + 6 new damaged, 60 min ... 6 aired` (the most that fit in 6 h; affe0cd also 6); control C unchanged (6 aired, 50 files in the last 50). On 9867a29 the same cases were stuck (fifth review). By reading: `_rested_despite_tries` only runs when pick_next finds nothing rested with tries counted, only offers episodes rested by real airings and outside the count rule, so it can never air an episode early; with no tries in history it returns None (settled equals the with-tries view), so ordinary stations are unchanged. A pick that aired is never counted as an offer (pending is "after the newest aired row"). A restart in mid-spell turns the ordinary picks into dropped picks, which leave the offer count but still rest a full window, so no file is re-offered early. Clock steps: offers and the pending run go by sequence number, not time. A dead disk (no file readable) never reaches this code: `next` fails in present_episodes, no pick is recorded, the engine retries every 10 s and the watchdog's picks_blocked check alerts (unchanged code, scheduler.py:860-880). Remaining: X1, X2. |
| V2 | FIXED | `python3 docs/reviews/pass5/probes/v2_lost_reports_become_tries.py .`: `picks recorded as tries during the 12 h of lost reports that really aired: 0; real airings back inside 96 h: 0 in 0 seeds` (9867a29: 3 and 2). Uneven spacing: by reading (scheduler.py:466-473), one gap of three quarters of the shortest of the last 5 episodes ends the run, and it stays in the last 5 gaps for 5 more picks, so each such gap makes up to 6 picks ordinary (each rests a full window). A stalled engine asks every 10 s (retry_delay=10 in playout.liq) and a watchdog or Docker restart takes seconds to a minute, against 15 minutes or more for real episodes, so a stall cannot plausibly produce such gaps. The cost of the fix is the case section 10 states (reports lost, then 5 failures in a row). |
| V3 | FIXED | `python3 docs/reviews/pass6/probes/v3_rerun_copy.py` (the fifth reviewer's v3 probe, scratch moved to pass6): `CAUGHT TRY_SPACING 0.95`, `CAUGHT TRIES_AFTER_PICKS 2`; the other three `NOT APPLIED` (their code is gone). Their counterparts against the new code are in mutants.py; I ran `--only "second look"` (4 killed) and `--only "a fallback after a spell"` (1 killed). Read all 11 new mutants: each is a plausible wrong edit (any for all, the old average, max for min, 0.95, 2, dropping the second look, dropping the count rule from it, no cap, cap 0, one fixed episode) and each targets a line the fix relies on. Gaps that remain: X3. |
| V4 | FIXED | `bash docs/reviews/pass6/probes/x4_run_sh_rights_as_root.sh` takes the RIGHTS lines and inside() verbatim from scripts/run.sh and runs them with `id` answering as root: `RIGHTS as root: --user 0:0 --cap-drop ALL --security-opt no-new-privileges --group-add 0`; on a station with one file `-rw-r----- 12345:12345`: `inside check: ok: 7 playable episodes ... 1 enabled episodes have no file`, `inside check --durations exit 2 ; 1 line(s) name demo-episode-3: ... this user may not open it`, and the engine's flags give `PermissionError`. As this user the same file is named too. The fifth reviewer's v4 probe (re-run as `docs/reviews/pass6/probes/v4_rerun_copy.sh`) gives the same result as before, but it writes the flags out by hand and does not read run.sh, so it cannot show the fix; mine does. RIGHTS changes nothing else: docker create gets the same five settings as before in another order, and inside() as a normal user gains only `--cap-drop ALL` and no-new-privileges, which take nothing from a non-root process that reads files. One side effect, correct but worth a README line: root on a station whose state/ folder belongs to the user is now refused (`case B ... history database /station/state/history.db cannot be written`), where before the check passed and the engine then could not write its history. |
| V5 | FIXED for its three statements; new over-claims in X4 | The U2 row of section 5 now describes V1 and no longer says "a different file each time"; README run.sh line says the check runs with the engine's rights also for root (true, V4 above); section 10 states the V2 consequence. |
| W17 | CORRECT CHANGE | Old (9867a29): after 60 minutes of failed picks on 200 one-hour episodes and a 96 h window, no episode may come back inside its window and no pick may be a fallback. New: 0 for 20 minutes, at most 1 of each for 60 minutes. The old assertion held only because 9867a29 never offered an episode inside its window while any episode rested by real airings existed, whatever had happened to it in the spell: exactly the rule that hands one damaged file out for good when the rested episodes are the damaged ones (V1). A scheduler sees the same history for "the disk is dead" and "the rested files are damaged, the others are fine" until it offers one of the others; when it does, and the disk has come back, that episode airs early. So no design can keep the old promise for spells of any length and also fix V1; a larger RETRIES_PER_EPISODE only moves the point (3 would pass the old 60-minute assertion: X3), at the price of more standby per damaged file. The closest to both: keep offering rested episodes between offers of in-window ones (alternate), which halves the chance that the first episode back is early, but cannot make it zero. The new assertion keeps the 20-minute case at 0, and RETRIES_PER_EPISODE 1 or 0 fails it. What the changed test does not see is the engine's prefetch, under which its "one, never more" comment is false (X2); that is a gap in the model, not a weakened assertion. `python3 docs/reviews/pass4/probes/u7_failed_picks_spend_the_window.py` on HEAD: 0 airings back inside 96 h after 0 to 60 minutes, 1 fallback pick at 60 minutes. |

## 3. NEW FINDINGS

No CRITICAL, HIGH or MEDIUM finding. 4 LOW (X1 to X4).

| ID | Severity | File and line | What is wrong | Evidence | Suggested fix | Origin |
|---|---|---|---|---|---|---|
| X1 | LOW | playout/scheduler.py:723-731 (floor from recent_picks, which counts the first 5 failed picks of a spell), :316 (fallback candidates leave floor ids out), :696 (the second look leaves them out too), :521-525 | During a spell, the count rule's floor is the newest F ordinary picks: the first 5 failed picks of the spell and the episodes that aired before them. Tries never move it. If every playable file is among those, nothing offers it again: the fallback and the second look both skip floor ids, and the stream stays on the standby clip for as long as the spell lasts. This needs the playable files to be at most about F/6 (one good airing per 5 failed ordinary picks), and F is at most half the library, so over about 90 percent of the library damaged. At affe0cd every failed pick was ordinary, the floor rolled on, and the good files aired. The README's "so damaged files cannot keep playable ones off the air" is false here. The watchdog's never-airing alert fires. | REPRODUCED `python3 docs/reviews/pass6/probes/x1_good_file_held_by_the_count_rule.py .`: `12 x 60 min, 1 good, window 24 h, floor 6, seed 1: in 12 h 3961 picks, 1 aired, longest time with nothing on air 10.97 h; good files among the last 100 picks: 0` (seeds 2 and 3 the same); `24 x 60 min, 2 good, window 24 h, floor 12, seed 1: in 12 h 4320 picks, 0 aired`; `40 x 60 min, 3 good, window 48 h, floor 20: ... 3 aired, longest 8.88 h`; with 4 good of 40 and 2 good of 12: 12 aired. 72 h for 1 good of 12: `25561 picks, 1 aired, longest time with nothing on air 70.97 h`. Same probe on affe0cd (`docs/reviews/pass6/scratch/r3`): 12 aired in every case, longest 0.06 h; on 9867a29: stuck in every case (V1). | When the second look finds nothing fresh, let the fallback take floor ids too, oldest first, once every episode outside the floor has had its offers in this spell; or build the floor from picks that aired or may have (leave out ordinary picks followed by a try). Add a test with 1 good file of 12. Or state it in section 10. | INTRODUCED by the fourth round's tries (U2); not removed by the V1 fix, whose claim now covers it. |
| X2 | LOW | playout/scheduler.py:720-722 and :736 (a try is recorded with the planned start), :443 (latest_starts uses that planned start for an unaired row), :317 (fallback key: last start, then id), :306 and :521-528 (the episode that just aired is taken from ordinary picks only); liquidsoap/playout.liq:62, :79 | The first 5 failed picks of a spell are ordinary picks planned back to back, so the planned end moves up to 5 episode lengths ahead, and each later try is planned at min(that end, now + 4 h), which is that end once the spell is an hour old (at once for half-hour episodes). Tries count at their planned start, so once every candidate has been tried in that phase they all tie and pick_next's fallback hands out the lowest id every 10 s until the clock passes that end: not "the library in turn". When the files play again, the real engine fetches the next episode at the moment it reports the one going on air (request.dynamic prefetch; on_track synchronous=false). The first pick back is still a try, and a try is not "the episode that just aired", so the fetch made before the report is the same file: the same episode airs twice in a row. Outside the tie phase the same race gives two early airings instead of one. The audit (W17 row, section 10) and the changed test say "one, never more". | REPRODUCED `python3 docs/reviews/pass6/probes/x2_same_episode_twice_after_a_long_spell.py .`: `200 x 60 min, window 96 h, spell 80 min: last 60 picks of the spell name 45 file(s); first two picks after it: e001, e001 (SAME EPISODE TWICE IN A ROW)`, at 120 and 180 min `name 1 file(s) ... e001, e001`; `300 x 60 min, window 168 h, spell 120 min: ... 1 file(s) ... e004, e004`; spells of 40 and 60 min `different`. On 9867a29 (`docs/reviews/pass6/scratch/r4`): different in all 10 cases, 43 to 50 files in the last 60 picks. `python3 docs/reviews/pass6/probes/x2_early_airings_after_a_spell.py .` (spells 0 to 120 min every 2 min): report first `most early airings after one spell 1`; next pick made before the report `most early airings after one spell 2; shortest gap 1.0 h` (window 96 h and 150 h alike); 9867a29: 0 and 0. The race is real: `python3 docs/reviews/pass6/probes/x_prefetch_order_in_real_history.py demo/state/history.db` on the demo history of a real engine run (Liquidsoap 2.4.6): `next pick after the report 33, before the report 9`. | Record and order tries by when they were picked (picked_at) rather than their planned start, and take "the episode that just aired" from the newest pick of any kind, so the fallback rotates and never repeats the pick just handed out. Add a test that models the prefetch (two picks before the first report) after a long spell. Or state both in section 10 and the README. | INTRODUCED by the V1 fix (9867a29 never reached the with-tries fallback while rested episodes existed). |
| X3 | LOW | tests/test_review5.py (V1 tests); scripts/dev/mutants.py | Three plausible wrong changes to the second look pass all 216 tests. RETRIES_PER_EPISODE 3: the "twice at most" test stops after 190 picks, before any third round could start, so the cap the README and audit state is not pinned. The second look also replacing topic-relaxed picks (weights and topics then ignored whenever any episode was tried). Offers counted by id only (a file renamed in mid-spell starts again at 0 offers). | REPRODUCED `python3 docs/reviews/pass6/probes/x3_more_second_look_mutants.py`: `SURVIVED three offers per rested episode instead of two: Ran 216 tests ... OK`, `SURVIVED the second look also replaces topic-relaxed picks`, `SURVIVED the second look counts offers by id only`; `CAUGHT the second look ignores which episode was tried longest ago`. | Run the "twice at most" test long enough for a third round (210 or more picks) and count; a test that a topic-relaxed pick during a spell keeps its topic rule; a test that renames a file in mid-spell. Add the three mutants. | INTRODUCED (new code, incomplete tests). |
| X4 | LOW | README.md:168 (never-airing row); docs/AUDIT-0.3.md:165 (V1 row), :175 (W17 row), :224 (container hardening), :263-268 (section 10, spell entry) | Statements that claim more than the code does, a fifth time. (a) README: "then the rest of the library in turn, so damaged files cannot keep playable ones off the air": false (X1, X2). (b) AUDIT section 10 and W17: "the first episode back on air may be one inside its window: one, never more (VERIFIED by a sweep ...)": false with the real engine's prefetch, and the second can be the same episode (X2); and the sweep is scripts/dev/step52.sh, which .gitignore excludes (`scripts/dev/step*.sh`), so it is not "in this repo" as the VERIFIED tag defines. (c) AUDIT V1 row: "after that the first answer stands, which takes the whole library in turn and so reaches the files that play": false (X1, X2); "Probe: 12 aired in 6 hours in every case": one case aired 6 (the most that fit, as affe0cd). (d) AUDIT section 9: "since V4 for the start-up checks too: all capabilities dropped, no new privileges, a process limit": the start-up checks have no process limit (run.sh:41 vs :78). | Sections 2 and 4 of this review; my probes x1, x2. | Correct each, state X1 and X2 (and X3's untested cap) in section 10, put the sweep in the repo or tag it INFERRED. | INTRODUCED (this round's documents). |

Checked and found sound (no finding): the second look cannot air an episode early (it offers only episodes rested by
real airings, outside the count rule). With no tries in history it never changes a pick. It returns REASON_NORMAL
with pool size = rested count, so the daily report counts these picks as normal ones; that is right, since they are
rested. pending_counts and retrying count by sequence, not time, so a clock step does not change who has had its
offers. drop_unaired leaves tries alone and turns the ordinary picks of a spell into dropped picks, which leave the
offer count but still rest a full window. History has no pruning (no DELETE in scheduler.py). Bumpers do not go
through the scheduler, and the engine's 10 s retry runs while a bumper plays, so they do not change the gaps the
try rule sees. Two engines on one history are not a supported set-up (run.sh names one container per station); not
examined further. simulate does not reach the second look (it calls pick_next directly), as before.

## 4. CLAIMS CHECKED

docs/AUDIT-0.3.md

| Claim | Result | How checked |
|---|---|---|
| Evidence measured on d5e18d8; "the commit after it changes documents only" (:3-4) | TRUE in substance | `git diff --stat d5e18d8 HEAD`: .gitignore, README.md, docs/AUDIT-0.3.md, docs/BUILD-PLAN.md. There are two commits after it (930f490, 58c0c10), not one; neither touches code. |
| Verdict: five reviews found 15, 7, 10, 8, 5; HIGH 3, 1, 1, 0, 0; the fifth said "ship after", fix two MEDIUM and three statements, re-run its two scripts, no full new round needed (:5-10) | TRUE | docs/reviews/pass5/REVIEW-5.md sections 1 and 3, earlier reviews' counts as recorded in the fifth review. |
| "All five findings are fixed, each with a test, and its scripts were re-run" (:10-11) | TRUE for the reported cases | Section 2 above; the re-run is in scripts/dev/step52.out. Not all of what the V1 row claims (X1, X2). V4's test is a test of the script's text. |
| "the fifth round of fixes has been read by nobody but its author"; "the fix for its main finding (V1) is new scheduling code" (:12-13) | TRUE at the time written | This review is the first read. |
| Unit tests 216 of 216 | TRUE | `python3 -m unittest discover -s tests`: `Ran 216 tests in 12.693s OK`. |
| Unit tests in the engine image 216 of 216; Python 3.10 210 pass, 6 skipped | COULD NOT CHECK | all_checks.sh and test_py310.sh not in my list (the latter needs the network). 210 + 6 = 216 is consistent. |
| Fuzz 600 runs, 0 with a problem | TRUE | `fuzz: 600 runs of 400 steps, runs with a problem: 0`. It does not look for X1 or X2. |
| Mutation check: 219 defects, 219 caught | PARTLY CHECKED | `mutants.py --list`: `mutants: 219 not applicable: 0` (210 - 2 removed + 11 added). Ran `--only "second look"` (4 killed), `--only "a fallback after a spell"` (1 killed) and `--only "longest episode"` (1 killed). Full run not repeated. Three more plausible mutants survive (X3). |
| Demo, resilience, probes, soak rows | COULD NOT CHECK | Not run in this short read. |
| Live run 52 of 52 | TRUE | `bash scripts/dev/live_run.sh`: `LIVE RUN: ALL PASS`, 52 PASS lines, 0 FAIL. |
| Earlier versions: 9867a29 had 207 tests and 210 mutants | TRUE | Fifth review section 4. |
| Section 5 U2 row: proof "0 airings came back inside the window after spells of 20, 30 and 60 minutes" | TRUE on HEAD too | `python3 docs/reviews/pass4/probes/u7_failed_picks_spend_the_window.py`: 0 at 0 to 60 min (1 fallback pick at 60 min, which was not early). The new parenthesis on V1 is accurate. |
| Section 6 heading, verdict "SHIP AFTER", no CRITICAL or HIGH, V1 and V2 introduced by the U2 fix, U3 to U7 fixed | TRUE | docs/reviews/pass5/REVIEW-5.md. |
| V1 row, what was wrong (0 aired in 6 h; 12 before the fourth round) | TRUE | REVIEW-5 V1 evidence. |
| V1 row, "after that the first answer stands, which takes the whole library in turn and so reaches the files that play" | FALSE | X1 (the count rule keeps playable files out), X2 (ties: one file every 10 s). |
| V1 row, "Probe: 12 aired in 6 hours in every case, as before the fourth round; control case unchanged. Mutants: 5." | FALSE in one detail; rest TRUE | v1 probe re-run: 12 in every 30-minute case; `30 good + 6 new damaged, 60 min: ... 6 aired` (the most that fit; affe0cd 6). Control unchanged. 5 V1 mutants in mutants.py (second look x4, re-judge x1). |
| V4 row: one list of settings for the checks and the engine; "Probe: its two cases differ by exactly these settings"; not run as root end to end | TRUE | Read run.sh:38-43, :77-81; x4 probe runs run.sh's own lines as root. The cited probe does not read run.sh. |
| V2 row: each of the last 5 gaps must be short; probe 0 and 0 in 20 runs; mutants 3 | TRUE | Read scheduler.py:466-473; v2 probe re-run; mutants.py has 3 (true, any, average). |
| V3 row: two of the reviewer's defects that still apply are caught, the other three target code that no longer exists, counterparts in mutants.py are caught | TRUE | v3 probe re-run (copy); counterparts run with `--only` ("second look", "a fallback after a spell", "longest episode": 6 killed). |
| V5 row: corrected in the U2 row, the README and section 10 | TRUE | Read; but new over-claims (X4). |
| W17: up to every rested episode failing twice (about 33 minutes) nothing is spent | TRUE | 5 + 99 x 2 = 203 picks at 10 s = 33.8 min; the test's 20-minute case asserts 0; u7 shows 0 early at 30 min. |
| W17: "beyond it, at most one episode comes back early"; "A sweep over spells of 100 to 3000 failed picks, 8 runs each, shows 0 or 1" | FALSE as a property; TRUE as a record of that sweep | The sweep (scripts/dev/step52.sh, git-ignored) models no prefetch. x2 probes: 2 early airings, or the same episode twice in a row, when the next pick is fetched before the report, as the real engine does 9 times in 42. |
| W18: 4 of 12 new mutants first survived, fixed before commit | COULD NOT CHECK | Happened before the commit; the 11 mutants now in the list are caught where I ran them. |
| Section 9 O5: the fifth round not independently reviewed | TRUE until this review | |
| Section 9 container hardening: "since V4 for the start-up checks too: all capabilities dropped, no new privileges, a process limit" | FALSE in one detail | inside() has the RIGHTS array but no `--pids-limit` (run.sh:41 vs :78). Harmless; the claim is not. |
| Section 10: a pick becomes a try only when each of the last 5 requests came sooner than three quarters of the shortest; lost reports then 5 failures in a row make an aired episode a try; the reviewer's script shows 0 in 20 runs | TRUE (the middle part INFERRED, as tagged) | Read scheduler.py:466-473; v2 probe. |
| Section 10: rested episodes offered first, least-offered first, each twice at most, then the whole library in turn | FALSE in part | Twice at most: TRUE by reading (offers < RETRIES_PER_EPISODE), not pinned by a test (X3). "The whole library in turn": X1, X2. |
| Section 10: a damaged episode costs up to two requests (about 10 s each) before a playable one is reached | TRUE per spell | Read; v1 probe case E standby 0.02 h in 6 h. |
| Section 10: "the first episode back on air may be one inside its window: one, never more (VERIFIED by a sweep ...)" | FALSE | X2. |
| Section 10: weights and topic gaps not consulted for episodes offered this way | TRUE | Read scheduler.py:705. |
| Section 10: when root starts run.sh the start-up checks drop root's rights; checked by a test of the script's text; run.sh as a whole not run as root | TRUE | test_run_sh_gives_the_engine_the_groups_of_the_user_and_shows_its_view; x4. |

README.md (lines in the diff)

| Claim | Result | How checked |
|---|---|---|
| "That check runs with exactly the engine's rights, also when root starts `run.sh`." (:99) | TRUE | x4: the same RIGHTS array for both; as root the check names the file the engine cannot open. (The process limit differs; it has no bearing on what can be read.) |
| Never-airing row: "Episodes handed out during such a spell are tries: they rest nothing." | TRUE with section 10's caveat | The first 5 failed picks of a spell are ordinary picks (section 10 says so; the README row does not). |
| Never-airing row: "Rested episodes are offered first, each twice at most, then the rest of the library in turn, so damaged files cannot keep playable ones off the air." | FALSE | X1 (1 aired in 72 h with 1 good file of 12), X2 (one file every 10 s after an hour). |
| Never-airing row: "After a spell so long that every rested episode failed twice, the first episode back on air may be one inside its window." | TRUE, incomplete | The second may be too, and may be the same episode (X2). |

## 5. WHAT I RAN

All from ., one at a time; Docker strictly one at a time. Batch logs were kept
in docs/reviews/pass6/scratch/logs/ while working (scratch removed at the end).

| Command | Exit | Result |
|---|---|---|
| `git status --short`, `git log --oneline -6`, `git diff --stat 9867a29 HEAD`, `git diff 9867a29 HEAD -- playout scripts tests README.md .gitignore docs/BUILD-PLAN.md`, `git show 9867a29:tests/test_review4.py`, `git diff --stat d5e18d8 HEAD` | 0 | Read in full, then scheduler.py:290-740, :969-1010, run.sh, playout.liq, AUDIT sections 1, 5 (U2), 6, 9, 10. |
| `git archive 9867a29 playout \| tar -x -C docs/reviews/pass6/scratch/r4`; same for affe0cd into r3 | 0 | Older code for side-by-side probes. |
| `python3 docs/reviews/pass5/probes/v1_fallback_stuck_on_a_bad_file.py .` | 0 | Every case airs the good files (section 2, V1). |
| `python3 docs/reviews/pass6/probes/x1_good_file_held_by_the_count_rule.py .`, `... docs/reviews/pass6/scratch/r4`, `... docs/reviews/pass6/scratch/r3` | 0, 0, 0 | X1: HEAD stuck with 1 of 12, 2 of 24, 3 of 40 good; 9867a29 stuck in all; affe0cd airs 12 in all. |
| the x1 probe's run() for 1 good of 12 over 72 h (inline `python3 -c`) | 0 | `25561 picks, 1 aired, longest time with nothing on air 70.97 h`. |
| `python3 docs/reviews/pass6/probes/x_prefetch_order_in_real_history.py demo/state/history.db` | 0 | `next pick after the report 33, before the report 9`. |
| `docker run --rm --entrypoint liquidsoap playout --version` | 0 | `Liquidsoap 2.4.6`. |
| `python3 docs/reviews/pass6/probes/x2_early_airings_after_a_spell.py .` and `... docs/reviews/pass6/scratch/r4` | 0, 0 | HEAD: most early 1 (report first), 2 with the fetch first, shortest gap 1.0 h; 9867a29: 0, 0. |
| `python3 docs/reviews/pass6/scratch/dbg_x2.py 78 78 96` (scratch, removed) | 0 | Found the tie: `e001` handed out in a row, P1 = P2 = `e001`. |
| `python3 docs/reviews/pass6/probes/x2_same_episode_twice_after_a_long_spell.py .` and `... docs/reviews/pass6/scratch/r4` | 0, 0 | HEAD: same episode twice in 5 of 10 cases (spells 80 min and longer); 9867a29: 0 of 10. |
| `python3 docs/reviews/pass5/probes/v2_lost_reports_become_tries.py .` | 0 | 0 and 0 in 20 seeds. |
| `python3 docs/reviews/pass6/probes/v3_rerun_copy.py` (the fifth reviewer's v3 probe, scratch moved into pass6) | 0 | 2 CAUGHT, 3 NOT APPLIED. |
| `bash docs/reviews/pass6/probes/v4_rerun_copy.sh` (the fifth reviewer's v4 probe, scratch moved into pass6) | 0 | Same as before (hand-written flags); 303 groups accepted. |
| `bash docs/reviews/pass6/probes/x4_run_sh_rights_as_root.sh` | 0 | V4 fixed with run.sh's own lines, as root and as this user. Two earlier runs had probe errors (no standby clip in the test station; a root-owned history left between cases); fixed and re-run. |
| `python3 -m unittest discover -s tests` | 0 | `Ran 216 tests in 12.693s OK`. |
| `python3 scripts/dev/mutants.py --list` | 0 | `mutants: 219 not applicable: 0`. |
| `python3 scripts/dev/mutants.py --only "second look"`, `--only "a fallback after a spell"` | 0, 0 | 4 and 1 killed, 0 survived. |
| `python3 docs/reviews/pass6/probes/x3_more_second_look_mutants.py` | 0 | 3 SURVIVED, 1 CAUGHT (X3). |
| `python3 scripts/dev/fuzz.py` | 0 | `600 runs of 400 steps, runs with a problem: 0`. |
| `python3 docs/reviews/pass4/probes/u7_failed_picks_spend_the_window.py` | 0 | 0 airings back inside 96 h for 0 to 60 min; 1 fallback pick at 60 min. |
| `bash scripts/dev/live_run.sh` | 0 | `LIVE RUN: ALL PASS`, 52 PASS lines, 0 FAIL (16:13 to 16:22). |
| `python3 scripts/dev/mutants.py --only "longest episode"` | 0 | 1 killed (the counterpart of the fifth reviewer's "retrying judged against the longest episode"). |
| `rm -rf docs/reviews/pass6/scratch`; `git status --short`; `docker ps -a` filtered to playout names | 0 | No modified tracked file; untracked only scripts/dev/pickup002.sh, scope6.sh, seat002.sh (there when I started) and scripts/dev/ph002_w17.sh (appeared during this review; not written by me); docs/reviews/ is ignored; no playout container left. |

## 6. WHAT I DID NOT CHECK

- run.sh as a whole as root (sudo): the x4 probe runs its RIGHTS and inside() lines verbatim with `id` answering as
  root, which is what changes; the engine start itself was not run as root.
- The exact moment liquidsoap's request.dynamic fetches relative to on_track: shown from the result in a real
  history (9 of 42), not from the source. The rate on a real station with long episodes may differ.
- X1 and X2 under an engine restart in mid-spell, two engines, or a clock step during the tie phase (by reading,
  a restart turns the 5 ordinary picks into dropped picks, which moves the floor and the planned end; not run).
- Mixed episode lengths for X2 (with half-hour episodes, by reading, the tie starts with the first try).
- run_demo.sh, resilience.sh, audit_probe.sh, soak.sh, all_checks.sh, the engine-image unit tests, test_py310.sh,
  the full mutation run.
- Rootless Docker and userns-remap (not available here).
- Anything against YouTube, real masters, multi-day runs, other hosts.

## 7. LEGEND

- 9867a29 / affe0cd: the commit the fifth review read / the commit the fourth review read (before tries existed).
  58c0c10: HEAD, read here.
- Count rule (floor, rule 6): the newest F ordinary picks may not return, F = the window divided by the median
  episode length, at most half the library. Tries are not counted in it; the first 5 failed picks of a spell are.
- Damaged file: a library file that can be opened but not played; the engine skips it and asks again 10 s later.
- Fallback pick: when nothing has rested a full window, pick_next takes the episode with the oldest last start,
  then the lowest id, leaving out the count rule's episodes and the one that just aired.
- Offer: a pick of an episode since the last on-air report (History.pending_counts).
- Prefetch: the engine asks for the next episode while it starts the current one; the on-air report runs in the
  background at the same moment.
- READ / REPRODUCED: found by reading the code only / shown by running the named command.
- Rested by real airings: rested when tries are left out of the history (`settled`).
- Second look: `_rested_despite_tries`, run when the pick made with tries counted is a fallback.
- Spell: the picks since the last on-air report while nothing plays.
- Standby clip: media/standby.mp4, which airs while no episode is ready.
- Tie phase: the part of a long spell where every try has the same planned start, so the fallback always returns
  the lowest id.
- Try: a pick recorded while the engine plays nothing (after 5 fast failed picks in a row). It counts like an
  airing only until an episode airs after it, and becomes an ordinary pick if it airs.
