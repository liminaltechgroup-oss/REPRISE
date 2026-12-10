# Playout 0.3 - third independent review (of the second round of fixes and of the whole)

- Work order: WO-26-12-09-reprise-cold-review-3. Reviewer: Claude Code, Opus 5.5 (claude-opus-5-5), on the review machine.
- Reviewed: commit dac4695 (main, HEAD), 2026-12-09, 05:37 to 06:26 EST. No tracked file was changed.
- My probes live in docs/reviews/pass3/probes/ and run from the repo root.
  The Docker ones (e1, f1, g1) need `bash scripts/dev/make_demo.sh` first where they say so, use only the
  container names playout-review and playout-review-next, and remove them on exit. Run Docker probes one at a time.

## 1. VERDICT

No, not yet. Most of the second round is real: S2, S3, S5, S6, R1 and R10 are fixed and I could not break the
count rule (no extra fallback picks on six awkward libraries). But this round did what each round before it did:
its fixes introduced defects of their own. The one that must change first is T2, a silent dead stream: the S3 fix
turned the start-up length check into a warning, so a station whose files the engine cannot read (for example
files copied in by another user with private permissions) now goes on air showing only the standby clip, and
nothing ever says so: `run.sh` exits 0, the watchdog reports healthy, and the daily report shows 0 problems,
because "picked with no on-air report" is only counted once something has aired. Meanwhile the history gains a
pick every 10 seconds and each pick gets slower (16 s after three days; the engine allows 30 s). Second, T1: the
S1 fix turns two hangs that both recovered into 21 hourly alerts saying the engine "keeps failing" and "is not
recovering by itself", then "stable again" 21 hours late; an operator trained by that will ignore the alert that
matters. Before sending: fix T2 and T1, and correct the documents (T10; AUDIT-0.3 again says everything is fixed).
The LOW findings (T3 to T9) can follow in a point release.

## 2. EARLIER FINDINGS

Probes p* and l* are the first reviewer's (docs/reviews/probes/), q* the second reviewer's (docs/reviews/pass2/probes/), the
rest mine (docs/reviews/pass3/probes/). All run at HEAD (dac4695).

| ID | Status | Evidence |
|---|---|---|
| S1 | FIXED (the fix introduced T1) | `python3 docs/reviews/pass2/probes/q12_hang_after_each_restart_long_episodes.py`: `episodes  60 min:  10 restarts in 12 h, alerts sent: 10` (was 0); 40, 55 and 90 min: 11, 10 and 9 alerts (were 0). The first alert comes at the second hang. |
| S2 | FIXED (residual T6) | `python3 docs/reviews/pass2/probes/q2_fix_clock_with_wrong_clock.py`: fix-clock now prints the clock and the newest entry and `nothing was changed`; `next 40 picks: 0 re-aired inside the 24 h window` (was 5). With a timedatectl that answers "no": `bash docs/reviews/pass3/probes/c2_fix_clock_unsynchronized.sh` gives `unsynchronized, --apply: exit 2 ; changed: no` and with `--clock-is-right`: `exit 0 ; changed: yes`. Where timedatectl does not exist (the engine image has none) the refusal cannot fire: T6. |
| S3 | FIXED (the fix introduced T2 and T7) | `bash docs/reviews/pass2/probes/q8_one_damaged_file_blocks_start.sh`: `host 'check --durations': exit 2 : ... demo-episode-3.mp4 cannot be read as a media file`, then `run.sh: exit 0 : ... WARNING: the files named above are unreadable ... The stream is started anyway ... engine started as 'playout-review'` (was exit 1). Live run passes (section 5). The probe no longer cleans up after itself, because it assumed run.sh would refuse: playout-review was left running until my next probe removed it. |
| S4 | PARTLY FIXED | `bash docs/reviews/pass2/probes/q3_same_file_two_spellings.sh`: `check exit 2` (`file 'e1.mp4' is already used by episode e1`); `next` refuses too. A symbolic link to the same file is refused by `check`. A hard link is not: `bash docs/reviews/pass3/probes/g1_link_shapes.sh` case a, `inode numbers: 1031067 1031067`, `host check exit 0` (T5). |
| S5 | FIXED (the fix introduced T3) | `bash docs/reviews/pass3/probes/f1_run_sh_swap.sh` case 1 (a malformed .env line makes `docker create` fail): `the new engine could not be created (reason above); nothing was changed (exit 1)`, the engine on air keeps its id and state (`e00f890b18d7 running`, before `e00f890b18d7`), no playout-review-next left. run.sh:62 names `--log-driver json-file`. `bash docs/reviews/pass2/probes/q14_log_opts_need_json_file_driver.sh` still shows Docker's own behavior (`journald ... exit 125`, `json-file: exit 0`); its order line now reads `67 (remove the old engine) before  (create the new one)` because the old `docker run` line is gone: the create is at run.sh:60, before the removal at :67. |
| S6 | FIXED | `bash docs/reviews/pass2/probes/q13_truncated_master_passes.sh`: `prep exit 2: prep: error: the prepared file's video came out 595.733333 s long but should be 600.0 s (is the master cut short or damaged?)`; nothing added. Good masters still pass (h1: late sound, 59.94 fps 10 min, 29.97 fps 2 h, MPEG-TS starting at 2.8 s). A master whose picture starts late is refused for the wrong cause, and the offered override keeps the offset: T8. |
| S7 | PARTLY FIXED | `bash docs/reviews/pass2/probes/q11_station_path_shapes.sh` case e: `host check exit 2, in-container check exit 2`, host reason `... is a link written as an absolute path. Make it a relative link`; cases a to d pass both checks. But the container still gives the old wrong reason, and two other link shapes pass the host check and fail only in the container: T4. |
| R1 | FIXED | `python3 docs/reviews/probes/p3_watchdog_silent_loop.py`: `69 restarts in 6 h, alerts sent: 6` and `51 restarts in 6 h, alerts sent: 6`; with S1 above, slow loops are now reported too. |
| R9 | PARTLY FIXED | AUDIT-0.3 now names one commit (aed063e) and no longer contradicts itself about the run; `git diff --stat aed063e dac4695` touches only README.md, docs/AUDIT-0.3.md and docs/BUILD-PLAN.md, as it says. But it again says "Everything both reviewers found has now been fixed" (AUDIT:7-8) and several of its statements are false (section 4: S1, S3, W6, W8). See T10. |
| R10 | FIXED | `python3 docs/reviews/pass2/probes/q1_clock_behind_but_after_history.py`: `clock guard fired at boot: 0 of 200 runs`, `a boot-time episode re-aired inside the 96 h window (real time): 0 of 200 runs` (was 138 of 200). The count rule forces no needless fallback: `python3 docs/reviews/pass3/probes/a1_count_rule_vs_bcf444e.py`, six libraries (60 x 10 min plus 59 x 2 h; 200 episodes with 150 disabled; 160 x 1 h with a window at 60 percent of library hours, with and without topic_gap 3 over 4 topics; 120 episodes of 20 to 120 min; 9 x 1 h), 10 seeds x 60 days each: `fallback 0` at HEAD and at bcf444e for every library, shortest gap equal to the window. By reading, the floor blocks at most half the enabled episodes (scheduler.py:582), and when its picks span less than the window every one of them is also blocked by time, so it cannot empty the pool on its own; adding, removing or disabling episodes only changes which ids the newest picks map to (scheduler.py:611-613). |

## 3. NEW FINDINGS

No CRITICAL findings. 1 HIGH, 1 MEDIUM, 8 LOW.

| ID | Severity | File and line | What is wrong | Evidence | Suggested fix | Origin |
|---|---|---|---|---|---|---|
| T2 | HIGH | scripts/run.sh:42-48; playout/scheduler.py:557-567 (present_episodes: a file that exists counts as playable), :538-550 (unreported_count is 0 until something has aired), :64-67 (EFFECTIVE_START); playout/watchdog.py:320-325 | A station whose library files the engine cannot read goes on air and stays on the standby clip with no alert from anything. run.sh's in-container `check` only asks whether each file exists; the read test is `check --durations`, which is now only a warning, and its text says "Unreadable files are skipped on air", which reads as harmless. The engine then asks for a new episode every 10 s (request.dynamic retry_delay), each pick fails, the watchdog sees fresh picks and calls the engine healthy, `check_station` passes, and the daily report counts nothing, because unreported_count returns 0 when no pick has ever aired. The run.sh comment (:33-34) and README:101-102 say run.sh refuses a station the engine's container cannot use, naming permissions. The history also grows by about 8,600 picks a day, every one unreported, and each pick costs more (EFFECTIVE_START is quadratic in a run of unreported picks): after about 4 to 5 days a pick would exceed the engine's 30 s limit (INFERRED: extrapolated from e2's measured times). | REPRODUCED `bash docs/reviews/pass3/probes/e1_no_file_readable_starts_anyway.sh` (demo copy, every library file chmod 000, the real engine writing to a file): `host 'check': exit 0`, `run.sh: exit 0` with the WARNING, `history after 100 s: 10 picks, 0 with an on-air report, one pick every 10.1 s`, engine log `Read permission denied for "/station/library/demo-episode-2.mp4"!`, `watchdog --once: exit 0` with no alert, `report: ... 0 picked with no on-air report, 0 repeats`. REPRODUCED `python3 docs/reviews/pass3/probes/e2_pick_time_when_nothing_airs.py`: one pick takes `1.88 s` at 8,640 unaired picks (1 day), `7.48 s` at 17,280, `16.36 s` at 25,920 (3 days). | In run.sh refuse when `check --durations` finds no readable enabled file (keep it a warning when at least one plays), and say in the warning how many of how many files are readable. In the watchdog, alert when picks keep being made but nothing has gone on air for longer than the longest episode plus the grace period (history already has picked_at and aired_at). Make unreported_count count picks older than a few minutes when nothing has aired at all. Bound EFFECTIVE_START's lookahead (for example only the next 50 rows) so a long unaired run cannot make picks slow. | INTRODUCED for the start (at bcf444e run.sh refused this station, q8); the silence while running was there before. |
| T1 | MEDIUM | playout/watchdog.py:191-206 | After a second hang inside 24 h, `hanging` stays true until the first hang is 24 h old, so the "has hung 2 times in the last 24 hours ... and keeps failing. It is not recovering by itself" alert is repeated every hour for up to 21 hours although the engine recovered at once and never hung again. "Stable again: no restart for an hour" is then sent 21 hours after the last restart. Fixing the cause and restarting with run.sh does not stop it (the hang list lives in the watchdog's memory). AUDIT-0.3 S1 says "reported, and again at each further hang (at most once an hour)"; README:160 "a second message when it is stable again". INFERRED from w1 and the heartbeat rule: on a station with two episodes whose duration_s is short by more than 5 minutes (each airing is then cut off by a hang restart), two such airings in a day produce this flood again and again, while a single such episode is cut off at every airing with no alert at all. | REPRODUCED `python3 docs/reviews/pass3/probes/w1_two_hangs_alert_flood.py` (real Watch; engine freezes at hour 1 and hour 4 and is healthy after each restart): restarts at `hour 2.10` and `hour 5.10`, `alerts sent: 22`, one at every hour from `5.10` to `25.10` (`Playout engine has hung 2 times in the last 24 hours and was restarted each time and keeps ...`), then `alert at hour 26.10: Playout engine is stable again: no restart for an hour.` With freezes at hours 1 and 22: 3 such alerts. | Alert at the hang itself: when a hang is recorded and there was another within 24 h (rate limit unchanged). Count the engine as recovered once an hour passes with no restart and an on-air report since the last hang, and clear `hangs` then. Add a test that two hangs followed by a healthy day give one alert and one "stable" message an hour after the last restart. | INTRODUCED (S1 fix). |
| T3 | LOW | scripts/run.sh:59 | run.sh removes any container named "$NAME-next" without looking at its station label, so a second station whose ENGINE_CONTAINER is the first one's name plus "-next" is taken off the air without a word. R12's rule, which run.sh:49-56 still enforces for "$NAME", is "never silently replace an engine that is on air for another station". | REPRODUCED `bash docs/reviews/pass3/probes/f1_run_sh_swap.sh` case 2: `before: playout-review= playout-review-next=running/<tmp>/other`, `run.sh for station a: ... engine started as 'playout-review' ... (exit 0)`, `after: playout-review=running/<tmp>/a playout-review-next=` (gone). Two run.sh at once for one station were harmless in 5 of 5 tries (Docker's name conflict stops the second create). | Use a temporary name no station would choose (for example "$NAME-next-$$") and remove it on exit with a trap, or refuse when "$NAME-next" carries another station's label. | INTRODUCED (S5 fix). |
| T4 | LOW | playout/scheduler.py:644-651 (_absolute_link), :679-681 | The S7 check walks only the path as written in the catalog. A relative link into a folder that is itself an absolute link inside the station, or a relative link that leaves the station by its folder name and comes back, passes the host check and is refused inside the container with the old wrong reason ("no links leading outside"). | REPRODUCED `bash docs/reviews/pass3/probes/g1_link_shapes.sh` case b (`store -> /tmp/.../b/real`, `library/e1.mp4 -> ../store/e1.mp4`) and case c (`library/e1.mp4 -> ../../c/store/e1.mp4`): `host check exit 0`, then `episode e1: file 'e1.mp4' must be a relative path that stays inside the station folder (no absolute paths, no links leading outside)`, `in-container check exit 2`, both cases. | Resolve the path one component at a time as the container would (station folder mapped to a fresh root), refusing any link whose target is absolute or climbs above the station root, and give that reason. | INTRODUCED in part (the S7 fix covers only the direct case). |
| T5 | LOW | playout/scheduler.py:686-691 | The new same-file check compares resolved paths, so two ids naming one file through a hard link pass `check` and are rested separately. README:146-147: "Two ids may not name one file, by another spelling of its path or through a link; `check` refuses that." | REPRODUCED `bash docs/reviews/pass3/probes/g1_link_shapes.sh` case a: `inode numbers: 1031067 1031067`, `host check exit 0`. | Key real_files on (st_dev, st_ino) from os.stat. | There before (S4); the fix does not reach it. |
| T6 | LOW | playout/scheduler.py:917-925, :941-945 | When the system cannot be asked about its clock (no timedatectl: a host without systemd, or the engine container, where `docker exec` would run it), fix-clock --apply goes ahead under any clock and does not say that the check was skipped. Run under a clock that is behind, it re-dates the window into the past and episodes re-air inside it with a clean report: the S2 outcome. | REPRODUCED `python3 docs/reviews/pass3/probes/c1_fix_clock_apply_without_timedatectl.py` (q2's story, PATH without timedatectl, operator adds --apply): `clock_synchronized() with no timedatectl: None`, `40 history entries were re-dated to 2026-12-16 03:00`, `next 40 picks: 4 re-aired inside the 24 h window, e.g. e29 after 22.0 h`, report `0 repeats inside the 24 h window (exit 0)`. `docker run --rm --entrypoint sh playout -c 'command -v timedatectl'`: none. | When the answer is unknown, print that and require --clock-is-right as for "not synchronized". | There before in part (S2); the S2 fix left this path open. |
| T7 | LOW | playout/scheduler.py:908-911; scripts/run.sh:44-48 | `check --durations` collects every problem but prints only the first five plus "(and N more)", and run.sh's warning says "the files named above". No command names the rest, so with 50 bad files a person sees 5. The advice printed is always "Correct duration_s in the catalog, or rebuild the file", also for a file the engine is not allowed to read. AUDIT-0.3 S3: "now lists every problem". | REPRODUCED in e1's run.sh output: five `cannot be read as a media file` entries, then `(and 3 more). Correct duration_s in the catalog, or rebuild the file with 'prep.py add ... --force'`. | Print every problem, one per line, with advice that fits the problem (unreadable versus wrong length). | INTRODUCED (S3 fix). |
| T8 | LOW | playout/prep.py:186-204 (no start alignment), :222, :229, :248-256 | Prep does not align a picture that starts later than the sound. For such a master (a recording or export whose first video frame comes late) the prepared file keeps the offset: sound from 0, picture only from 3 s. The new 2 s rule then refuses it, but the message blames the master ("is the master cut short or damaged?") and offers `--accept-length`, which puts the offset file into the library with only a note. Whether the engine then shows the first seconds as black or slips sync is not checked. | REPRODUCED `bash docs/reviews/pass3/probes/h1_prep_master_shapes.sh` case b (master: picture 60 s starting at 3 s, sound 60 s from 0): `prep exit 2: prep: error: the prepared file's audio came out 62.98 s long but should be 60.0 s (is the master cut short or damaged?)`. REPRODUCED `bash docs/reviews/pass3/probes/h2_late_picture_accept_length.sh` (the same master): `prep --accept-length: exit 0`, `prepared file streams (type,start,length): video,3.000000,60.000000 audio,0.000000,62.980000`. Cases a, c, d, e are prepared with picture and sound within 0.03 s of the master. | Align the streams in the encode (shift both to start at the earliest stream start and fill the picture's head, for example with tpad), then compare against that length; name a late picture start in the message instead of damage. | There before (no alignment; the old 1 percent rule let such a file in silently on any master over 5 minutes); the new rule refuses it with the wrong cause and an override that keeps the offset. |
| T9 | LOW | tests/test_review.py (test_simulation_applies_the_same_floor removed); playout/scheduler.py:760-761 | `simulate`, which the README tells people to run to judge their library, no longer has any test that it applies the count rule: removing the floor from simulate() leaves all 168 tests passing. A drift between `simulate` and the real rules would show a person a window that the station does not keep. | REPRODUCED `python3 docs/reviews/pass3/probes/m1_extra_mutants.py`: `SURVIVED  simulate ignores the count rule: Ran 168 tests ... OK`. | Restore a simulate test with cooldown_hours above zero (for example 9 one-hour episodes, a 4 h window: no episode returns within 4 picks). | INTRODUCED (a test was removed). |
| T10 | LOW | docs/AUDIT-0.3.md:5-9, :74, :76, :99, :101; README.md:93-94, :101-102, :146-147, :166 | The documents again claim more than is true: "Everything both reviewers found has now been fixed"; S1 "again at each further hang"; S3 "lists every problem"; W6 "No other existing test was changed to fit new behavior" (the R10 fix-clock test in tests/test_review.py was changed to pass --apply and mock the clock state); W8 "more than a year" (about 28 hours when no file can be read); README "refuses ... when the engine's container cannot use the station"; "a library file is damaged: the daily report counts it" (not when nothing has aired). | Section 4, each with its check. | Correct each statement listed in section 4; state what the third review found. | INTRODUCED (this round's documents). |

Checked and found sound (no finding): two run.sh at once for one station (f1 case 3: one creates, the other stops
with Docker's name conflict, the engine on air keeps running, nothing left over); a failed `docker create`
(f1 case 1); the count rule on awkward libraries (a1); recent airings named by the file's current id
(scheduler.py:611-613: rows with no file fall back to their own id, files that left the catalog keep theirs, one
file cannot carry two ids after normalization, and the topic and never-twice rules read the mapped ids);
fix-clock's show-then-apply flow and its refusal (q2, c2); prep on 59.94 fps, 29.97 fps over 2 hours, late sound
and an MPEG-TS master starting at 2.8 s (h1); the unit tests are stable (20 of 20 runs, 168 tests each, no test
failed in any run).

## 4. CLAIMS CHECKED

docs/AUDIT-0.3.md

| Claim | Result | How checked |
|---|---|---|
| Evidence measured on aed063e; the commit after changes documents only (:3-4) | TRUE | `git diff --stat aed063e dac4695`: README.md, docs/AUDIT-0.3.md, docs/BUILD-PLAN.md only. |
| "Everything both reviewers found has now been fixed" (:7-8) | FALSE | S4 and S7 PARTLY FIXED (section 2). |
| "each fix has a test that fails without it" (:8) | TRUE for what I spot-checked | Mutants for the new rules (`--only hang`, `fix-clock`, `recent floor`, `link`, `duration`): 31 run, 31 caught. Gaps outside the list: T9 and the hang-alert flood (no test fixes what happens after the second hang). |
| "both reviewers' reproduction scripts no longer reproduce" (:8-9) | TRUE for the scripts as written | q1, q2, q3, q8, q12, q13, q14, p3 re-run (section 2); variations of them do (T4 to T6). |
| Unit tests 168 of 168, this machine | TRUE | 20 runs, `Ran 168 tests ... OK` each. |
| Unit tests 168 of 168 in the engine image | TRUE | The image_tests command from all_checks.sh: `Ran 168 tests ... OK`. |
| Unit tests on Python 3.10: 166 pass, 2 skipped | COULD NOT CHECK | test_py310.sh installs packages from the network; not run. |
| Fuzz 600 runs, 0 with a problem | TRUE | `python3 scripts/dev/fuzz.py`: `fuzz: 600 runs of 400 steps, runs with a problem: 0`. |
| Mutation check 168 defects, 168 caught | PARTLY CHECKED | `mutants.py --list`: `mutants: 168  not applicable: 0`; the full run was not repeated, the spot-checks above were. |
| Demo stream 12 of 12, overlay on and off | TRUE | `run_demo.sh 100`: 12 PASS lines, 0 FAIL; `run_demo.sh 100 0`: `DEMO RUN: ALL PASS`. |
| Resilience 26 of 26; probes 24 of 24; live run 43 of 43 | TRUE | Second runs with counts kept: 26, 24 and 43 PASS lines, 0 FAIL each. |
| Soak 13 of 13 | COULD NOT CHECK | Not in the work order's list; not run. |
| Earlier versions: bcf444e had 146 tests and 147 mutants | TRUE (as reported by the second reviewer) | REVIEW-2 section 5; not re-measured. |
| S1: "A second hang inside a day is reported, and again at each further hang (at most once an hour)" | FALSE | w1: repeated every hour with no further hang (T1). |
| S1: probe 60-minute episodes, "0 alerts before, 10 after, the first at the second hang" | TRUE | q12. |
| S2: shows what it would change, changes nothing without --apply; refuses while unsynchronized; --clock-is-right overrides | TRUE where timedatectl exists | q2, c2. Not where it is missing (T6). |
| S2: probe "nothing changed, 0 of 40 picks re-aired (5 before)" | TRUE | q2. |
| S3: "In run.sh a length problem is a warning that names the files; the stream starts" | TRUE for up to 5 files | e1 (T7). And it starts also when no file can be read (T2). |
| S3: "`check --durations` ... now lists every problem instead of stopping at the first" | FALSE | It collects all but prints 5 (scheduler.py:909-910; e1 output). |
| S3: probe "`run.sh` exits 0 with the file named"; "Live run step g" | TRUE | q8 (`run.sh: exit 0`, file named); live_run.sh `LIVE RUN: ALL PASS`. |
| S4: other spellings normalized; `check` refuses two ids reaching one file through a link | TRUE for spellings and symbolic links; FALSE for hard links | q3; g1 case a (T5). |
| S5: the new engine is created first; log driver named; failure path "INFERRED, not run" | TRUE, and I ran the failure path | f1 case 1; run.sh:60-66. |
| S6: tolerance 2 s; refused with the likely cause; --accept-length keeps it; probe exits 2 | TRUE | q13; prep.py:207, :248-256. |
| S7: "The host check refuses it too, with the real reason"; probe "both checks exit 2" | TRUE for a direct absolute link; FALSE through a relative link | q11 case e; g1 cases b and c (T4). |
| R10: count up to half the library; fallback respects it; probe 0 of 200 | TRUE | q1; a1; scheduler.py:308. |
| W6: "No other existing test was changed to fit new behavior" | FALSE | `git diff bcf444e HEAD -- tests/test_review.py`: the R10 fix-clock test now passes `--apply` and mocks `clock_synchronized` (lines 491-492), besides the two changes W6 names. |
| W8: a run of thousands of unreported picks "takes more than a year of the daily report flagging every pick" | FALSE when no file can be read | e1: one pick every 10.1 s, so 10,000 in about 28 h, and the report flags none of them (T2); e2 for the cost. |
| W9: after 3 failed watchdog checks in a row it alerts, repeats hourly, says when it can check again | TRUE by reading | watchdog.py:120-137. |
| W10: recent airings follow the file | TRUE | Read scheduler.py:611-613; RenamedFileTests; mutant "recent airings of a renamed file keep the old id" is in the list. |
| Known limit: "Two unrelated hangs inside one day raise the repeated-hang alert. That is intended" | TRUE but incomplete | It is 21 alerts, not one (w1, T1). |
| Known limit: "check --durations allows ... 2 seconds or 2 percent" | TRUE | scheduler.py:898. |
| Known limit: "A real master whose own header is off by more than 2 seconds is refused" | TRUE, and so is a good master with a late picture start | h1 case b (T8). |
| O5: the second-round fixes had not been independently reviewed | TRUE | This review. |

README.md

| Claim | Result | How checked |
|---|---|---|
| Status 0.3, tested on generated clips only, never against YouTube (:16-17) | TRUE | Read; nothing in the repo contacts YouTube except canned tests. |
| `run.sh` "prints a warning for each file it cannot read or whose length is off; it still starts the stream" (:93-94) | FALSE beyond 5 files; TRUE that it starts, also with no readable file | e1 (T7, T2). |
| `run.sh` refuses "when the engine's container cannot use the station" (:101-102) | FALSE when the container cannot read any file | e1 (T2). |
| "It creates the new engine before removing the one on air, so a failed start changes nothing" (:102-103) | TRUE for a failed create | f1 case 1. It does remove another station's "$NAME-next" (T3). |
| "It will not replace an engine that is on air for a different station unless you pass --replace" (:103-104) | TRUE for "$NAME"; FALSE for "$NAME-next" | f1 case 2 (T3). |
| Rename an id: the cooldown follows the file (:118) | TRUE | RenamedFileTests; read scheduler.py:611-619. |
| Rule 6, the count rule (:133-136) | TRUE | q1; a1. |
| "Two ids may not name one file, by another spelling of its path or through a link; `check` refuses that" (:146-147) | FALSE for a hard link | g1 case a (T5). |
| Alerts for an engine that keeps failing; "a second message when it is stable again" (:160) | TRUE that it alerts; FALSE about the stable message's timing and the alert count | w1 (T1). |
| The clock row: fix-clock shows, --apply re-dates, refuses while unsynchronized (:164) | TRUE where timedatectl exists | q2, c2; T6. |
| A damaged library file: "the daily report counts it under 'picked with no on-air report'" (:166) | FALSE when no file has aired yet | e1 report: `0 picked with no on-air report` after 10 failed picks. |
| "A damaged library file does not stop the stream" (:207) | TRUE | q8 (run.sh starts with one damaged file); audit_probe.sh `PROBES: ALL PASS` (P7 damages a file). |
| Prep refuses a file more than 2 s off (:82-84) | TRUE | q13; h1. |
| Try it in ten minutes (:43-50) | TRUE on this machine | make_demo 17 s, run_demo 100 s, resilience 267 s, unit tests about 9 s: about 6.5 minutes. |
| all_checks.sh takes about 50 minutes (:52) | COULD NOT CHECK | Not run as one piece. |

## 5. WHAT I RAN

All from .. Docker runs strictly one at a time.

| Command | Exit | Result |
|---|---|---|
| `bash docs/reviews/pass3/probes/t20_unit_tests_20_times.sh` | 0 | 20 of 20 runs `Ran 168 tests ... OK` (8.4 to 9.5 s each); no test failed in any run. |
| `python3 scripts/dev/fuzz.py` | 0 | `fuzz: 600 runs of 400 steps, runs with a problem: 0` (50 s). |
| `python3 scripts/dev/mutants.py --list` | 0 | `mutants: 168  not applicable: 0`. |
| `python3 scripts/dev/mutants.py --only hang` | 0 | `mutants: 168  killed: 8  survived: 0  could not apply: 0` (the line's first number is the list size; 8 were run). |
| `python3 scripts/dev/mutants.py --only fix-clock` | 0 | 6 run, 6 killed, 0 survived. |
| `python3 scripts/dev/mutants.py --only "recent floor"` | 0 | 7 run, 7 killed, 0 survived. |
| `python3 scripts/dev/mutants.py --only link` | 0 | 4 run, 4 killed, 0 survived. |
| `python3 scripts/dev/mutants.py --only duration` | 0 | 6 run, 6 killed, 0 survived. |
| `python3 docs/reviews/pass3/probes/w1_two_hangs_alert_flood.py` | 0 | 22 alerts for two recovered hangs; "stable again" at hour 26.10 (T1). |
| `python3 docs/reviews/pass3/probes/c1_fix_clock_apply_without_timedatectl.py` | 0 | 40 entries re-dated under a wrong clock; 4 re-airs inside 24 h; report 0 (T6). |
| `bash docs/reviews/pass3/probes/c2_fix_clock_unsynchronized.sh` | 0 | Unsynchronized: exit 2, unchanged; with --clock-is-right: exit 0, changed. |
| `bash docs/reviews/pass3/probes/g1_link_shapes.sh` | 0 | Hard link passes check (T5); two link shapes pass on the host and fail in the container with the wrong reason (T4). |
| `bash docs/reviews/pass3/probes/e1_no_file_readable_starts_anyway.sh` | 0 | run.sh 0, 10 picks 0 aired in 100 s, watchdog --once 0, report clean (T2). |
| `python3 docs/reviews/pass3/probes/e2_pick_time_when_nothing_airs.py` | 0 | One pick 0.09 s at 2,000 unaired picks, 1.88 s at 8,640, 7.48 s at 17,280, 16.36 s at 25,920. |
| `bash docs/reviews/pass3/probes/f1_run_sh_swap.sh` | 0 | Failed create changes nothing; another station's playout-review-next removed (T3); 5 concurrent pairs harmless. |
| `bash docs/reviews/pass3/probes/h1_prep_master_shapes.sh` | 0 | a, c, d, e prepared within 0.03 s; b refused (T8); f did not produce a longer sound track (my master was 63 s for both), so it tests nothing. |
| `bash docs/reviews/pass3/probes/h2_late_picture_accept_length.sh` | 0 | Without the flag exit 2; with `--accept-length` exit 0 and the library file keeps the 3 s picture offset (T8). |
| `python3 docs/reviews/pass3/probes/a1_count_rule_vs_bcf444e.py` | 0 | Fallback 0 at HEAD and bcf444e on all six libraries; gaps equal to the window. |
| `python3 docs/reviews/pass3/probes/m1_extra_mutants.py` | 0 | simulate without the count rule SURVIVED (T9); alert only at the hang CAUGHT; durations printing all SURVIVED (expected; shown for scope). |
| `python3 docs/reviews/pass2/probes/q12_hang_after_each_restart_long_episodes.py` | 0 | 12, 11, 10, 10, 9 alerts for 20, 40, 55, 60, 90 min episodes (were 9, 0, 0, 0, 0). |
| `python3 docs/reviews/probes/p3_watchdog_silent_loop.py` | 0 | 69 and 51 restarts in 6 h, 6 and 6 alerts. |
| `python3 docs/reviews/pass2/probes/q2_fix_clock_with_wrong_clock.py` | 0 | fix-clock changes nothing without --apply; 0 of 40 re-aired. |
| `python3 docs/reviews/pass2/probes/q1_clock_behind_but_after_history.py` | 0 | 0 of 200 runs re-aired inside the window (12 s). |
| `bash docs/reviews/pass2/probes/q3_same_file_two_spellings.sh` | 0 | `check exit 2`; `next` refuses the catalog as well, so the probe's picks print empty ids. |
| `bash docs/reviews/pass2/probes/q13_truncated_master_passes.sh` | 0 | `prep exit 2` (595.7 s of 600). |
| `bash scripts/dev/make_demo.sh` | 0 | 8 episodes, standby and bumper; loudness -15.96 to -16.05 LUFS (17 s). |
| `bash scripts/dev/run_demo.sh 100` | 0 | `DEMO RUN: ALL PASS` (102 s). |
| `bash scripts/dev/run_demo.sh 100 0` (overlay off) | 0 | `DEMO RUN: ALL PASS` (101 s). |
| `bash scripts/dev/resilience.sh` | 0 | `RESILIENCE: ALL PASS` (267 s). |
| `bash scripts/dev/audit_probe.sh` | 0 | `PROBES: ALL PASS` (103 s). |
| `bash scripts/dev/live_run.sh` | 0 | `LIVE RUN: ALL PASS` (314 s). |
| `bash docs/reviews/pass2/probes/q8_one_damaged_file_blocks_start.sh` | 0 | run.sh exit 0 with the warning; it left playout-review running (removed by q11, which runs next and clears that name). |
| `bash docs/reviews/pass2/probes/q11_station_path_shapes.sh` | 0 | Cases a to d pass both checks; e refused by both, the container with the old reason. |
| `bash docs/reviews/pass2/probes/q14_log_opts_need_json_file_driver.sh` | 0 | journald with the log options exit 125; json-file 0; run.sh now creates (line 60) before removing (line 67). |
| `bash docs/reviews/probes/l1_outside_paths.sh` | 0 | Host check exit 2 with the reason. |
| `bash docs/reviews/probes/l3_empty_key.sh` | 0 | run.sh refuses; the watchdog sends `Playout stream is DOWN: 3 checks failed in a row`. |
| Engine-image unit tests (the image_tests command from all_checks.sh) | 0 | Exit 0 (first run; the test count is from the second run below). |
| `docker run --rm --entrypoint sh playout -c 'command -v timedatectl ...'` | 0 | `no timedatectl in the engine image`. |
| `timedatectl show -p NTPSynchronized --value` | 0 | `yes` on the review machine. |
| `git diff bcf444e HEAD`, `git diff --stat aed063e dac4695`, `git diff bcf444e HEAD -- tests/test_review.py` | 0 | Read in full; findings above. |
| Fresh clone: `git clone` into docs/reviews/pass3/scratch/clone, then the unit tests, `make_demo.sh` and `run_demo.sh 60` there | 0, 0, 0, 0 | Clone at dac4695; `Ran 168 tests ... OK`; demo built; `DEMO RUN: ALL PASS` with 12 PASS lines; `git status --short --ignored` in the clone shows only demo/ and __pycache__/. |
| Second serial run: resilience.sh, audit_probe.sh, live_run.sh, run_demo.sh 100, image unit tests | 0 each | 26, 24, 43 and 12 PASS lines, 0 FAIL; image `Ran 168 tests ... OK`. |
| `git status --short`; `docker ps -a` filtered to playout names | 0 | No modified tracked file, nothing new outside docs/reviews/ and demo/ (both ignored); no playout container left. |

## 6. WHAT I DID NOT CHECK

- Anything against YouTube, real episode masters (interlaced, HDR, several sound tracks) and multi-day runs.
- The full mutation run (about 35 minutes); I ran the mutants for the rules this round touched.
- Python 3.10 (test_py310.sh needs the network), the soak, and all_checks.sh as one run.
- A Docker daemon whose default log driver is journald (run.sh now names json-file, so by reading it no longer
  matters).
- A real host without timedatectl: T6 uses an empty PATH to stand in for one.
- T2's four-day timeout is extrapolated from e2's measured times (16.4 s at three days, growing about with the
  square of the run); I did not run an engine for days. Whether Liquidsoap retries a failed request after exactly
  10 s in every case is from e1's measured 10.1 s.
- T1's "one wrong duration_s" week is INFERRED from w1 and the heartbeat rule (watchdog restarts an episode that
  runs more than STALL_GRACE_S past its duration_s); not run as a week.
- macOS or Windows hosts; SELinux; the watchdog under systemd; a watchdog run as root beside an engine run as a user.

## 7. LEGEND

- Bumper: a short clip the engine plays between episodes (media/bumpers/).
- Count rule (recent floor): rule 6; an episode may not return until as many picks as fit in the window (the window
  divided by the middle episode length, at most half the library) have been made since it last aired.
- Cooldown window: hours that must pass before an episode may air again (`cooldown_hours`).
- EFFECTIVE_START: the SQL expression for the latest moment a pick may have started (its on-air report, or for an
  unreported pick the later of its planned start and the next reported airing).
- fix-clock: `scheduler.py fix-clock`, which shows history entries dated after the current clock and, with
  `--apply`, re-dates them to the current clock.
- Grace period: STALL_GRACE_S (default 300 s), how long past the expected sign of life the watchdog waits before
  calling the engine hung.
- Hang: the engine is running but has stopped asking for episodes; the watchdog restarts it.
- Hard link: a second directory entry for the same file on disk (same inode); unlike a symbolic link it is not a
  pointer and resolving the path does not reveal it.
- Heartbeat: the time by which the watchdog expects the engine's next pick or on-air report.
- Mutant: a copy of the code with one deliberate defect; a test suite should fail on it.
- On-air report: the engine running `scheduler.py aired ID` when an episode starts.
- READ / REPRODUCED: found by reading the code only / shown by running the named command.
- Repeated-hang alert: the alert this round added, sent when the watchdog has restarted a hung engine twice
  within 24 hours.
- Standby clip: media/standby.mp4, played when no episode is ready.
- Station: the folder holding one stream's config, catalog, library, media and state.
- timedatectl: the systemd tool that reports whether the clock is synchronized by network time.
