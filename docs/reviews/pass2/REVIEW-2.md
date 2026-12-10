# Playout 0.3 - second independent review (of the fixes and of the whole)

- Work order: WO-26-12-08-reprise-cold-review-2. Reviewer: Claude Code, Opus 5.5 (claude-opus-5-5), on the review machine.
- Reviewed: commit bcf444e (main, HEAD), 2026-12-09, 00:00 to 00:31 EST. No tracked file was changed.
- My probes live in docs/reviews/pass2/probes/ and run from the repo root.
  The Docker ones (q5, q8, q10, q11, q14) need `bash scripts/dev/make_demo.sh` first and use only the container
  name playout-review (q9, q10) or none; none leaves a container behind. Run Docker probes one at a time.

## 1. VERDICT

Not yet, but close. The fixes are real: 12 of the 15 first-review findings are fixed and I could not break them
(every repo proof passes at HEAD: 146 tests, 147 of 147 mutants, fuzz 0 of 600, demo, resilience, probes, live run,
fresh clone). Three are only partly fixed (R1, R9, R10), and the fixes added defects of their own. The one that matters most
is the watchdog again: its new restart-loop alert needs 3 restarts inside one hour, but a hung engine is only
detected one episode length plus 5 minutes after its last sign of life. On a library of hour-long episodes (The Why
Files) an engine that hangs again after every restart is restarted about once an hour forever and nobody is told
(S1, reproduced with the real Watch class: 10 restarts in 12 h, 0 alerts, with 60-minute episodes). Before sending:
fix S1; make `fix-clock` refuse to run on an unsynchronized clock (S2: the alert tells people to run it, and run
under a wrong clock it silently erases the whole window); stop one unreadable library file from blocking every
start through run.sh, or say so in the README (S3); and correct the documents (R9, section 4: AUDIT-0.3 says the
proofs were re-run on the final commit and that nothing bench-provable is open; neither is true). The LOW findings
(S4 to S7) and the R10 residual can follow in a point release.

## 2. FIRST-REVIEW FINDINGS

Probes p* and l* are the first reviewer's (docs/reviews/probes/), q* are mine (docs/reviews/pass2/probes/). All run at HEAD.

| ID | Status | Evidence |
|---|---|---|
| R1 | PARTLY FIXED | `python3 docs/reviews/probes/p3_watchdog_silent_loop.py` now prints `69 restarts in 6 h, alerts sent: 6` and `51 restarts in 6 h, alerts sent: 6` (was 0 and 0). Live run step f reports a Docker crash loop. But the hour-long window cannot see a loop slower than 3 per hour, which is every loop on episodes over about 25 minutes: see S1. |
| R2 | FIXED | `bash docs/reviews/probes/l1_outside_paths.sh`: host check now `exit 2` with `paths.library_root must be relative to the station folder`. Variations (q11): a station reached through a symlink, a path with spaces and non-ASCII letters, `library_root: library/../library`, and a relative link to a file inside the station are all accepted on the host and inside the container. One wrong refusal message: S7. |
| R3 | FIXED | `bash docs/reviews/probes/l3_empty_key.sh`: `STREAM_KEY is empty or missing`, `run.sh exit 1`; with no container the watchdog sends the DOWN alert. Docker's own restarts are counted (live run step f). q9 shows `docker restart` and `docker stop` plus `start` leave .RestartCount at 0, so the watchdog's own restarts are not counted twice. |
| R4 | FIXED | `bash docs/reviews/probes/p4_watchdog_crash.sh`: three runs, `traceback 0` each (was 1 each). |
| R5 | FIXED | `python3 docs/reviews/probes/p6_watchdog_frozen_with_typo.py` still prints `restarts 0` because it builds Watch without the new picks_blocked input, whose default is "blocked" (watchdog.py:97). With the real input, live run step d passes: `the hang is still noticed and the engine restarted` during a catalog typo. |
| R6 | FIXED (renamed id) | `bash docs/reviews/probes/p2_id_rename.sh`: pick 3 is still e1.mp4 (a 2-episode library forces it) but now as `cooldown_exhausted`, and the report says `1 repeats inside the 96 h window`, exit 1 (was normal, 0, 0). The file is compared as typed, so another spelling of the same file still bypasses it: S4. |
| R7 | FIXED | `python3 docs/reviews/probes/p1_window_breach.py` part B: `X is drawn for 0 of 100 seeds`, then the probe itself stops with IndexError at line 77 because it expects a seed that draws X; that is the fix showing. Part A: 0 of 400 at 30 s and 300 s bumpers. Fuzz with 300 s bumpers and no tolerance: 0 of 600. By reading, EFFECTIVE_START is MAX(planned start, next reported airing) for an unreported pick, so it is never earlier than the old rule (scheduler.py:66-69). |
| R8 | FIXED | `bash docs/reviews/probes/p5_prep_edges.sh`: cut past the end `prep exit 2` (both cases); short sound now `video,12.000000 audio,11.989000`. Live, `bash docs/reviews/probes/l2_names_and_short_sound.sh`: the short-sound episode's slot is `13.9` s of `14.0`. Variations (q6): a normal 60 s master keeps its full length (60.000 picture, 59.982 sound), a cut to the very end works, VFR, MKV with no per-stream length, and sound 0.6 s longer are all prepared correctly. Residual: the 1 percent length tolerance passes a master that lost its last seconds: S6. |
| R9 | PARTLY FIXED | AUDIT-0.3 names the commit its numbers come from (1e08d7c; I confirmed 143 tests and 141 mutants there in a clone), but line 19 says "the full run will be repeated on the final commit" while line 154 says "Every proof was re-run from scratch on the final commit". AUDIT-0.3:5-7 and BUILD-PLAN.md:5 say every finding is fixed and nothing bench-provable is open; S1 to S3 are bench-provable. See section 4. |
| R10 | PARTLY FIXED | The guard works when the clock is more than 5 minutes behind the newest history entry (q2 first line: `next exit 2`). It cannot see a clock that is behind real time but after the newest entry, the usual shape after the machine was off with a dead clock battery (systemd sets the clock to no earlier than its last saved time). Then only the recent floor protects, and 20 picks is far short of a 96 h window: `python3 docs/reviews/pass2/probes/q1_clock_behind_but_after_history.py` prints `clock guard fired at boot: 0 of 200 runs`, `a boot-time episode re-aired inside the 96 h window (real time): 138 of 200 runs`, `runs where the scheduler's own report counted a repeat: 0 of 200` (200 one-hour episodes, off 5 days). Suggested: size the floor in picks to the window (cooldown_hours divided by the median episode length, capped at the library size minus one) instead of a quarter of the library with a cap of 20, and have can_pick refuse until the OS reports the clock synchronized. The first reviewer's p8 still prints its original outcome because its library has 2 episodes (floor 0), which AUDIT-0.3 states. |
| R11 | FIXED | README.md Day to day: "Stop the watchdog first, then docker stop playout." |
| R12 | FIXED | Live run step e: `a second station under the same container name is refused`, `the engine on air was not touched by any of it`. |
| R13 | FIXED | README.md:37: "at least 8 Mbps"; 6000 + 160 kbps is 6.16 Mbps. |
| R14 | FIXED | l2 prints `episode-special-n-2` for the accented name. |
| R15 | FIXED | resilience.sh:31 runs the watchdog with `STALL_GRACE_S=15`; the demo has a bumper and run_demo checks it (`PASS  bumpers played between episodes (7)`); tests/test_pass3.py SimulatedEngine has BUMPER_S 300 and no tolerance. |

## 3. NEW FINDINGS

No CRITICAL findings. 1 HIGH, 2 MEDIUM, 4 LOW.

| ID | Severity | File and line | What is wrong | Evidence | Suggested fix | Origin |
|---|---|---|---|---|---|---|
| S1 | HIGH | playout/watchdog.py:47-48, :176-190 (loop window), :63-66 and :155-158 (grace resets failures) | The restart-loop alert needs 3 restarts inside RESTART_WINDOW_S (1 h). A hang is only called one episode length plus STALL_GRACE_S (5 min) after the last sign of life, so an engine that hangs again after every restart is restarted every (episode + about 5 min). For episodes of about 25 minutes or more that is never 3 an hour (3 an hour needs a restart at least every 30 minutes), and the DOWN alert never fires either (each restart is followed by an OK check in the grace period). The engine is restarted forever, the stream is frozen nearly all the time, and nobody is told. README.md:12 and :155 promise an alert. One plausible cause is a host too slow to encode in real time (INFERRED: each episode then takes longer than its duration_s and is cut off near its end, once per episode). | REPRODUCED `python3 docs/reviews/pass2/probes/q12_hang_after_each_restart_long_episodes.py` (real Watch, assess and History.heartbeat; engine picks 20 s after each start and freezes at 60 s; 12 h): `episodes  20 min:  27 restarts in 12 h, alerts sent: 9`, `episodes  40 min:  15 restarts in 12 h, alerts sent: 0`, `episodes  60 min:  10 restarts in 12 h, alerts sent: 0, stream frozen for about 11.8 of 12 h`, `episodes  90 min:   7 restarts in 12 h, alerts sent: 0`. | Alert on progress, not on a fixed hour: for example alert when two hang restarts in a row happen with no new on-air report between them (history already records aired_at), or size the window to RESTARTS_BEFORE_ALERT x (longest enabled episode + STALL_GRACE_S). Add a test with 60-minute episodes. | There before (R1); the fix does not reach it. |
| S2 | MEDIUM | playout/scheduler.py:430-440 (redate_future), :876-885 (cmd_fix_clock), :577-579 (the message that names it) | `fix-clock` re-dates every entry picked after the current clock to the current clock, with no check that the clock is right. The wrong-clock alert, which the watchdog repeats hourly, tells the reader to run it. Run while the clock is BEHIND (the case the guard exists for: dead battery, no time sync yet), it moves the whole window's history into the past; once the clock is corrected, recently aired episodes look rested and air again as normal picks, and `report` cannot see it. | REPRODUCED `python3 docs/reviews/pass2/probes/q2_fix_clock_with_wrong_clock.py` (real CLI, only time.time replaced; 40 one-hour episodes, 24 h window): `clock 30 days behind: next exit 2`, `fix-clock exit 0: the clock reads 2026-12-16 03:00; 40 history entries dated after that were re-dated to it`, then `next 40 picks: 5 re-aired inside the 24 h window, e.g. e29 after 22.0 h, e01 after 14.0 h, e23 after 12.0 h`, and the report `0 repeats inside the 24 h window (exit 0)`. | Refuse unless the OS reports the clock synchronized (`timedatectl show -p NTPSynchronized --value` is yes), or require an explicit flag; print the newest entry, the clock and how far entries will move before changing anything. Reword the alert to say "only if the clock is right AND was ahead". | INTRODUCED (W1 fix). |
| S3 | MEDIUM | scripts/run.sh:35-38; playout/scheduler.py:834-865 | run.sh now runs `check --durations` inside the container at every start, and that check fails the whole station if any one enabled file cannot be measured (or any one duration is off by more than 2 s or 2 percent). The engine itself skips such a file and keeps streaming, and the README says "A damaged library file does not stop the stream" (README.md:202, :161). Through run.sh it now stops the stream from being started at all: after an upgrade, a config or .env change, or `docker rm`. | REPRODUCED `bash docs/reviews/pass2/probes/q8_one_damaged_file_blocks_start.sh` (copy of demo/, one file damaged exactly as audit_probe.sh P7 damages it): `host 'check': exit 0`, `host 'check --durations': exit 2 : ... demo-episode-3.mp4 is not a readable media file`, `run.sh: exit 1 : ... the engine's container cannot use this station (reason above); the stream was not started`. | In run.sh keep the container check strict for reachability, but make per-file duration problems warnings that name the files (fail only when no enabled file is playable), or make the README say plainly that run.sh refuses a station with any damaged or mis-timed file. | INTRODUCED. |
| S4 | LOW | playout/scheduler.py:214-218 (duplicate check), :425-428 (last_played_files), :518 (report key) | File identity is the file name exactly as typed. "e1.mp4" and "./e1.mp4" (or "x/../e1.mp4", or a link inside the library) are one file under two spellings: `check` passes, both ids are rested separately, the file airs twice inside the window as normal picks, and the report counts no repeat. README.md:142: "The same file under a new id is the same episode." | REPRODUCED `bash docs/reviews/pass2/probes/q3_same_file_two_spellings.sh` (ids e1 "e1.mp4" and e1-encore "./e1.mp4", plus e2, e3; 96 h window): `check exit 0`, 4 picks, `times library/e1.mp4 aired: 2 (all inside one 96 h window)`, report `0 fallback picks ... 0 repeats`, `report exit 0`. | Key on the resolved path relative to library_root (resolve links, normalize) in parse_catalog's duplicate check, in the history file column and in the report. | There before (the duplicate check); the R6 fix inherits it. |
| S5 | LOW | scripts/run.sh:46 then :48-50 | run.sh removes the engine that is on air before it creates the new one, and the new `docker run` now carries `--log-opt max-size/max-file` with no `--log-driver`. Those options exist only for the json-file and local drivers; on a Docker daemon whose default driver is journald, `docker run` fails, and the station is left with no engine at all. Any other create failure has the same effect. | REPRODUCED (driver behavior) `bash docs/reviews/pass2/probes/q14_log_opts_need_json_file_driver.sh`: `docker run with journald and run.sh's log options: exit 125: docker: Error response from daemon: unknown log opt 'max-file' for journald log driver`, `the same with json-file: exit 0`, `run.sh order: 46 (remove the old engine) before 48 (create the new one)`. This machine's default is json-file; that some distribution packages default to journald is LIKELY, not checked. | Pass `--log-driver json-file` (or `local`) explicitly. Create the new container first (`docker create` under a temporary name), and only then remove the old one and rename and start the new. | INTRODUCED (log cap); the order was there before. |
| S6 | LOW | playout/prep.py:243-248 | The new length check allows the prepared file to differ from the expected length by max(1 s, 1 percent), which is 36 s per hour of episode. A master that lost its last seconds (a copy or export cut short) still declares its full length; ffmpeg decodes what is there and exits 0; the shortened file passes with no note, and its ending is silently gone. | REPRODUCED `bash docs/reviews/pass2/probes/q13_truncated_master_passes.sh` (600 s MKV master, last 0.7 percent of bytes missing): `master header says: 600.023000 s`, `picture actually present: 14894 frames at 25 fps (600 s would be 15000)`, `prep exit 0: ready: cut-short  9.9 min`, `library file streams: video,595.733333 audio,595.747000`. With 1.3 percent missing it is refused (7.7 s short of 600). | Compare with a 1 s absolute tolerance (the first review's suggestion), or at least print a note whenever the difference is over 1 s. | INTRODUCED (the tolerance is new). |
| S7 | LOW | playout/scheduler.py:620-625, :651-654; scripts/run.sh:35-38 | A library file that is an absolute link to another file inside the station passes the host `check`, then the in-container check refuses it with "no links leading outside", although the link stays inside. The refusal is correct (inside the container the absolute host path does not exist), the reason given is wrong, and the host check that the README tells people to run disagrees with run.sh. | REPRODUCED `bash docs/reviews/pass2/probes/q11_station_path_shapes.sh` case e: `host check exit 0, in-container check exit 2`, `episode demo-episode-1: file 'demo-episode-1.mp4' must be a relative path that stays inside the station folder (no absolute paths, no links leading outside)`. Cases a to d pass both checks. | In check_station, refuse a link whose target is written as an absolute path, with that reason ("use a relative link"), so the host check agrees with the container. | INTRODUCED. |

Checked and found sound (no finding): EFFECTIVE_START is quick on 100,000 rows (`python3 docs/reviews/pass2/probes/q4_effective_start_speed.py`:
every pick reported 0.13 s, 1 in 25 unreported 0.12 s; the old query 0.02 s). Its cost grows with the square of a run of
unreported picks at the end of history (2,000: 0.22 s, 10,000: 2.57 s, 20,000: 10.97 s); 20,000 hourly picks is about
2.3 years of reports failing while the daily report flags them, so I do not count it. `check --durations` on 300
files: 8.9 s on the host, 15.0 s in the engine image (`bash docs/reviews/pass2/probes/q5_durations_300_files.sh`). The
stream key did not appear in the engine log during 25 s of failed connections (`bash docs/reviews/pass2/probes/q10_key_in_log_on_failure.sh`:
`lines containing the key: 0`). The engine still works under the dropped privileges, pid limit and log cap: overlay
font, history writes and RTMP output all pass in the live run. The wrong-clock message does not change while picks are
blocked (it names the newest pick, which cannot move), so it does not flood alerts.

## 4. CLAIMS CHECKED

README.md

| Claim | Result | How checked |
|---|---|---|
| "says so when the engine keeps failing" (:12); "Alert once 3 restarts were needed inside an hour" (:155) | TRUE for crash loops and short episodes; FALSE for an engine that hangs after each restart on episodes over about 25 min | live run f; q12 (S1). |
| Status 0.3, tested on generated clips only, never against YouTube | TRUE | Read; nothing in the repo talks to YouTube except canned tests. |
| Upload at least 8 Mbps; stream about 6.2 Mbps; about 2 TB a month | TRUE | 6000 + 160 kbps = 6.16 Mbps; x 30 days / 8 = 2.0 TB. |
| About 2.7 GB per library hour | TRUE (about 2.8) | (6000 + 192) kbps x 3600 / 8 = 2.79 GB. |
| Try it in ten minutes | TRUE on this box | make_demo 16 s, run_demo 102 s, resilience 267 s, tests 7 s. |
| all_checks.sh takes about 50 minutes | COULD NOT CHECK as one run | Its parts, run separately without the Python 3.10 part, took about 33 minutes (mutants 17 min 15 s). |
| Prep refuses a cut past the end | TRUE | p5 (both exit 2). |
| "a prepared file that came out the wrong length is never added to the library" (step 2) | FALSE as stated | Up to 1 percent short passes: q13 (S6). |
| `run.sh` runs `check --durations` at every start | TRUE | run.sh:35-36; q8. |
| Rename an id: "The cooldown follows the file" | TRUE for a rename | p2. Another spelling of the same file is not followed: q3 (S4). |
| "The same file under a new id is the same episode" (:142) | FALSE for a different spelling of the same file | q3 (S4). |
| Rule 6: the floor "protects the window if the machine's clock was wrong for a while" (:130-132) | FALSE beyond the last 20 picks | q1: 138 of 200 runs re-air a boot-time episode inside 96 h. |
| No pick while the clock reads earlier than the newest history entry | TRUE beyond 5 minutes (CLOCK_SLACK_S) | q2 first line `next exit 2`; scheduler.py:572-579. |
| "If it ran ahead and is right now, run fix-clock" | TRUE as instructions; the command does not check the condition | q2 (S2). |
| Stop the watchdog first, then docker stop | TRUE | Order is right (R11); live run 3a shows the other order restarts it. |
| Typo in catalog: keeps airing, watchdog still restarts a hang | TRUE | live run d. |
| History damaged: standby, alert, watchdog keeps running | TRUE | p4; R4DamagedHistoryTests. |
| "A damaged library file does not stop the stream" (:202, :161) | TRUE while running; FALSE for a start through run.sh | audit_probe P7 PASS; q8 (S3). |
| run.sh refuses an empty key, a station the container cannot use, a second station | TRUE | l3, l1, live run e. |
| Joins with no gaps, decode errors or dropouts, with bumpers | TRUE | run_demo 100 (12 PASS), l4 (bumper rotation, 7 episodes, 0 repeats). |
| The scheduler holds the window across hundreds of simulated engine lives | TRUE for what the simulation models | fuzz 0 of 600; it never models a wrong clock (q1, q2 do). |
| Unit tests pass on Python 3.10, 3.13 and 3.14 | TRUE for 3.14 and the engine image; 3.10 COULD NOT CHECK | 146 OK on the host and in the image; test_py310.sh needs the network to install packages. |

docs/AUDIT-0.3.md and docs/BUILD-PLAN.md

| Claim | Result | How checked |
|---|---|---|
| "All 15 are fixed" (AUDIT:5); "every finding has been fixed" (BUILD-PLAN:5) | FALSE | R1 and R10 PARTLY FIXED (section 2). |
| "Nothing that can be fixed or proven on a test bench is known to be open" (AUDIT:6-7) | FALSE | S1 to S7 were all reproduced on this bench. |
| Section 1 measured on 1e08d7c: 143 tests, 141 mutants | TRUE | Clone at 1e08d7c: `Ran 143 tests ... OK`, `mutants.py --list`: 141. |
| HEAD: 146 tests, 147 mutants listed | TRUE | `Ran 146 tests`; my full run `mutants: 147  killed: 147  survived: 0`. |
| "the full run will be repeated on the final commit" (:19) and "Every proof was re-run from scratch on the final commit" (:154) | FALSE together; one of them is wrong | The two lines contradict; section 1 is explicitly from 1e08d7c. I re-ran every part except the 3.10 tests, soak and overlay off at bcf444e: all pass. |
| Fuzz 600 runs, 0 problems | TRUE | fuzz.py at HEAD. |
| Demo 12 of 12, overlay on | TRUE | run_demo.sh 100. Overlay off: COULD NOT CHECK (not run). |
| Resilience 26 of 26; probes 24 of 24; live run 37 of 37 | TRUE | Ran each at HEAD. |
| Soak 13 of 13 | COULD NOT CHECK | Not run (not in the WO list). |
| R1 probe "0 alerts in 6 hours before, 6 after" | TRUE | p3: 6 and 6. |
| R2 "host check now exits 2 with the reason"; R3 "run.sh exits 1"; R4 "3 runs, 0 tracebacks" | TRUE | l1, l3, p4. |
| R6 "Probe: the renamed file is no longer picked" | FALSE as written | p2 pick 3 is still e1.mp4 (forced by the 2-episode library); what changed is the reason (cooldown_exhausted) and the report (1 repeat, exit 1). |
| R7 "drawn for 0 of 100 seeds"; fuzz with 300 s bumpers, no tolerance, 0 of 600 | TRUE | p1 part B; tests/test_pass3.py diff; fuzz. |
| R8 "both bad cuts exit 2", short sound 12.0 / 12.0, on air 13.8 s of 14.0 | TRUE | p5 (12.000 / 11.989); l2 slot 13.9 of 14.0. |
| R10 "with 8 episodes the recently aired ones are picked for 0 of 40 seeds" | TRUE by construction, count COULD NOT CHECK | With 8 episodes the floor is 2, so the last 2 cannot be drawn; the claim covers only the next pick, see q1. |
| R14 probe `episode-special-n-2` | TRUE | l2. |
| R15 three checks made able to fail | TRUE | resilience.sh:31, run_demo bumper check, test_pass3 diff. |
| W2 the wrong-clock message never changes | TRUE | Read: it names MAX(picked_at), which cannot change while picks are blocked. |
| W6 "the only test changed to fit new behavior" | TRUE | `git diff b60c198 HEAD -- tests/`: the other edit to an old test (test_pass3 SimulatedEngine) makes it stricter. |
| W8 "60,000 rows with one report in 25 lost are read in under a second" | TRUE | q4: 100,000 rows, 0.12 s for a whole `next`. |
| Docker log capped at 3 files of 10 MB | TRUE on json-file daemons | run.sh:50; fails outright on journald (S5). |
| Cover-art master "LIKELY refused by the length check" | COULD NOT CHECK | ffmpeg's MP4 muxer would not write the picture as the first video stream; with it second, prep used the real video (q6 case g). |
| `check --durations` allows 2 s or 2 percent | TRUE | scheduler.py:859. |

## 5. WHAT I RAN

All from .. Docker runs strictly one at a time (two serial chains).

| Command | Exit | Result |
|---|---|---|
| `python3 -m unittest discover -s tests` | 0 | Ran 146 tests, OK (6.7 s). |
| `python3 scripts/dev/fuzz.py` | 0 | fuzz: 600 runs of 400 steps, runs with a problem: 0 (43 s). |
| `python3 scripts/dev/mutants.py` | 0 | mutants: 147 killed: 147 survived: 0 could not apply: 0 (17 min 15 s). |
| `bash scripts/dev/make_demo.sh` | 0 | 8 episodes plus standby and bumper (16 s). |
| `bash scripts/dev/run_demo.sh 100` | 0 | DEMO RUN: ALL PASS, 12 checks (102 s). |
| `bash scripts/dev/resilience.sh` | 0 | RESILIENCE: ALL PASS, 26 checks (267 s). |
| `bash scripts/dev/audit_probe.sh` | 0 | PROBES: ALL PASS, 24 checks (103 s). |
| `bash scripts/dev/live_run.sh` | 0 | LIVE RUN: ALL PASS, 37 checks (266 s). |
| engine-image unit tests (the image_tests command from all_checks.sh) | 0 | Ran 146 tests, OK. |
| `python3 docs/reviews/probes/p1_window_breach.py` | 1 | Part A 0 of 400 twice; part B `X is drawn for 0 of 100 seeds`, then IndexError (the probe needs a seed that draws X). |
| `bash docs/reviews/probes/p2_id_rename.sh` | 0 | Pick 3 e1.mp4 as cooldown_exhausted; report 1 repeat, exit 1. |
| `python3 docs/reviews/probes/p3_watchdog_silent_loop.py` | 0 | 69 and 51 restarts, 6 and 6 alerts. |
| `bash docs/reviews/probes/p4_watchdog_crash.sh` | 0 | 3 runs, traceback 0. |
| `bash docs/reviews/probes/p5_prep_edges.sh` | 0 | Bad cuts exit 2; short sound padded to 11.989 s. |
| `python3 docs/reviews/probes/p6_watchdog_frozen_with_typo.py` | 0 | Original outcome (probe lacks the picks_blocked input). |
| `python3 docs/reviews/probes/p8_clock_jump.py` | 0 | Original outcome (2-episode library, floor 0). |
| `bash docs/reviews/probes/l1_outside_paths.sh` | 0 | Host check exit 2 with the reason. |
| `bash docs/reviews/probes/l2_names_and_short_sound.sh` | 0 | Accented id episode-special-n-2; short-sound slot 13.9 of 14.0. |
| `bash docs/reviews/probes/l3_empty_key.sh` | 0 | run.sh exit 1; DOWN alert delivered. |
| `bash docs/reviews/probes/l4_bumpers.sh` | 0 | Bumper rotation works, 7 episodes, 0 repeats. |
| `python3 docs/reviews/pass2/probes/q1_clock_behind_but_after_history.py` | 0 | Guard 0 of 200; re-air inside window 138 of 200; report 0 of 200. |
| `python3 docs/reviews/pass2/probes/q2_fix_clock_with_wrong_clock.py` | 0 | fix-clock re-dated 40 entries; 5 re-airs inside 24 h; report 0. |
| `bash docs/reviews/pass2/probes/q3_same_file_two_spellings.sh` | 0 | e1.mp4 aired 2 times in 4 normal picks; report 0. |
| `python3 docs/reviews/pass2/probes/q4_effective_start_speed.py` | 0 | 0.13 s and 0.12 s on 100,000 rows; quadratic tail (11 s at 20,000). |
| `bash docs/reviews/pass2/probes/q5_durations_300_files.sh` | 0 | 8.9 s host, 15.0 s in the image, 300 lengths match. |
| `bash docs/reviews/pass2/probes/q6_prep_edges.sh` | 0 | Normal, cut to end, VFR, MKV, long sound, cover second: all prepared correctly. |
| `bash docs/reviews/pass2/probes/q8_one_damaged_file_blocks_start.sh` | 0 | Host check 0, durations 2, run.sh 1; no container left. |
| `bash docs/reviews/pass2/probes/q9_docker_restartcount.sh` | 0 | docker restart and stop+start leave RestartCount 0; crash loop counts up. |
| `bash docs/reviews/pass2/probes/q10_key_in_log_on_failure.sh` | 0 | 152 log lines, 0 with the key. |
| `bash docs/reviews/pass2/probes/q11_station_path_shapes.sh` | 0 | Cases a to d pass both checks; e refused in the container only. (A first run had an output-file name clash in my script; fixed and re-run.) |
| `python3 docs/reviews/pass2/probes/q12_hang_after_each_restart_long_episodes.py` | 0 | 0 alerts for 40, 55, 60 and 90 min episodes. |
| `bash docs/reviews/pass2/probes/q13_truncated_master_passes.sh` | 0 | 4.3 s short of 600 s accepted, no note. |
| `bash docs/reviews/pass2/probes/q14_log_opts_need_json_file_driver.sh` | 0 | journald with run.sh's log options: exit 125. |
| `git clone` into docs/reviews/pass2/scratch/clone; `python3 -m unittest discover -s tests` there | 0 | Ran 146 tests, OK. |
| clone: `git checkout 1e08d7c`, tests, `mutants.py --list`; back to main, `--list` | 0 | 143 tests, 141 mutants; 147 at HEAD. |
| clone: `bash scripts/dev/make_demo.sh`, `bash scripts/dev/run_demo.sh 60`, `git status --short --ignored` | 0, 0, 0 | Same loudness list; DEMO RUN: ALL PASS (12); only demo/ and __pycache__/ ignored. |
| `git status --short` (repo) | 0 | No modified tracked file; nothing new outside docs/reviews/ and demo/ (both ignored). |
| `docker ps -a` filtered to playout names | 0 | None left. |

## 6. WHAT I DID NOT CHECK

- Anything against YouTube, real episode masters (long, interlaced, HDR, several audio tracks) and multi-day runs.
- A real boot with a dead clock battery, and whether Docker starts the engine before time sync on this host. q1 and
  q2 drive the real scheduler with a replaced clock; the boot-time clock behavior is from systemd's documented saved
  clock, INFERRED.
- A real Docker daemon whose default log driver is journald (q14 sets the driver explicitly); which distributions
  default to it is LIKELY, not checked.
- The slow-host cause named in S1 (INFERRED); S1 itself is reproduced with a frozen engine model.
- Python 3.10 (test_py310.sh installs packages from the network), the soak, overlay-off demo, and all_checks.sh as
  one run.
- macOS or Windows hosts; SELinux bind mounts.
- The watchdog under systemd, and a watchdog run as root beside an engine run as a user.
- An MP4 master with cover art as its first video stream (ffmpeg would not write one).
- EFFECTIVE_START past 20,000 trailing unreported picks (extrapolated only).

## 7. LEGEND

- Bumper: a short clip the engine plays between episodes (media/bumpers/).
- Clock guard: the new rule that no pick is made while the clock reads more than 5 minutes earlier than the newest
  history entry.
- Cooldown window: hours that must pass before an episode may air again (`cooldown_hours`).
- Crash loop: a program that exits and is restarted over and over.
- EFFECTIVE_START: the SQL expression for the latest moment a pick may have started (its on-air report, or for an
  unreported pick the later of its planned start and the next reported airing).
- fix-clock: `scheduler.py fix-clock`, which re-dates history entries newer than the current clock to the current clock.
- Grace period: STALL_GRACE_S (default 300 s), how long past the expected sign of life the watchdog waits before
  calling the engine hung; also the time after a start during which every check is OK.
- Heartbeat: the time by which the watchdog expects the engine's next pick or on-air report.
- Mutant: a copy of the code with one deliberate defect; a test suite should fail on it.
- On-air report: the engine running `scheduler.py aired ID` when an episode starts.
- Recent floor: the new rule that an episode waits until a quarter of the library (at most 20 episodes) has aired
  since it last did.
- READ / REPRODUCED: found by reading the code only / shown by running the named command.
- RestartCount: Docker's count of restarts its restart policy made for a container.
- Restart-loop alert: the new watchdog alert sent when 3 or more restarts fall inside one hour.
- Standby clip: media/standby.mp4, played when no episode is ready.
- Station: the folder holding one stream's config, catalog, library, media and state.
- Time sync: the system service that sets the clock from the network (NTP).
