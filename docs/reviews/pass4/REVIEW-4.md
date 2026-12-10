# Playout 0.3 - fourth independent review (of the third round of fixes and of the whole)

- Work order: WO-26-12-09-reprise-cold-review-4. Reviewer: Claude Code, Opus 5.5 (claude-opus-5-5), on the review machine.
- Reviewed: commit affe0cd (main, HEAD), 2026-12-09, 08:12 to 08:57 EST. No tracked file was changed.
- My probes live in docs/reviews/pass4/probes/ and run from the repo root.
  Their temporary files go under docs/reviews/pass4/scratch/ and are removed on exit. The Docker ones (u2, u3, u6)
  use only the container name playout-review and remove it on exit; u3 and u8 need `bash scripts/dev/make_demo.sh`
  first. Run Docker probes one at a time.

## 1. VERDICT

Not today, but close, and closer than any round before. There is no CRITICAL or HIGH finding. Every one of T1
to T10, S4 and S7 is fixed for the case that was reported; the last round's HIGH (T2, a silent dead stream) is
closed: `run.sh` now refuses a station the engine cannot read at all, the watchdog alerts within minutes when
picks stop reaching the air, and a long run of failed picks no longer slows the scheduler (0.01 s after three
days, was 16 s). The unit tests are stable (20 of 20 runs), and every proof script passes, also from a fresh
clone. Two MEDIUM findings remain. U1 is new in this round: a library the host user reads through a group (the
usual shape of a shared media folder) goes on air with only the files the engine's container may open, and
nothing says so: `run.sh` prints no warning, the watchdog is silent, and the station airs 1 of 8 episodes over
and over (repeats inside the window). At the previous commit the same station got a warning naming each file.
U2 was there before: when the engine can play nothing while the scheduler still offers files (a disk returning
read errors, every file damaged), every failed pick is recorded as an airing that rests its file a full window
from a start up to 4 hours ahead, so a 20 to 60 minute spell of failures leaves 16 to 80 real repeats inside
the 96 h window over the following days, and the daily report during the spell claims 8,619 repeats with
nothing on air. What must change first: fix U1 (have `check --durations` list files the engine's user may not
open, and stop discarding the in-container summary), and either fix U2 or state it plainly as a known limit
with its consequence; correct the documents (U8: four statements are again stronger than the code). With those
done I would send it to a stranger, with U3 to U7 listed as known limits: each is a wrong or missing message in
an unusual situation, not a broken stream. As each round has shown, the fixes for U1 and U2 should get a short
independent read of their own, not a full new round.

## 2. EARLIER FINDINGS

Probes p* and l* are the first reviewer's (docs/reviews/probes/), q* the second's (docs/reviews/pass2/probes/), e1, e2, c1,
f1, g1, m1, w1 the third's (docs/reviews/pass3/probes/), u* mine (docs/reviews/pass4/probes/). All run at affe0cd.

| ID | Status | Evidence |
|---|---|---|
| T1 | PARTLY FIXED | `python3 docs/reviews/pass3/probes/w1_two_hangs_alert_flood.py`: `alerts sent: 2` (was 22), the hang alert at `hour 5.10`, `stable again` at `hour 9.60` (freezes at hours 1 and 4); freezes at 1 and 22: 2 alerts. `python3 docs/reviews/probes/p3_watchdog_silent_loop.py`: `69 restarts in 6 h, alerts sent: 6` and `51 ... 6`. `python3 docs/reviews/pass2/probes/q12_hang_after_each_restart_long_episodes.py`: 9, 7, 10, 9, 6 alerts for 20, 40, 55, 60, 90 min episodes. The flood is gone. But in a hang loop on a library of mixed lengths "stable again" is sent between hangs: U4. |
| T2 | FIXED (the fix introduced U1 and U3) | `bash docs/reviews/pass3/probes/e1_no_file_readable_starts_anyway.sh`: `host 'check': exit 2 : ... none of the 8 enabled episodes has its file in <tmp>/station/library (missing, or not readable by this user)`, `run.sh: exit 1` (was 0; the probe's later lines then error because no engine exists, as expected). `python3 docs/reviews/pass3/probes/e2_pick_time_when_nothing_airs.py`: one pick `0.01 s` at 25,920 unaired picks (was 16.36 s). The stall alert fires with the real engine (u2), and the report counts failed picks with nothing aired (u10: `8638 picked with no on-air report`). |
| T3 | FIXED | `bash docs/reviews/pass3/probes/f1_run_sh_swap.sh` case 2: `a container named playout-review-next exists and is not a leftover of this station (<tmp>/other true) ... (exit 1)`, other station's engine `running` before and after. Case 1 (failed create) unchanged: `nothing was changed (exit 1)`, same container id. Case 3 (two run.sh at once, 5 tries): one wins, the other stops at Docker's name conflict, nothing left over. |
| T4 | FIXED for the reported shapes (residual U6) | `bash docs/reviews/pass3/probes/g1_link_shapes.sh` cases b and c: host and container both `exit 2` with the same reason (`/station/store is a link written as an absolute path`; `climbs above the station folder`). `bash docs/reviews/pass4/probes/u6_link_walker_shapes.sh`: seven more shapes (a file named `..x.mp4`, a trailing slash, a chain of three links, `..` after a folder link with a decoy file at the lexical target, a station reached through a link above it, out and back by that link's name) give the same verdict on host and in the container, and the container opens the right file. One shape does not: U6. |
| T5 | FIXED | g1 case a: `inode numbers: 1391227 1391227`, `... is the same file as episode e1's, reached by another name or link`, `host check exit 2`. |
| T6 | FIXED | `python3 docs/reviews/pass3/probes/c1_fix_clock_apply_without_timedatectl.py`: `fix-clock --apply exit 2`, `next 40 picks: 0 re-aired inside the 24 h window` (was 4). `bash docs/reviews/pass4/probes/u11_fix_clock_timedatectl_fails.sh` (timedatectl present but `Failed to connect to bus`, exit 1): `fix-clock --apply: exit 2`, nothing changed. |
| T7 | FIXED (files the engine's user may not open are not listed: U1) | `bash docs/reviews/pass4/probes/u8_durations_lines.sh`: 7 damaged files and 1 wrong length give 8 lines, one per file, each with its own advice, then `8 of 8 enabled files have a problem (listed above); 1 of 8 can be read`, exit 2; all 8 damaged: exit 4, `0 of 8 can be read. With no readable file only the standby clip would air`. |
| T8 | FIXED (residual U5) | `bash docs/reviews/pass4/probes/u9_prep_start_shapes.sh`: a master whose picture starts at 3.0 s and sound at 0.0 s is refused with `the picture starts at 3.0 s and the sound at 0.0 s. Prep cannot line those up: export the master again`, exit 2, with and without `--accept-length`; nothing added. |
| T9 | FIXED | `python3 docs/reviews/pass3/probes/m1_extra_mutants.py`: `CAUGHT    simulate ignores the count rule: Ran 191 tests ... FAILED (failures=1)` (its other two mutants target code that no longer exists: `NOT APPLIED`). |
| T10 | PARTLY FIXED | The statements T10 listed are corrected (section 4). Four new statements are again stronger than the code: U8. |
| S4 | FIXED | `bash docs/reviews/pass2/probes/q3_same_file_two_spellings.sh`: `check exit 2` (`file 'e1.mp4' is already used by episode e1`); hard link: T5. |
| S7 | FIXED | `bash docs/reviews/pass2/probes/q11_station_path_shapes.sh` case e: `host check exit 2, in-container check exit 2`, both with `is a link written as an absolute path`; cases a to d pass both. The container now gives the real reason too. |

## 3. NEW FINDINGS

No CRITICAL or HIGH findings. 2 MEDIUM, 6 LOW.

| ID | Severity | File and line | What is wrong | Evidence | Suggested fix | Origin |
|---|---|---|---|---|---|---|
| U1 | MEDIUM | playout/scheduler.py:591 (os.access in present_episodes), :945-946 (check_durations measures only what present_episodes kept), :958-973 (cmd_check prints no summary when problems are found); scripts/run.sh:35-38 (inside() sends stdout to /dev/null), :45-53 | Files the engine's container may not open are now dropped by os.access before they are measured, so `check --durations` neither lists them nor counts them, and the only line that mentions them (the `check` summary "N enabled episodes have no file") is printed inside the container to stdout, which run.sh discards. The container runs with `--user uid:gid` and no supplementary groups, so a library the host user reads through a group (files of a "media" user, mode 640) is readable on the host and not in the engine. run.sh then starts with no warning, the host `check` and the watchdog say all 8 episodes are playable, and the engine airs the 1 file it can open again and again: repeats inside the window. README:93-96 says run.sh "lists every file the engine cannot read"; README:169 says "`check` reports how many". At dac4695 the same station got a warning naming every file. | REPRODUCED `bash docs/reviews/pass4/probes/u3_group_readable_library.sh` case A (7 of 8 demo files `12345:100 640`, the test user in group 100): `host 'check' ... exit 0 : ok: 8 playable episodes`, `run.sh: exit 0` printing only the ok line and `engine started as 'playout-review'`, `history after 60 s: 5 picks, 4 aired, distinct episodes aired: ['demo-episode-1']`, `engine log lines 'skipping ... not readable': 35`, `watchdog --once (host): exit 0 : 0 alerts`, `report: exit 1 : ... 1 distinct, 4 fallback picks ... 4 repeats inside the 0.02 h window`. Case B (all 8): `run.sh: exit 1` with the reason (correct). The same case A at dac4695 (a clone in scratch, same image): run.sh printed `demo-episode-2.mp4 cannot be read as a media file; ...` and the WARNING. | In check_durations, report every enabled file present_episodes drops ("may not be opened by the engine's user") as a problem, counted as unreadable for the exit 4 rule. In run.sh, show the in-container `check` summary instead of discarding it, or compare its playable count with the host's and warn when they differ. In the warning, say that the container has no supplementary groups. | INTRODUCED (os.access in this round; before it, ffprobe named each such file). |
| U2 | MEDIUM | playout/scheduler.py:623-651 (schedule_next records every pick), :44 and :634-636 (planned start up to 4 h ahead), :412-434 (an unreported pick counts from its planned start), :545-561 and :855-866 (the report counts unaired picks as airings) | When the engine can play nothing but the scheduler still offers files (files readable but not decodable: read errors on a failing disk, a library of damaged files), the engine asks every 10 s and each failed pick is recorded. Each rests its file a full window from a planned start that climbs to 4 hours ahead, so within minutes the whole library looks freshly aired. When the fault is fixed, every pick is a fallback for days and episodes that really aired come back well inside the window. The T2 alert now tells a person within minutes, but a fault found the next morning has already spent the window. During the spell the daily report shows nonsense: thousands of "episodes", hours scheduled far above 24 in a 24 h report, and thousands of "repeats" though nothing aired. AUDIT-0.3 section 8 lists this state as "history gains a failed pick every 10 seconds meanwhile" without the consequence. | REPRODUCED `python3 docs/reviews/pass4/probes/u7_failed_picks_spend_the_window.py` (real schedule_next and History, 200 one-hour episodes, 96 h window, 10 normal days, a spell of failed picks, 5 normal days): `0 min: 0 airings came back inside 96 h`; `20 min (120 picks): 80 airings came back inside 96 h (shortest gap 84.3 h), 96 fallback picks`; `30 min: 20 ... (shortest gap 24.5 h)`; `60 min (360 picks): 16 ... (shortest gap 16.0 h)`. REPRODUCED `python3 docs/reviews/pass4/probes/u10_report_during_stall.py`: `day of failures: last 24 h: 8640 episodes, 8640.0 h scheduled, 40 distinct, 8623 fallback picks, 0 fetched but never aired, 8638 picked with no on-air report, 8619 repeats inside the 24 h window`. | Stop a stall from spending the window: once STALLED_PICKS picks in a row have not aired, have `next` record further picks as dropped-on-arrival (or stop recording and hand out one probe pick every few minutes), and count an unreported pick that was followed by another pick within the retry delay from its pick time, not a full window from its planned start. Leave unaired picks out of the report's episode, hours and repeat numbers. At least, state the consequence in AUDIT section 8 and the README. | There before (failed picks were always recorded); the T2 fix made it visible but does not limit it. |
| U3 | LOW | playout/watchdog.py:58, :237-253; playout/scheduler.py:442-451; playout/watchdog.py:457 | The never-airing alert counts picks since the last on-air report. The engine fetches the next episode the moment the current one starts, and retries every 10 s past damaged files. Four damaged picks in a row then make 5 picks "since the last on-air report", the oldest from the start of the episode on air, and after the grace period the watchdog says "none has gone on air. The standby clip is carrying the stream" while an episode is airing; "Playout episodes are going on air again" follows at the next episode. `watchdog --once` exits 0 ("healthy") in the same check that sends that alert. By reading: a restart in a short stall drops the waiting picks, so the next check says "going on air again" while nothing airs. | REPRODUCED `bash docs/reviews/pass4/probes/u2_stall_alert_while_on_air.sh` (real engine; G1, G2 of 240 s; 4 damaged files join the catalog while G2 waits; STALL_GRACE_S=30 because the episodes are 4 minutes): history `3 d2 picked +0.0 s`, `4 d1 +10.2 s`, `5 d4 +20.3 s`, `6 d3 +30.4 s`, `7 g2 +40.5 s`, none aired; `what is on air now: g1 since 71 s, length 240 s`; `watchdog --once: exit 0` with `ALERT: Playout engine has asked for 5 episodes in a row and none has gone on air. The standby clip is carrying the stream.` | Count only picks made after the episode on air should have ended (its on-air time plus its duration), or require that no on-air report arrived for longer than the longest recent episode plus the grace period. Make `--once` exit 1 when it alerted. | INTRODUCED (T2 fix). |
| U4 | LOW | playout/watchdog.py:218-222 (_quiet_needed), :233-235 | "Stable again" waits 1.5 times the gap between the LAST TWO hangs. In a hang loop the gap follows the length of the episode that was on air, so on a library of mixed lengths (short episodes and long specials) a short gap is followed by a long one, and "stable again" is sent in between, every cycle. AUDIT T1: "so a slow hang loop is never called stable"; README:163 "One message when it has stayed up afterwards". The hang alerts still come, so the loop is reported; the "stable" messages tell the person otherwise between them. | REPRODUCED `python3 docs/reviews/pass4/probes/u4_slow_loop_mixed_lengths.py` (q12's model, real Watch, engine freezes after every restart, lengths alternating 25 and 150 min, 24 h): `15 hang restarts`, alerts alternate `has hung N times` and `stable again: no restart for 60 minutes` (hours 3.12, 4.63, 6.23, 7.75, ...), `'stable again' sent 7 times; followed by another hang restart: 6`. Lengths 150, 25, 25: 6 and 5. | Use the longest gap between hangs in the last day (or the longest episode in the catalog plus the grace period, which bounds how late a hang can be noticed) instead of the last gap. | INTRODUCED (T1 fix). |
| U5 | LOW | playout/prep.py:161 (`asetpts=PTS-STARTPTS` on each cut segment), :224, :240-245 | The new start check lets in masters whose picture and sound start up to 0.5 s apart. Without `--cut` the offset is kept. With `--cut` each segment's sound and picture are both reset to start at 0, so the sound is moved earlier by the offset for the whole prepared file (lip sync off by up to half a second; a sound lead of more than about 45 ms is noticeable). README's own example uses `--cut`. | REPRODUCED `bash docs/reviews/pass4/probes/u9_prep_start_shapes.sh` case 3/4 (sound starts 0.278 s after the picture): without a cut `prepared: video,0.000000,60.000000 audio,0.256000,59.737333` (offset kept); with `--cut 20 30`: `prepared: video,0.000000,50.000000 audio,0.000000,49.988000` (offset gone, sound early by 0.28 s). | In the cut path, shift the sound by the master's start difference (or reset both streams by the same offset, the earlier start) before trimming; or refuse `--cut` when the starts differ by more than a frame. | There before (the cut path); the new 0.5 s tolerance declares such masters fine. |
| U6 | LOW | playout/scheduler.py:679 (_link_problem normalizes the path lexically before walking), :729 and :734 | The walker starts from os.path.normpath of library_root plus the file, which removes `..` without following links, while stat, the hard-link check and the engine resolve the path physically. With `library_root: sub/../library` and `sub` a link to a folder, the walker checks a different file from the one the engine opens: the host check passes, and the container refuses with the wrong reason. AUDIT T4: "It is the one judge of where a catalog file leads, so host and container give the same answer." run.sh still refuses, so nothing bad airs. | REPRODUCED `bash docs/reviews/pass4/probes/u6_link_walker_shapes.sh` case g (`sub -> inner/deeper`; `inner/library/e1.mp4` an absolute link; a plain `library/e1.mp4` beside it): `host check exit 0: ok: 1 playable episodes`; `in-container check exit 2: ... none of the 1 enabled episodes has its file in /station/sub/../library`. | Walk the path as written (parts of library_root and the file, unnormalized) through the same loop, or refuse `..` in paths.library_root. | INTRODUCED in part (the walker is new; normalizing library_root was there before). |
| U7 | LOW | tests/test_review3.py:111-122; playout/scheduler.py:448-450 | No test sees a dropped pick in airing_stall: counting dropped picks (which would turn every engine restart into stall evidence) leaves all 191 tests passing. | REPRODUCED `python3 docs/reviews/pass4/probes/u5_extra_mutants.py`: `SURVIVED  airing_stall counts dropped picks: Ran 191 tests ... OK`; its other four mutants on this round's code are caught. | Add a history with a pick dropped by drop_unaired to test_history_counts_the_picks_since_the_last_airing. | INTRODUCED (new code, incomplete test). |
| U8 | LOW | docs/AUDIT-0.3.md:9-10, :102, :104; README.md:93-96, :163, :169 | The documents again claim more than is true: AUDIT verdict "What each reviewer found has been fixed" (T1 partly: U4); AUDIT T1 "a slow hang loop is never called stable" (U4) and "The S1 probe still shows an alert at every hang of a loop" (q12: 15 restarts, 7 alerts at 40 min episodes); AUDIT T4 "host and container give the same answer" (U6); README "lists every file the engine cannot read" and "`check` reports how many" (U1); README "Alert at the moment of a second hang ..., and at each further one" and "One message when it has stayed up afterwards" (q12, U4). | Section 4, each with its check. | Correct each statement; say what the fourth review found. | INTRODUCED (this round's documents). |

Checked and found sound (no finding): History.latest_starts gives the same answers as the old EFFECTIVE_START SQL
on 3,000 random histories with dropped picks, lost reports, rows without a file, equal times and reports earlier
than the planned start (u1: `answers that differ: 0`), and a pick on 300,000 rows takes 0.16 s with or without a
100,000-pick unaired run; unreported_count is 0 at start-up and on a normal day and counts failed picks when
nothing aired (u10, T2 tests); after an engine restart drop_unaired removes only picks from the last 6 hours, so a
long stall stays reported (u10: `airing_stall 6480`); os.access inside the container agrees with what the engine
can open (it runs as the same uid; u3 case B is refused for the right reason); `check --durations` exit 4 versus 2
and run.sh's three-way handling (u8, u3, e1); run.sh with another station's "-next" container, a failed create and
two concurrent starts (f1); fix-clock with an unknown clock state refuses `--apply` (c1, u11; its message says "no
timedatectl here" also when timedatectl exists but cannot answer, a wording slip only); prep refuses a late
picture and a late sound start with the real reason (u9); the unit tests are stable (20 of 20 runs, 191 each).

## 4. CLAIMS CHECKED

docs/AUDIT-0.3.md

| Claim | Result | How checked |
|---|---|---|
| Evidence measured on 15e355b; the commit after changes the documents and one thing in the code, W13 (:3-4) | TRUE (it also changes two mutant definitions in scripts/dev/mutants.py) | `git diff --stat 15e355b affe0cd`: README.md, docs/AUDIT-0.3.md, docs/BUILD-PLAN.md, playout/watchdog.py (_forget_old), scripts/dev/mutants.py. |
| "What each reviewer found has been fixed after that review" (:9-10) | FALSE in part | T1 PARTLY FIXED (U4), T10 PARTLY FIXED (U8). |
| "No review has yet come back clean"; "read its claims as claims"; never streamed to YouTube (:10-14) | TRUE | This review; nothing in the repo contacts YouTube except canned tests. |
| Unit tests 191 of 191, this machine | TRUE | 20 runs, `Ran 191 tests ... OK` each (t20). |
| Unit tests 191 of 191 in the engine image | TRUE | The image_tests command of all_checks.sh: `Ran 191 tests ... OK`. |
| Unit tests on Python 3.10: 187 pass, 4 skipped | COULD NOT CHECK as stated | test_py310.sh installs packages from the network. With the local python:3.10-slim image, the host's PyYAML mounted and no ffmpeg: `Python 3.10.22`, `Ran 191 tests ... OK (skipped=25)` (the ffmpeg tests skip). |
| Fuzz 600 runs, 0 with a problem | TRUE | `fuzz: 600 runs of 400 steps, runs with a problem: 0`. |
| Mutation check: 190 defects, 189 caught, 1 survived (W13) | PARTLY CHECKED | `mutants.py --list`: 190. Full run not repeated. `--only hangs`: 3 killed (the W13 pair included), `--only never-airing` 3, `--only unread` 3, `--only link` 7; 0 survived. |
| Demo 12 of 12, overlay on | TRUE | `run_demo.sh 100`: 12 PASS lines, `DEMO RUN: ALL PASS`. Overlay off not re-run. |
| Resilience 26 of 26; probes 24 of 24; live run 52 of 52 | TRUE | `RESILIENCE: ALL PASS` (26), `PROBES: ALL PASS` (24), `LIVE RUN: ALL PASS` (52). |
| Soak 13 of 13 | COULD NOT CHECK | Not in the work order's list. |
| T2: unreadable file treated as missing; run.sh refuses when none readable; alert after 5 picks; report counts with nothing aired; one-pass history; probe exit 1 and 0.01 s | TRUE | e1, e2, u2, u3 case B, u10, u1. The alert also fires when episodes are airing (U3). |
| T1: alert at the moment of a hang, not again without a new hang | TRUE | w1: 2 alerts. |
| T1: "so a slow hang loop is never called stable" | FALSE | u4 (U4). |
| T1: "The S1 probe still shows an alert at every hang of a loop" | FALSE | q12: 40 min episodes `15 restarts in 12 h, alerts sent: 7`; 20 min `27 ... 9`. |
| T3: refuses unless a stopped leftover of the same station; not in the unit tests | TRUE | f1 case 2; grep of tests/. |
| T4: walks one link at a time; refuses absolute links and steps above the station | TRUE | g1 b, c; u6 a to f2. |
| T4: "the one judge of where a catalog file leads, so host and container give the same answer" | FALSE | u6 case g (U6). |
| T5: files compared by what they are on disk | TRUE | g1 a. |
| T6: unknown is treated like not synchronized; looking is always allowed | TRUE | c1, u11; T6UnknownClockTests. |
| T7: every problem on its own line, advice that fits, a count of readable files | TRUE for files the scheduler may open | u8. Files the engine's user may not open are not listed (U1). |
| T8: refused up front with the real reason, no flag overrides it | TRUE | u9 case 1, with and without `--accept-length`. |
| T9: a test that fails without the count rule in simulate; the extra mutant is caught | TRUE | m1. |
| T10: corrected in place (verdict, S1, S3, S4, S7 rows, W6, W8) | TRUE | Read: S1 and S3 rows name T1 and T2, T7; S4 names T5; S7 names T4; W6 and W8 rewritten. New over-claims: U8. |
| W6: after the third review two second-round tests were replaced | TRUE | `git diff dac4695 HEAD -- tests/test_review2.py`: the unknown-clock test inverted, the run.sh wording test removed (its replacement is in test_review3.py). No other existing test file changed. |
| W8: history read in one pass | TRUE | e2; u1. |
| W11: the host check now treats unreadable files as missing | TRUE | e1 host check exit 2. |
| W12: the hourly rule speaks for a fast loop | TRUE | u5: the mutant that lets the hang alert speak in a fast loop is CAUGHT. |
| W13: one place forgets old hangs; both mutants caught; unit tests pass; full run not repeated | TRUE | Read watchdog.py:199-202; `--only hangs`; t20. |
| Known limit: two unrelated hangs give one alert at the second hang | TRUE | w1. |
| Known limit: picture and sound more than half a second apart are refused; prep does not line them up | TRUE, incomplete | u9. Under half a second, `--cut` shifts the sound (U5). |
| Known limit: every file damaged, a failed pick every 10 s | TRUE, incomplete | u7, u10: it also spends the window for days (U2). |
| O5: the third round had not been independently reviewed | TRUE | This review. |

README.md

| Claim | Result | How checked |
|---|---|---|
| Try it in ten minutes (:43-50) | TRUE | Fresh clone: unit tests 11 s, make_demo 21 s, run_demo 60 s; resilience 266 s. |
| Prep refuses a master whose picture and sound start more than half a second apart (:84-85) | TRUE | u9 cases 1 and 2. |
| run.sh "lists every file the engine cannot read or whose length is off" (:94-95) | FALSE for files the engine's user may not open | u3 case A (U1). TRUE for damaged files and wrong lengths (q8, u8). |
| "unless the engine can read none of the files: then it refuses" (:95-96, :103-105) | TRUE | e1, u3 case B. |
| Two ids may not name one file by spelling, link or hard link (:149-150) | TRUE | q3, g1 a. |
| Alert at the second hang inside a day "and at each further one" (:163) | FALSE when hangs come less than an hour after the last alert | q12 (40 min: 15 restarts, 7 alerts); u4 (lengths 150, 25, 25: 18 restarts, 12 hang alerts). |
| "One message when it has stayed up afterwards" (:163) | FALSE in a slow loop on mixed lengths | u4 (U4). |
| Episodes asked for but none gets on air: alert after 5 picks, hourly, recovery message, no restart (:164) | TRUE, and it also fires while an episode is airing | u2 (U3); T2NothingOnAirTests. |
| fix-clock refuses while the clock is not synchronized or the system cannot say (:168) | TRUE | c1, u11. |
| A file the engine's user may not open: "`check` reports how many" (:169) | FALSE when only the container cannot open it | u3 case A: host check `8 playable episodes`; the container's count is discarded by run.sh. |
| A damaged file is skipped, counted in the report, named by run.sh and check --durations (:170) | TRUE | q8, u8. |
| The watchdog "reports when no episode gets on air" (:208) | TRUE | u2 (and falsely while airing: U3). |
| run.sh refuses a station the engine's container "cannot use or cannot read" (:210-211) | TRUE when it can read none; FALSE when it can read some | u3 cases B and A. |
| Unit tests pass on Python 3.10, 3.13 and 3.14 (:213) | TRUE for 3.14 and 3.13; 3.10 PARTLY (without ffmpeg) | t20; image tests; the local 3.10 run above. |

## 5. WHAT I RAN

All from .. Docker runs strictly one at a time (one chained script for the
long ones, docs/reviews/pass4/scratch/docker_chain.sh, removed with the scratch folder).

| Command | Exit | Result |
|---|---|---|
| `bash docs/reviews/pass3/probes/t20_unit_tests_20_times.sh` | 0 | 20 of 20 runs `Ran 191 tests ... OK` (10.8 to 11.8 s); no test failed in any run. |
| `bash scripts/dev/make_demo.sh` | 0 | 8 episodes, loudness -15.96 to -16.05 LUFS (24 s). |
| `python3 docs/reviews/pass4/probes/u1_latest_starts_equiv.py` | 0 | 0 of 3,000 histories differ from the old SQL; 0.16 s per pick on 300,000 rows. |
| `bash docs/reviews/pass4/probes/u3_group_readable_library.sh` | 0 | Case A: run.sh 0, no warning, 1 of 8 episodes airs, repeats (U1). Case B: run.sh 1 with the reason. |
| u3 case A run from a clone at dac4695 (docs/reviews/pass4/scratch/old, same image; Dockerfile and liquidsoap unchanged since) | 0 | run.sh warned and named the unreadable files. |
| `bash docs/reviews/pass4/probes/u2_stall_alert_while_on_air.sh` | 0 | Stall alert while g1 is on air; `watchdog --once: exit 0` (U3). |
| `python3 docs/reviews/pass3/probes/w1_two_hangs_alert_flood.py` | 0 | 2 alerts per case (was 22). |
| `python3 docs/reviews/probes/p3_watchdog_silent_loop.py` | 0 | 69 and 51 restarts in 6 h, 6 and 6 alerts. |
| `python3 docs/reviews/pass2/probes/q12_hang_after_each_restart_long_episodes.py` | 0 | 9, 7, 10, 9, 6 alerts for 20, 40, 55, 60, 90 min. |
| `python3 docs/reviews/pass4/probes/u4_slow_loop_mixed_lengths.py` | 0 | "stable again" 7 and 6 times in 24 h, 6 and 5 followed by another hang (U4). |
| `python3 docs/reviews/pass3/probes/e2_pick_time_when_nothing_airs.py` | 0 | 0.00 to 0.01 s per pick up to 25,920 unaired picks. |
| `python3 docs/reviews/pass3/probes/c1_fix_clock_apply_without_timedatectl.py` | 0 | `--apply` exit 2; 0 of 40 re-aired. |
| `bash docs/reviews/pass4/probes/u11_fix_clock_timedatectl_fails.sh` | 0 | timedatectl present but failing: `--apply` exit 2, nothing changed. |
| `python3 docs/reviews/pass4/probes/u5_extra_mutants.py` | 0 | 1 of 5 SURVIVED (U7). |
| `python3 scripts/dev/fuzz.py` | 0 | `600 runs of 400 steps, runs with a problem: 0` (51 s). |
| `python3 docs/reviews/pass4/probes/u7_failed_picks_spend_the_window.py` | 0 | 16 to 80 real repeats inside 96 h after a 20 to 60 min spell of failed picks (U2). |
| `python3 docs/reviews/pass4/probes/u10_report_during_stall.py` | 0 | Stall day report: 8640 episodes, 8619 repeats; normal day clean (U2). |
| `bash docs/reviews/pass3/probes/e1_no_file_readable_starts_anyway.sh` | 0 | Host check 2, run.sh 1 (T2 fixed). |
| `bash docs/reviews/pass3/probes/f1_run_sh_swap.sh` | 0 | T3 refused; failed create changes nothing; concurrent starts harmless. |
| `bash docs/reviews/pass3/probes/g1_link_shapes.sh` | 0 | Hard link refused; cases b, c refused on host and in the container with the same reason. |
| `bash docs/reviews/pass2/probes/q3_same_file_two_spellings.sh` | 0 | `check exit 2`. |
| `bash docs/reviews/pass2/probes/q11_station_path_shapes.sh` | 0 | a to d pass both checks; e refused by both, same reason. |
| `bash docs/reviews/pass2/probes/q8_one_damaged_file_blocks_start.sh` | 0 | run.sh 0 with the one file named (it leaves playout-review; removed right after). |
| `bash scripts/dev/run_demo.sh 100` | 0 | `DEMO RUN: ALL PASS` (12 checks, 102 s). |
| `bash scripts/dev/resilience.sh` | 0 | `RESILIENCE: ALL PASS` (26 checks, 266 s). |
| `bash scripts/dev/audit_probe.sh` | 0 | `PROBES: ALL PASS` (24 checks, 103 s). |
| `bash scripts/dev/live_run.sh` | 0 | `LIVE RUN: ALL PASS` (52 checks, 359 s). |
| `git clone` into docs/reviews/pass4/scratch/clone, then the unit tests, `make_demo.sh`, `run_demo.sh 60` there | 0, 0, 0, 0 | Clone at affe0cd; `Ran 191 tests ... OK`; demo built (21 s); `DEMO RUN: ALL PASS` (12 checks); `git status --short --ignored` shows only demo/ and __pycache__/. |
| `bash docs/reviews/pass4/probes/u6_link_walker_shapes.sh` | 0 | 8 shapes; 7 agree with the container, case g does not (U6). |
| `bash docs/reviews/pass4/probes/u8_durations_lines.sh` | 0 | 8 lines, exit 2; all damaged exit 4 (T7 fixed). |
| `bash docs/reviews/pass4/probes/u9_prep_start_shapes.sh` | 0 | Late picture and late sound refused; 0.28 s offset kept without a cut, removed (sound shifted) with `--cut` (U5). |
| `python3 scripts/dev/mutants.py --list` | 0 | `mutants: 190  not applicable: 0`. |
| `python3 scripts/dev/mutants.py --only hangs` (twice), `--only never-airing`, `--only unread`, `--only link` | 0 each | 3, 3, 3, 3, 7 killed; 0 survived. |
| `python3 docs/reviews/pass3/probes/m1_extra_mutants.py` | 0 | simulate mutant CAUGHT; two NOT APPLIED (code gone). |
| Engine-image unit tests (the image_tests command of all_checks.sh) | 0 | `Ran 191 tests ... OK`. |
| `docker run ... python:3.10-slim` with the repo copied inside, the host's PyYAML mounted read-only, `python -m unittest discover -s tests` | 0 | `Python 3.10.22`, `Ran 191 tests ... OK (skipped=25)`. |
| `git diff dac4695 HEAD` (code, tests, docs), `git diff --stat 15e355b affe0cd`, `git diff 15e355b affe0cd -- playout/ scripts/dev/mutants.py` | 0 | Read in full; findings above. |
| `git status --short`; `docker ps -a` filtered to playout names | 0 | No modified tracked file; nothing new outside docs/reviews/ and demo/ (both ignored); no playout container left. |

## 6. WHAT I DID NOT CHECK

- Anything against YouTube, real episode masters (interlaced, HDR, several sound tracks) and multi-day runs.
- The full mutation run (about 40 minutes); I ran the mutants for this round's rules and five of my own.
- Python 3.10 with ffmpeg as test_py310.sh does it (it needs the network); the soak; `run_demo.sh 100 0`
  (overlay off); all_checks.sh as one run.
- U2 on a real disk with read errors: u7 simulates the engine's failed picks through the real scheduler; the
  10 s retry rate is the one e1 and u2 measured with the real engine. Whether a failing disk lets is_file and
  os.access succeed while reads fail depends on the disk; damaged files (u2, u8) do.
- U3 with the default 300 s grace: u2 uses 30 s and 4-minute episodes; with 300 s the same alert needs an
  episode longer than about 6 minutes, which every real episode is (by reading the condition at watchdog.py:242).
- U3's "going on air again" after a restart during a short stall is from reading and from u10's numbers, not run.
- Network mounts, ACLs and SELinux for os.access; a watchdog run as root beside an engine run as a user (by
  reading, a root watchdog would see every file as readable).
- A killed run.sh at each step (by reading: every interruption leaves either the old engine running or a stopped
  "-next" leftover of the same station, which the next run.sh removes; between removing the old engine and the
  rename the watchdog sees no container and sends the DOWN alert after 3 checks).
- macOS or Windows hosts; the watchdog under systemd.

## 7. LEGEND

- Bumper: a short clip the engine plays between episodes (media/bumpers/).
- Count rule (recent floor): rule 6; an episode may not return until as many picks as fit in the window have
  been made since it last aired, at most half the library.
- Cooldown window: hours that must pass before an episode may air again (`cooldown_hours`).
- Damaged file: a library file that can be opened but not decoded as media.
- Dropped pick: a pick the engine fetched but never played before it restarted; marked by `engine-start`.
- EFFECTIVE_START: the old SQL expression for the latest moment a pick may have started, replaced in this round by
  History.latest_starts.
- Fallback pick: the pick made when no episode has rested a full window; the longest-rested one airs.
- Grace period: STALL_GRACE_S (default 300 s), how long past the expected sign of life the watchdog waits.
- Hang: the engine is running but has stopped asking for episodes; the watchdog restarts it.
- Hard link: a second directory entry for the same file on disk (same inode).
- Lexical versus physical path: a path tidied as text (".." removes the folder before it) versus the path the
  operating system follows (".." after a link goes to the parent of the link's target).
- Mutant: a copy of the code with one deliberate defect; a test suite should fail on it.
- On-air report: the engine running `scheduler.py aired ID` when an episode starts.
- os.access: the operating system's answer to "may this user read this file".
- Planned start: the start time the scheduler records at a pick, up to 4 hours ahead.
- READ / REPRODUCED: found by reading the code only / shown by running the named command.
- Stall (never-airing state): picks keep being made and none goes on air; STALLED_PICKS (5) of them, the oldest
  older than the grace period, raise the watchdog's alert.
- Standby clip: media/standby.mp4, played when no episode is ready.
- Station: the folder holding one stream's config, catalog, library, media and state.
- Supplementary group: an extra group a user belongs to besides the primary one; `docker run --user uid:gid`
  gives the container's process none of them.
- Walker: _link_problem, which follows a catalog file's path one link at a time as the container would.
