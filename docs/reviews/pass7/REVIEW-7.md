# Playout 0.3 - seventh independent review (a short read of the sixth round of fixes)

- Work order: WO-26-12-09-reprise-cold-review-7. Reviewer: Claude Code, Opus 5.5 (claude-opus-5-5), on the review machine.
- Reviewed: code commit ca5a029 (git diff 58c0c10 ca5a029) and the documents README.md and docs/AUDIT-0.3.md.
  The work order says the documents are uncommitted. They were committed as 2e33ee3 at 16:54:15, 17 seconds
  before this review started (16:54:32), and the tree was clean. So "the document diff" here is
  `git diff ca5a029 2e33ee3 -- README.md docs/AUDIT-0.3.md`; its content is what the work order describes
  (section 1 still holds @TOKENS@, which I ignored). 2026-12-09, 16:54 to 17:16 EST. No tracked file was changed.
- My probes are in docs/reviews/pass7/probes/ and run from the repo root. Those
  that take a code tree take `.` for HEAD, or an older tree made with
  `mkdir -p docs/reviews/pass7/scratch/58c0c10 && git archive 58c0c10 playout | tar -x -C docs/reviews/pass7/scratch/58c0c10`
  (the same for affe0cd). engine_model.py is a shared engine model, closer to playout.liq than the tests' Station:
  it fetches the next episode while one is on air, retries a damaged file every 10 s also while one is on air,
  lets the report and the fetch race (fetch first 9 times in 42, or always), and can add bumpers.

## 1. VERDICT

SHIP AFTER

First correct two statements, which appear in three places in the documents (Y1, Y2); no code change is
needed. The sixth round fixed what it set out to fix. X1: with 1 good file of 12 the station now airs 12 in
12 hours (58c0c10: 1 in 72 hours). Under the closer engine model, 1 good file of 200 airs 11 times in 12 hours
with 1.5 hours of standby (58c0c10: 2 or 3 airings and 9 to 10 hours of standby). X2: no same-file repeats
and at most 1 early airing, in the sixth reviewer's probes and in every variation I built. Those were partial
damage (half, nine tenths, all but one), flaky storage, damage that comes and goes, short episodes with
bumpers, an engine restart, both clock steps, a rename, a disabled episode, a lost report in mid-spell, and two
spells back to back. X3: the three survivors are now caught, and 7 of the 10 new tests fail on 58c0c10's code.
I found no CRITICAL, HIGH or MEDIUM defect and no crash. Nothing new touches a healthy station: the spell
rules only run once a try is pending and pick_next has found nothing rested. As in every earlier round, though,
the new text claims more than the code does. Y1: step 1, the rule that keeps the prefetch from airing two early
episodes in a row, has no offer cap. So "rested episodes ... each twice at most" and "a damaged episode costs
up to two requests" are false: a rested damaged file is handed out again every other request, 5 to 23 times in
one spell. The cap cannot be added without breaking the early-airing bound, which my mutant shows (20 tests
fail), so the fix is the text. Y2: "one [early airing] at most per spell (on a library longer than its window)"
is false for a library only a little longer than its window. 12 x 1 h with a 10 h window, or 100 x 1 h with a
96 h window, give 2 early airings in both engine orders, the same as at 58c0c10. It holds at the README's own
rule of thumb (window at most 60 percent of the library), and the sweep only covers that range. Y3 is a test
gap of no consequence today. I would send this to a stranger once those sentences say what the code does. If
the author changes code instead, re-run the probes in docs/reviews/pass6/probes and docs/reviews/pass7/probes.

## 2. EARLIER FINDINGS

| ID | Status | Evidence |
|---|---|---|
| X1 | FIXED | `python3 docs/reviews/pass6/probes/x1_good_file_held_by_the_count_rule.py .`: `12 x 60 min, 1 good, window 24 h, floor 6, seed 1: in 12 h 209 picks, 12 aired, longest time with nothing on air 0.05 h` (seeds 2 and 3: 12 aired); 2 good of 24: 12 aired in all three seeds; 3 good of 40: 11; 4 good of 40: 12; control (2 good of 12): 12. 58c0c10 gave 1, 0 and 3. At scale, under the closer engine model, `python3 docs/reviews/pass7/probes/y_partial_damage_real_engine.py .` with "all but one damaged" (200 x 60 min, window 96 h) gives 11 aired in 12 h and 1.54 h of standby; 58c0c10 gives 3 aired and 9.00 h, and affe0cd gives 13 and 0.00 h. The cost against affe0cd is the stated "up to about five requests per episode" limit (I measured 2.0 to 2.6 per episode: Y1 probe, last three lines). By reading: step 4 now offers the count rule's episodes, and step 5 rotates through every enabled episode by the time it was last handed out, so every file is reached. |
| X2 | FIXED | `python3 docs/reviews/pass6/probes/x2_same_episode_twice_after_a_long_spell.py .`: different first two picks in all 10 cases, and the last 60 picks of the spell name 56 to 60 files (58c0c10: 1 file and `SAME EPISODE TWICE` in 5 cases). `python3 docs/reviews/pass6/probes/x2_early_airings_after_a_spell.py .`: report first 0, next pick before the report 1 (58c0c10: 2). Under the closer engine model, same file twice in a row: 0 in every scenario with more than one playable file; 58c0c10 gave 1 with bumpers. `python3 docs/reviews/pass7/probes/y_long_spell_rotation.py .`: after 4 h of failure the last 60 requests name 60 files. The early-airing bound holds on the sweep's libraries but not on every library longer than its window (Y2, there before). |
| X3 | FIXED | `python3 scripts/dev/mutants.py --only "three times"`, `--only "counted by id only"`, `--only "topic-relaxed"`: each `killed: 1 survived: 0`. tests/test_review6.py against 58c0c10's code: `FAILED (failures=11, errors=1)` in 7 of the 10 tests. The three that pass there (exactly twice, topic-relaxed, renamed file) pin behavior 58c0c10 already had, so their job is to kill mutants, and they do. Seven more plausible wrong changes of my own (`python3 docs/reviews/pass7/probes/y_more_spell_mutants.py`): 4 caught, 3 survived. Two of the survivors change nothing. "First handed out instead of last" is masked by the by-file twin in offered(): `y_long_spell_rotation.py --mutate-first-offer` gives output identical to HEAD. "Order ignores offers" is a no-op because an episode not yet offered in the spell sorts by its airing time, which is older than any offer. The third survivor is Y3. |
| X4 | PARTLY FIXED | The four statements it named are corrected. (a) The README row no longer says "the rest of the library in turn, so damaged files cannot keep playable ones off the air". (b) "One, never more" is gone; the sweep is now scripts/dev/spell_sweep.py, tracked (`git ls-files --error-unmatch` exit 0), compiled by all_checks.sh and run as a part. (c) The V1 row says "one case: 6, the most that fit": TRUE (`v1_fallback_stuck_on_a_bad_file.py .`: `30 good + 6 new damaged, 60 min ... 6 aired`). (d) run.sh:40 adds `--pids-limit 512` to RIGHTS, so inside() and docker create (:78-79) get the same list. But the rewritten text makes two new claims that are false: Y1 and Y2. |
| W19 | AGREE | The dropped mutant (`if not any(kind == TRY ...)` -> `if not rows:`, from scripts/dev/fix61.py) gives the same picks. `python3 docs/reviews/pass7/probes/y_w19_and_lost_reports_after_a_spell.py`, case A (a library shorter than its window, 24 h of lost reports, so pending rows and no try): HEAD and HEAD plus the mutant give identical results in 3 seeds (count rule never broken, shortest distance 10 picks). By reading, with no pending try the two rest views are equal, so nothing is rested in either; step 3's pool (not handed out last, outside the count rule) equals pick_next's candidates (not last_id, outside the floor; both are the newest pick); and the order (offers, time last handed out or aired) gives the same first choice. The one difference: the pick is recorded with pool size len(step) instead of 0, which only the `history` command's "pool" column shows. That is equivalent in effect, not to the byte. |

## 3. NEW FINDINGS

No CRITICAL, HIGH or MEDIUM finding. 3 LOW (Y1 to Y3). None changes what a healthy station airs.

| ID | Severity | File and line | What is wrong | Evidence | Suggested fix | Origin |
|---|---|---|---|---|---|---|
| Y1 | LOW | playout/scheduler.py:745-746 (step 1: `min(rested_pool, key=order)`, no `offers < RETRIES_PER_EPISODE`); README.md:168; docs/AUDIT-0.3.md section 11 (spell entry), section 7 (X1 row "each twice at most") | Once the spell reaches episodes inside their window (step 3 or 4), every such hand-out makes the next request a step-1 request: a rested episode again, whatever its offers. So the rested (possibly damaged) files are handed out every other request for the rest of the spell. The README says "Rested episodes are offered first, each twice at most"; section 11 says the same and "So a damaged episode costs up to two requests (about 10 seconds of standby clip each) before others are tried"; the X1 row says "each twice at most". All three are false for rested episodes. The behavior itself is needed: capping step 1 lets two early airings follow each other, and 20 tests fail (`step 1 also caps rested episodes at two offers: ... FAILED (failures=20)` in y_more_spell_mutants.py). The cost is bounded and is covered by the stated "up to about five requests per episode" (measured 2.0 to 2.6). | REPRODUCED `python3 docs/reviews/pass7/probes/y_step1_offers_a_rested_file_without_cap.py .`: `200 x 60 min, window 96 h, every file damaged for 120 min: 720 requests; 105 episodes rested at the start; offers of each rested episode, most first: [5, 5, 5, 5, 5, 5, 5, 5]` and `the last 40 requests ...: RwRwRwRwRwRw...`; `100 x 60 min, window 80 h ...: offers of each rested episode, most first: [23, 22, 22, ...]`; `60 x 60 min, window 24 h ...: [7, 7, 7, ...]`. | Documents only. README and section 11: "rested episodes are offered first, each twice at most; then the others (each twice at most), and after each of those a rested one again, so that two episodes inside their window never follow each other". Section 11: "a damaged rested episode is handed out about every other request once the spell moves past the rested ones". Correct the X1 row's "each twice at most" too. | INTRODUCED (X2 fix, step 1; the statements are this round's) |
| Y2 | LOW | docs/AUDIT-0.3.md section 11 ("one at most per spell ... VERIFIED: scripts/dev/spell_sweep.py ... on three libraries longer than their windows") and W17 row; README.md:168 ("one at most per spell (on a library longer than its window)"); scripts/dev/spell_sweep.py:82 (libraries 200/96, 300/168, 60/24 only) | A spell's first 5 failed picks are ordinary picks: they rest a full window (they may have aired) and fill the count rule. On a library only a little longer than its window, the rested episodes are 5 or fewer, and those picks use them all up. After that nothing is rested; step 1 has nothing to hand out after an early pick, and pick_next's fallback takes the oldest airings, all inside their window. So the first two episodes back on air are both early, in both engine orders. This happens at the 3rd to 5th failed request, so also before "every rested episode has failed twice", which the text gives as the condition. The sweep's libraries have windows of 40 to 56 percent of the library (105 to 132 rested), so it cannot see this, and its VERIFIED supports only those. At the README's rule of thumb ("cooldown_hours at or under 60 percent of your library's total") I saw at most 1 (100/90 and 60/50 give 1). The consequence is two episodes a few hours inside a window that is set too tight anyway. | REPRODUCED `python3 docs/reviews/pass7/probes/y_two_early_on_a_library_just_longer_than_its_window.py .`: `12 x 60 min, window 10 h (longer than its window; floor 6), seed 1, 361 end points of a 60-minute spell: most early airings report first 2 (end point 3: e003, e009), fetch first 2 (end point 3: e003, e009); same episode twice: 0, 0`; the same 2 for 24/20 h (end point 5) and 100/96 h (end point 5: `e099, e073`), seeds 1 and 2; `100 x 60 min, window 90 h ...: ... 1 ..., fetch first 1`. On 58c0c10 (`... docs/reviews/pass7/scratch/58c0c10`): 2 in the same three libraries, and 2 with fetch first for 100/90 and 60/50 (HEAD 1). | Documents: "one at most per spell when the window is at most about 60 percent of the library (the README's rule of thumb); with a window close to the library's length, the spell's first failed picks use up the rested episodes and two early airings can follow (there before)". Tag the sweep's claim to its three libraries, or add one near-boundary library to spell_sweep.py that expects 2 and say why. | Behavior there before (58c0c10 the same or worse); the claim is INTRODUCED (this round's documents) |
| Y3 | LOW | playout/scheduler.py:736-737 (handed_last matches by id OR file); tests/test_review6.py (no test of the file half) | The rule "the episode handed out last is never handed out next" also matches by file, so a file renamed in mid-spell is still the last one. No test reaches that half: changing it to match by id only passes all 226 tests. The rule as written is right; my mid-spell rename probe on HEAD shows no repeat. It is unpinned. | REPRODUCED `python3 docs/reviews/pass7/probes/y_more_spell_mutants.py`: `SURVIVED  the episode handed out last is matched by id only (a renamed file may be handed out next): Ran 226 tests in 18.714s OK`. Behavior on HEAD: `python3 docs/reviews/pass7/probes/y_events_in_mid_spell.py .`: `rename last: ... same file twice in a row 0, 0; crashes 0`. | Add a test like X2LastFileNotHandedOutNextTests in which the last try's episode is renamed (same file, new id) before the next pick, and add the mutant. | INTRODUCED (new code, test gap) |

Checked and found sound (no finding):
- Step 1 cannot loop or starve. After a step-1 pick the episode handed out last is rested, so the next request
  goes to steps 2 to 5. Step 1 takes the rested episode with the fewest offers, so it rotates through all of
  them. Step 5 rotates through the whole library. In every probe the playable file was reached: 1 good of 12,
  of 24, of 40, of 200; the newest airing alone of 60, 100 and 200.
- No crash in any probe. spell() is called only when a try is pending (rows not empty); `pool` is never empty,
  since pick_next raises with no enabled episode; and `last[0]` is guarded by `last`.
- Under the closer engine model, which fetches during airings, half damage, flaky storage (60 percent of
  fetches fail), and damage that comes and goes (fail 40 min, play 1 h, fail 40 min) give 0 same-file repeats
  and at most 1 early airing, also with 20-minute episodes and 30 s bumpers. With nine tenths damaged, 10 to
  27 early airings follow in a row. That is unavoidable: there are too few playable files to fill the window,
  and 58c0c10 and affe0cd give the same numbers.
- Mid-spell events on the sweep's library (200/96 h), at 61 points of the first hour, both engine orders: an
  engine restart (drop_unaired), the clock 2 h ahead, the clock 200 s back, a rename of the last file, disabling
  the last episode, a lost on-air report, two spells back to back. At most 1 early airing among the first three
  after the event, 0 same-file repeats, 0 crashes. By reading, a disabled or deleted last episode leaves `last`
  empty, so step 1 is skipped for one request; the probe saw no second early airing from it.
- Lost reports after a spell (W19 probe, case B): picks rotate with a shortest distance of 10 picks on a
  10-episode library. The spell's first failed picks fill the count rule, as documented.
- A library shorter than its window: rested_pool is empty, so steps 3, 4 and 5 run. Compared with 58c0c10, the
  count rule's episodes are now reached (step 4) and the rotation goes by time last handed out, not by tied
  planned starts.
- run.sh: `bash -n` exit 0. RIGHTS (:38-40) now ends with `--pids-limit 512`; inside() (:42) and docker create
  (:78-79) both expand it, and the duplicate flag was removed from docker create. No test or live check pins
  the process limit (it was not pinned before either).

## 4. CLAIMS CHECKED

README.md (the changed never-airing row, :168)

| Claim | Result | How checked |
|---|---|---|
| "After the first 5, episodes handed out during such a spell are tries: they rest nothing." | TRUE | Read retrying() (:470-484) and latest_starts (:448-449: a try counts only until something airs after it). |
| "Rested episodes are offered first, each twice at most" | FALSE | Y1: 5 to 23 offers per rested episode in one spell. |
| "then the others, the newest airings last, each twice at most; then the whole library in turn" | TRUE | Read the steps (:747-754); test_the_count_rule_is_spent_last; y_long_spell_rotation.py: 60 files in the last 60 requests. |
| "The episode handed out last is never handed out next." | TRUE (with one-episode libraries excepted, as the code says) | Read :742; x2 probes; y_events_in_mid_spell.py; the id half pinned, the file half not (Y3). |
| "So a playable file is always reached, however many are damaged." | TRUE | x1 probe; Y1 probe (newest airing alone reached at request 122 to 402); all-but-one under the engine model. |
| "one episode back on air may be inside its window: one at most per spell (on a library longer than its window)" | FALSE as stated; TRUE within the 60 percent rule of thumb | Y2. |

docs/AUDIT-0.3.md

| Claim | Result | How checked |
|---|---|---|
| Title and top: six reviews found 15, 7, 10, 8, 5, 4; HIGH 3, 1, 1, then none; the sixth nothing above LOW; fifth and sixth short reads | TRUE | docs/reviews/pass6/REVIEW-6.md sections 1 and 3; earlier counts as recorded there. |
| The sixth's verdict "ship after": correct four statements (X4); X1 to X3 could ship as stated limits | TRUE | REVIEW-6 section 1. |
| "All four are fixed instead, each with a test (section 7), and its reproduction scripts were re-run." | TRUE for X1 to X3; X4 has no test (its proof is "this document; the spell sweep"); and X4's rewrite brings Y1 and Y2 | Section 2 above. |
| "the fix for the sixth review's X1 and X2 is new scheduling code again"; claims as claims; never streamed to YouTube | TRUE | git diff 58c0c10 ca5a029. |
| Section 1 rows | COULD NOT CHECK (@TOKENS@, ignored as ordered) | My own runs: unit tests `Ran 226 tests ... OK`; fuzz `600 runs of 400 steps, runs with a problem: 0`; spell sweep `SPELL SWEEP: PASS` (9 lines, max 1 early, 0 same twice); `mutants.py --list`: `mutants: 228`. |
| Section 1: "Spell sweep: a spell ended at every one of its picks, two engine models" | TRUE | Read spell_sweep.py: 6 x minutes + 1 end points, report first and fetch first, the first two airings checked. It models nothing on air during the spell and only libraries at 40 to 56 percent (Y2). |
| "the code the sixth read (58c0c10) had 216 and 219" | TRUE | REVIEW-6 section 4. |
| Section 6 V1 row: "(This row first went on to say ... The sixth review showed that was false: X1, X2, section 7.)"; "12 aired in 6 hours in every case where 12 fit (one case: 6, the most that fit)" | TRUE | v1 probe re-run: every 30-minute case 12; `30 good + 6 new damaged, 60 min ... 6 aired`. |
| Section 6 V4 and V5 rows (section numbers only) | TRUE | Section 11 is the old section 10. |
| Section 6 W17 row: "beyond it, at most one episode comes back early"; the prefetch bound (X2) and the sweep "Both fixed: section 7" | TRUE for the test's library (200/96 h) and the sweep's; not a general property (Y2) | u7 probe: 0 early at 0 to 60 min; x2 probes; Y2. |
| Section 7 heading text: verdict, no CRITICAL/HIGH/MEDIUM, V1 to V5 and W17 judgments | TRUE | REVIEW-6 sections 1 and 2. |
| Section 7 X1 row, what was wrong | TRUE | REVIEW-6 X1. |
| Section 7 X1 row, what changed: "...each twice at most; then the whole library in turn, the one handed out longest ago first" | FALSE in part | Leaves out step 1, which re-offers rested episodes without a cap (Y1). The rest matches :747-754. |
| Section 7 X1 row proof: 3 tests; "1 good of 12, 12 aired in 12 hours (3 seeds); 2 good of 24, 12; 3 good of 40, 11; 4 good of 40, 12; control unchanged" | TRUE | x1 probe re-run, exact numbers. |
| Section 7 X2 row, what changed: ordered by when last handed out; never the last next; a rested one after an early hand-out | TRUE | Read :727-746. |
| Section 7 X2 row proof: "different first two picks in all 10 cases; at most 1 early airing in both engine models. Spell sweep" | TRUE | x2 probes and the sweep re-run. |
| Section 7 X3 row: three new tests; "The spell-rule mutants were rewritten for the new code (14)"; its three survivors caught | TRUE in substance | The diff replaces 4 mutants with 13 (219 -> 228, `mutants.py --list`: `mutants: 228`). With the kept "a fallback after a spell of tries" mutant, 14 aim at the spell code. The three survivors: each `killed: 1` with --only. |
| Section 7 X4 row: README, W17, V1 and section 11 rewritten; the sweep in the repo and in section 1; the start-up checks get the same process limit (one list of settings) | TRUE | git ls-files; run.sh:40, :42, :78-79. The new text has Y1 and Y2. |
| Section 7 W19: one mutant first survived, fixed with X2LastFileNotHandedOutNextTests; a fifteenth dropped as equivalent | TRUE; AGREE with "equivalent" in effect | Section 2 (W19). The pick's recorded pool size differs. |
| Section 10 O5: "new scheduling code. That reviewer's own scripts were re-run on them." | TRUE | Re-ran all of docs/reviews/pass6/probes x1 and x2 here with the stated results. |
| Section 10, container hardening: "since V4 and X4 for the start-up checks too: all capabilities dropped, no new privileges, a process limit" | TRUE | run.sh:38-42 (by reading; not run, no Docker for this review). |
| Section 11: "after its first 5 failed picks: rested episodes are offered first, least-offered first, each twice at most" | FALSE in part | Y1. |
| Section 11: "then the other episodes outside the count rule; then those inside it (the newest airings), oldest airing first, each twice at most; then the whole library in turn, the one handed out longest ago first" | TRUE | Read :747-754. "Oldest airing first" holds among equal offers; the count rule's episodes that were among the spell's first 5 picks already have 1 offer and come after. |
| Section 11: "The episode handed out last is never handed out next while there is another; after an episode inside its window has been handed out, the next is a rested one when one exists" | TRUE | Read :742-746; probes. |
| Section 11: "So a damaged episode costs up to two requests ... before others are tried" | FALSE | Y1. |
| Section 11: "a playable file is always reached in the end" | TRUE | As for the README. |
| Section 11: "once every rested episode has failed twice, one episode back on air may be inside its window: one at most per spell, whether the engine reports ... before fetching the next or after (VERIFIED: scripts/dev/spell_sweep.py ... on three libraries longer than their windows)" | TRUE for the three libraries; FALSE as a general statement | Sweep re-run: PASS. Y2: 2 early on 12/10 h, 24/20 h and 100/96 h, before any rested episode failed twice. |
| Section 11: "On a library shorter than its window nothing is rested and every airing is a fallback anyway." | TRUE | Read; W19 probe case A. |
| Section 11: "reaching the playable files can take up to about five requests per episode in the library (INFERRED from the steps)" | TRUE as a bound | Y1 probe: 2.0, 2.6 and 2.0 requests per episode before the newest airing (the last in line) is reached. |
| Section 11: "Weights and topic gaps are not consulted for episodes offered this way." | TRUE | Read :740 (order has no weight or topic). |
| Section 12 step 10 (sixth instance, 4 findings, all LOW, "ship after"; limits fixed rather than stated) | TRUE | REVIEW-6. |
| Words: "Spell", "Try" | TRUE | Match History.spell and the TRY rows. |

## 5. WHAT I RAN

All from ., Python only, no Docker. Batch logs were in
docs/reviews/pass7/scratch/logs/ while working (scratch removed at the end).

| Command | Exit | Result |
|---|---|---|
| `git status --short`, `git log --oneline -3`, `md5sum README.md docs/AUDIT-0.3.md` | 0 | Clean tree at 2e33ee3; md5 3b14b350... and a76373f9... (the same at the end). |
| `git diff --stat 58c0c10 2e33ee3`, `git diff 58c0c10 ca5a029 -- playout scripts/run.sh scripts/dev/all_checks.sh scripts/dev/mutants.py`, `git diff ca5a029 2e33ee3 -- README.md docs/AUDIT-0.3.md` | 0 | Read in full, then scheduler.py:300-786, tests/test_review6.py, spell_sweep.py, run.sh:30-90, playout.liq:1-140. |
| `git archive 58c0c10 playout \| tar -x -C docs/reviews/pass7/scratch/58c0c10`; the same for affe0cd | 0 | Older trees for side-by-side runs. |
| `python3 docs/reviews/pass6/probes/x1_good_file_held_by_the_count_rule.py .` | 0 | 12, 12, 12, 11, 12 aired (X1 fixed). |
| `python3 docs/reviews/pass6/probes/x2_same_episode_twice_after_a_long_spell.py .` | 0 | Different in all 10 cases. |
| `python3 docs/reviews/pass6/probes/x2_early_airings_after_a_spell.py .` | 0 | Most early 0 (report first), 1 (fetch first), both windows. |
| `python3 docs/reviews/pass5/probes/v1_fallback_stuck_on_a_bad_file.py .` | 0 | 12 aired in every 30-minute case, 6 in the 60-minute case; control 6. |
| `python3 docs/reviews/pass5/probes/v2_lost_reports_become_tries.py .` | 0 | `... that really aired: 0; real airings back inside 96 h: 0 in 0 seeds`. |
| `python3 docs/reviews/pass4/probes/u7_failed_picks_spend_the_window.py .` | 0 | 0 airings back inside 96 h, 0 fallback picks, 0 to 60 min. |
| `python3 scripts/dev/spell_sweep.py` | 0 | 9 lines, `most early airings report first 1, fetch first 1; same episode twice: 0, 0`; `SPELL SWEEP: PASS`. |
| `python3 -m unittest discover -s tests` | 0 | `Ran 226 tests in 17.763s OK`. |
| `python3 scripts/dev/fuzz.py` | 0 | `fuzz: 600 runs of 400 steps, runs with a problem: 0`. |
| `python3 docs/reviews/pass7/probes/y_two_early_on_a_library_just_longer_than_its_window.py .` and `... docs/reviews/pass7/scratch/58c0c10` | 0, 0 | Y2: 2 early on 12/10, 24/20, 100/96 (both trees); HEAD 1, 58c0c10 2 (fetch first) on 100/90 and 60/50. |
| `python3 docs/reviews/pass7/probes/y_step1_offers_a_rested_file_without_cap.py .` and `... docs/reviews/pass7/scratch/58c0c10` | 0, 0 | Y1 (HEAD 5, 23, 7 offers). 58c0c10: one file 261 or 317 times (X2) and the newest airing never reached in 600 min (X1). Re-run after removing a wasted call from the probe: same output. |
| `python3 docs/reviews/pass7/probes/y_partial_damage_real_engine.py .`, `... docs/reviews/pass7/scratch/58c0c10`, `... docs/reviews/pass7/scratch/affe0cd` | 0, 0, 0 | Section 2 (X1) and section 3 (checked and found sound). |
| `python3 docs/reviews/pass7/probes/y_events_in_mid_spell.py .` | 0 | 7 events x 61 points x 2 orders: at most 1 early, 0 repeats, 0 crashes. |
| `python3 docs/reviews/pass7/probes/y_w19_and_lost_reports_after_a_spell.py` | 0 | Case A: HEAD and the W19 mutant identical. Case B: rotation, shortest distance 10 picks. |
| `python3 docs/reviews/pass7/probes/y_more_spell_mutants.py` | 0 | 4 CAUGHT, 3 SURVIVED (one is Y3, two change nothing). |
| `python3 docs/reviews/pass7/probes/y_long_spell_rotation.py .` and `... --mutate-first-offer` | 0, 0 | Identical output (60, 12 and 60 files in the last 60 requests). |
| `python3 scripts/dev/mutants.py --only "the last resort"`, `--only "order by airings only"`, `--only "three times"`, `--only "counted by id only"`, `--only "topic-relaxed"` | 0 each | Each `mutants: 228 killed: 1 survived: 0 could not apply: 0`. |
| tests/test_review6.py against 58c0c10's playout/ (copy in scratch): `python3 -m unittest discover -s tests -p test_review6.py` | 1 | `FAILED (failures=11, errors=1)` in 7 of 10 tests; on HEAD `Ran 10 tests ... OK`. |
| `git ls-files --error-unmatch scripts/dev/spell_sweep.py tests/test_review6.py`; `python3 scripts/dev/mutants.py --list` | 0, 0 | Both tracked; `mutants: 228 not applicable: 0`. |
| `grep -in pids` over live_run.sh, resilience.sh, audit_probe.sh, tests/; `git grep -i pids 58c0c10 -- tests ...`; `bash -n scripts/run.sh` | 1, 1, 0 | No check of the process limit, then or now; run.sh parses. |
| `grep -n "kind == TRY for" scripts/dev/*.py` | 0 | The dropped W19 mutant's text in scripts/dev/fix61.py. |
| `rm -rf docs/reviews/pass7/scratch`; `git status --short`; `md5sum README.md docs/AUDIT-0.3.md` | 0 | Section 6 of the receipt. |

One false start: my first batch command lost its log-directory variable when backgrounded and wrote nothing;
it was re-run through docs/reviews/pass7/scratch/run_batch1.sh.

## 6. WHAT I DID NOT CHECK

- Anything that needs Docker: run.sh end to end (as root or not), the process limit in a live container, the
  demo, resilience, audit probes, live run, soak, the engine-image and Python 3.10 tests, the full mutation run.
- The real engine. engine_model.py follows playout.liq as I read it (request.dynamic prefetch, retry_delay 10,
  on_track synchronous=false, fallback track_sensitive=false, rotate with bumpers). It is still a model: the
  real fetch timing, what a "damaged" file costs in Liquidsoap (decoding errors partway through a file are not
  modeled; a damaged file fails at once), and the 9-in-42 race rate are taken from REVIEW-6, not measured.
- Mixed episode lengths inside one library under a spell (each probe uses one length per library).
- Two engines on one history (not a supported set-up).
- A spell lasting days (history growth per request: two full scans of plays per pick; fine at the sizes run).
- The exact library-to-window ratio where Y2 starts (2 at 96 to 100 percent and at 83 percent with 12 x 1 h;
  1 at 83 to 90 percent with 60 and 100 episodes); not searched finely.
- YouTube, real masters, multi-day runs, other hosts.

## 7. LEGEND

- 58c0c10 / ca5a029 / 2e33ee3: the code the sixth review read / the code of this round / this round's documents
  (HEAD). affe0cd: the code the fourth review read, before tries existed.
- Count rule (floor): the newest F ordinary picks may not return, F = the window divided by the median episode
  length, at most half the library. Tries are not counted in it; a spell's first 5 failed picks are.
- Damaged file: a library file that can be opened but not played; the engine skips it and asks again 10 s later.
- Early airing: an airing less than the window after the same episode's previous real airing.
- Engine model: docs/reviews/pass7/probes/engine_model.py (see the header of this review).
- Fetch first / report first: whether the engine asks for the next episode before or after the on-air report of
  the one starting is recorded.
- Offer: an episode handed out since the last on-air report (History.spell).
- Pending: the picks since the last on-air report.
- READ / REPRODUCED: found by reading the code only / shown by running the named command.
- Rested (by real airings): outside the count rule, and last aired a full window ago with tries left out.
- Rule of thumb: the README's advice to keep cooldown_hours at or under 60 percent of the library's total length.
- Spell: picks since the last on-air report while nothing plays; the spell rules (_spell_pick) run only once a
  try is among them and pick_next found nothing rested.
- Steps 1 to 5: the order in _spell_pick's docstring (scheduler.py:705-713).
- Standby clip: media/standby.mp4, which airs while no episode is ready.
- Try: a pick made after 5 fast failed picks in a row. It counts as an airing only until an episode airs after it.
- W19: the author's note that one mutant was dropped as equivalent.
