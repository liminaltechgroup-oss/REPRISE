# Playout - independent cold review

- Work order: WO-26-12-08-reprise-cold-review. Reviewer: Claude Code, Opus 5.5 (claude-opus-5-5), on the review machine.
- Reviewed: commit b60c198 (main), 2026-12-08, 22:09 to 22:43 EST. No tracked file was changed.
- Every probe named below lives in docs/reviews/probes/ and runs from the
  repo root. The live probes (l1 to l4) need `bash scripts/dev/make_demo.sh` first and use a container
  named playout-review (l3 uses "playout", exactly as scripts/run.sh does, and refuses to run if one exists).

## 1. VERDICT

Not yet. The scheduler core is careful: the rules match the README, every repo proof script passes (unit
tests, 95 of 95 mutants, demo, resilience, probes, live run), it worked from a fresh clone, and normal
operation never breached the window in anything I ran. The problem is the part that is supposed to make it safe
to leave alone. The watchdog cannot see a restart loop. A failed check followed by a restart resets its
failure count, so it never reaches the 3 checks that trigger an alert. I reproduced three ordinary ways
to reach that state, and none of them sends an alert:
- library_root on another disk: `check` passes and standby airs forever (R2).
- an empty stream key: the engine crash-loops (R3).
- a duration typed in minutes: a healthy engine is restarted in every episode (R1).

A damaged or unreadable history file crashes the watchdog outright (R4). A catalog typo that nobody fixes
also switches off hang recovery (R5). Fix these first: R1, R2, R3 and R4, plus a duration check in
`scheduler.py check` and the stale numbers in the docs (R9). Then re-run the proofs. The rest can follow
in a point release.

## 2. FINDINGS

| ID | Severity | File and line | What is wrong | Evidence | Suggested fix |
|---|---|---|---|---|---|
| R1 | HIGH | playout/watchdog.py:108-120 (count), :56-57 (grace) | The DOWN alert can never fire for a running engine that keeps failing. Every restart is followed by checks inside the grace period, which return OK and reset `failures` to 0, so `ALERT_AFTER_FAILURES` (3) is never reached. The watchdog restarts forever and tells no one. README.md:124 claims "alerts after 3 failed checks in a row". | REPRODUCED `python3 docs/reviews/probes/p3_watchdog_silent_loop.py` prints `1. scheduler failing inside the engine (standby forever): 69 restarts in 6 h, alerts sent: 0` and `2. healthy engine, duration_s typed in minutes: 51 restarts in 6 h, alerts sent: 0` (the real Watch class and assess() with a fake clock). Live triggers: R2 and R3. | Count restarts in a sliding window (for example 3 restarts in an hour) instead of consecutive failed checks, and alert on that. Do not reset the count on an OK that only came from the grace period. Add a test with a heartbeat that never advances. |
| R2 | HIGH | playout/scheduler.py:231-233, :543-573; scripts/run.sh:25-27 | Paths in config.yaml may be absolute, and catalog `file:` entries too. `check` runs on the host and passes, but the container mounts only the station folder. A library on another disk (the normal case for a 24/7 archive) means every pick fails inside the engine and the standby clip airs indefinitely. With R1, nobody is told. The same applies to an absolute history_db, and to a symlink in the station that points outside it (both by reading). | REPRODUCED `bash docs/reviews/probes/l1_outside_paths.sh` prints `host check ... ok: 8 playable episodes` and `exit 0`, then `40 s engine run: scheduler failures 4, episodes picked 0, standby switches 1` and `scheduler: skipping demo-episode-1: file not found: (a local path)`. | Either mount library_root and the history folder into the container at the same paths, or make `check` refuse any path that resolves outside the station folder. In both cases run `check` inside the container (`docker run ... scheduler.py check`) before starting the engine. |
| R3 | HIGH | scripts/run.sh:10-16; liquidsoap/playout.liq:136-138; playout/watchdog.py:56-57 | `STREAM_KEY=` (present but empty) passes every run.sh check. The engine then exits at once (INFERRED from playout.liq:136-138; the probe measures the restarts, not the exit message), `--restart unless-stopped` brings it back, and each new StartedAt puts the watchdog inside its grace period. Result: a crash loop with no stream, no watchdog action and no alert. | REPRODUCED `bash docs/reviews/probes/l3_empty_key.sh` prints `run.sh exit 0`, `after 170 s: container restarts 12, state restarting`, `watchdog actions: 0 start, 0 restart; alerts delivered: 0`. | run.sh: refuse an empty STREAM_URL or STREAM_KEY. Watchdog: read `.RestartCount` (or compare StartedAt across checks) and alert when the container keeps restarting. |
| R4 | MEDIUM | playout/watchdog.py:235-242, :102, :300-306 | heartbeat() opens history.db with no error handling. A damaged or unreadable file raises sqlite3.DatabaseError or OperationalError out of Watch.step and kills the watchdog. check_station already turned the same error into a config alert, so under the shipped systemd unit (Restart=always, RestartSec=10) the watchdog crash-loops: one alert per restart (about 6 a minute, INFERRED from RestartSec=10), and no engine checks at all. | REPRODUCED `bash docs/reviews/probes/p4_watchdog_crash.sh` prints, three times, `exit 1, alerts 1, traceback 1, last line: sqlite3.DatabaseError: file is not a database`. | Catch sqlite3.Error (and OSError) in heartbeat() and treat the result as "unknown". Catch unexpected exceptions per cycle in run() and log them, so the loop survives. Add a test with a corrupt history.db. |
| R5 | MEDIUM | playout/watchdog.py:103-106 | While any config problem is outstanding, every RESTART becomes CONFIG. A catalog typo is designed to be harmless (episodes keep airing from the last good copy), so it can stay unfixed for days. If the engine then freezes, it is never restarted and no DOWN alert is sent. The only message is the hourly typo reminder, the same text sent while the stream was fine. | REPRODUCED `python3 docs/reviews/probes/p6_watchdog_frozen_with_typo.py` prints `12 h with a catalog typo, engine frozen after hour 1: restarts 0, DOWN alerts 0, typo reminders 12, checks answered CONFIG 609`. | Suppress the restart only for problems that stop picks: config.yaml unreadable, no playable file, or a broken catalog with no last-good copy. With a last-good copy in use, treat a stale heartbeat as a hang. |
| R6 | MEDIUM | playout/scheduler.py:393-397, :201-205 | The cooldown and the report are keyed on the episode id, not the file. If an id is renamed in catalog.yaml, or a master is re-added under a new id, the same file airs again at once as a "normal" pick, and `report` counts 0 repeats. The duplicate-file check only looks inside the current catalog. | REPRODUCED `bash docs/reviews/probes/p2_id_rename.sh` (two-episode library, 96 h window): `pick 1: e1.mp4`, `pick 2: e2.mp4`, rename, `pick 3: e1.mp4` with reason `normal`, then `0 repeats inside the 96 h window` and `report exit code: 0`. | Also record the file (its path, plus size or a content hash) in history. Apply the cooldown to whichever of id or file was aired more recently, and count repeats by file in `report`. |
| R7 | MEDIUM | playout/scheduler.py:410-415, :469; docs/AUDIT-0.2.md:55, :75 | When an on-air report is lost, history keeps the planned start. With bumpers, the real start is one bumper later. After an engine restart the next pick airs immediately with no prefetch lead, so the episode can air inside the window by up to the bumper length (more if duration_s is short of the real file). The report uses the same planned time, so it cannot see the breach. AUDIT-0.2 section 5 says "never less than the window". | REPRODUCED `python3 docs/reviews/probes/p1_window_breach.py`, part B: `X planned start ... 04:00, real start ... 04:05 (bumper 300 s)`, then `real gap 2.917 h against a 3 h window -> BREACH` and `scheduler's own report counts 0 repeats`. Part A: the author's SimulatedEngine with its 30 s tolerance removed shows `0 of 400 simulated runs` breaching, so the breach needs this specific chain. | When no on-air report arrives, store the latest the episode could have started (planned start plus the longest bumper) instead of the planned start, and retry a failed report once. Correct the audit claim. |
| R8 | MEDIUM | playout/prep.py:273-279, :214 | prep never compares the file it wrote with what it should have written. A `--cut` end past the end of the master (for example a typo of 3980 for 398) is accepted, and everything after START is silently thrown away. A master whose sound stops before its picture is accepted with no note, and the engine then ends the episode when the sound ends. | REPRODUCED `bash docs/reviews/probes/p5_prep_edges.sh` prints `b. --cut 4 60 on a 10 s master: prep exit 0; catalog: duration_s: 4.0` and `a. master streams (type,seconds): video,12.000000 audio,4.000000 ... prep exit 0`, with library file `video,12.000000 audio,4.017000`. Live, `bash docs/reviews/probes/l2_names_and_short_sound.sh` (picture 14 s, sound 6 s) prints a `shortsound` line with a slot of about 7 s against `catalog  14.0` (7.2, 7.1, 7.0 and 7.1 s in four airings over two runs; the order of lines is random): the engine moves on when the sound ends, so half the picture never airs, with no error, no silence detected and a normal on-air report. | Refuse a cut whose END exceeds the probed master duration. After encoding, check that the output duration equals the master duration minus the cut (within 1 s), and that audio and video lengths agree within 1 s. Pad short audio with apad, or refuse it. |
| R9 | MEDIUM | README.md:15, :149, :154; docs/AUDIT-0.2.md:16-17 | The numbers README.md points to are stale. AUDIT-0.2 says 91 tests and 79 mutants; HEAD has 104 tests and 95 mutants. Those numbers are true of commit a4793c1, not of what would ship. README still says version 0.2 and "the two audits", but HEAD carries a third audit pass with no document. The commit message says the docs "follow the cold review". | REPRODUCED `python3 -m unittest discover -s tests` gives `Ran 104 tests ... OK`; `python3 scripts/dev/mutants.py` gives `mutants: 95  killed: 95  survived: 0`; in a clone at a4793c1 the tests give `Ran 91 tests` and the list has 79 entries. | Regenerate the evidence table from a final run at the commit that ships, and record that commit hash in the audit. |
| R10 | LOW | playout/scheduler.py:289-290, :667 | All history is absolute wall-clock time. If the engine starts before time sync (a box without a working clock battery, a restored VM), its first airing is stored days in the past. Once the clock is corrected, that episode counts as rested and can air again within hours. | REPRODUCED `python3 docs/reviews/probes/p8_clock_jump.py` prints `clock behind 30 days at boot: aired e0, then e1, then e0 (normal) about 1 h after e0 really aired, inside a 96 h window`. | Also require a minimum number of picks (or history rows) since an episode's last airing. Or refuse to pick while the clock is earlier than the newest history row, and start the engine unit after time-sync.target. |
| R11 | LOW | README.md:98; scripts/playout-watchdog.service.example:15 | "Stop the stream: `docker stop playout` and stop the watchdog." In that order, the watchdog starts the engine again within one interval (and systemd restarts a killed watchdog). | REPRODUCED by the repo's own `bash scripts/dev/live_run.sh` step 3a: `PASS  watchdog started it again` after `docker stop`. | Document `sudo systemctl stop playout-watchdog` first, then `docker stop playout`. |
| R12 | LOW | scripts/run.sh:24-25; playout/watchdog.py:254 | The container name is fixed as "playout". run.sh for a second station (or a test station) runs `docker rm -f playout` and kills the stream that is on air. Nothing warns about this. | READ: run.sh line 24 removes any container named playout before starting the new one; there is no station check on the existing one. | Name the container after the station (an argument or a value in .env) and pass the same name to the watchdog. Or refuse to replace a running container without a --replace flag. |
| R13 | LOW | README.md:34; liquidsoap/playout.liq:121-128 | "about 6 Mbps upload" is below the stream's own rate: 6000 kbps video plus 160 kbps audio is 6.16 Mbps before RTMP overhead. A 6 Mbps uplink will fall behind. | READ, arithmetic from the encoder settings. | Say "at least 8 to 10 Mbps upload for the default 6000 kbps", or derive it from VIDEO_KBPS. |
| R14 | LOW | playout/prep.py:46-50 | slug() deletes every non-ASCII letter, so ids made from accented titles lose letters: "Episode special" with accents becomes `pisode-sp-cial-n-2`. It is safe, but it is the id a person types for `--id` and `--force` and sees in reports. | REPRODUCED by `bash docs/reviews/probes/l2_names_and_short_sound.sh`: its `prep.py catalog` step lists `id: pisode-sp-cial-n-2` for a file named "Episode special n2.mp4" spelled with an accented capital E, an accented e and a degree sign. The file itself is cataloged and aired correctly. | Transliterate with unicodedata.normalize("NFKD") and drop combining marks before the regex. |
| R15 | LOW | scripts/dev/resilience.sh:47-56; scripts/dev/make_demo.sh:9; tests/test_pass3.py:242 | Three checks cannot fail in the setting they run in. (a) Resilience C's "watchdog did not restart the engine" runs about 100 s after engine start, inside the default 300 s grace period, so assess() returns OK whatever the suppression rule does. (scripts/dev/live_run.sh step 3d covers this properly with STALL_GRACE_S=15.) (b) make_demo.sh creates media/bumpers/ empty, so no repo script ever runs the bumper branch of playout.liq. (I ran it: R16.) (c) SimulatedEngine allows a repeat one bumper inside the window; R7 is exactly that slack. Behavior with no test at all: watchdog errors from SQLite (R4), restart loops (R1, R3), catalog duration against the real file, prep output-duration checks (R8). | READ for (a): the engine started at 03:18:08 UTC and the first scheduler failure after the config break is logged at 03:20:01; the watchdog runs 40 s after the break, about 150 s after start, inside the 300 s grace (INFERRED from the script's sleeps). REPRODUCED for (b) and (c) by l4_bumpers.sh and p1_window_breach.sh. | Give resilience C a short STALL_GRACE_S. Put one bumper in the demo station. Remove the tolerance and test R7 directly. Add tests for the gaps listed. |

R16 is not a defect: the bumper path works when run (`bash docs/reviews/probes/l4_bumpers.sh`: picks 6, aired 5,
output 89 s, 0 gaps over 100 ms, 0 decode errors, 0 engine errors, rotation alternates episode and bumper). It
was simply never exercised by the repo.

## 3. CLAIMS CHECKED

README.md

| Claim | Result | How checked |
|---|---|---|
| No episode repeats inside the cooldown window | FALSE at the edges, TRUE in normal operation | R6, R7, R10 reproduce repeats. Every report in the demo, resilience, probe and live runs showed 0 repeats. |
| Similar topics are spaced apart; the order never settles into a loop | TRUE | Read pick_next (scheduler.py:298-322); TopicTests and test_order_does_not_settle_into_a_cycle pass; their mutants are killed. |
| New episodes join by running one command | TRUE | make_demo.sh adds 8 episodes with `prep.py add`; each was picked in the demo run. |
| Standby carries the stream if anything fails | TRUE | resilience C (config broken); l1 (container cannot see the library). |
| Watchdog restarts a stopped or hung engine | TRUE | live_run 3a and 3b PASS. |
| "Engine stops or hangs ... alerts after 3 failed checks in a row" | FALSE for hangs and crash loops | R1 and R3. True only when `docker start` itself fails (live_run 3c). |
| Python 3.10 or newer with PyYAML | COULD NOT CHECK | All code parses with the 3.10 grammar (ast feature_version 3.10). The local 3.10 has no PyYAML, and installing it is forbidden by the WO. Tests ran on 3.14.4; the container runs 3.13.5. |
| About 2.7 GB per hour at 6000 kbps | TRUE (about 2.8 GB) | (6000 + 192) kbps x 3600 s / 8 = 2.79 GB. |
| About 6 Mbps upload | FALSE | R13. |
| Try it in ten minutes | TRUE on this box | make_demo 16 s, run_demo 101 s, resilience 267 s, tests about 3 s, all exit 0 (32 cores). |
| Each README "Try it" command works as written | TRUE | All four ran from the repo root with exit 0; make_demo, run_demo 60 and the unit tests also pass from a fresh clone. |
| cooldown_hours is read at every pick, no restart | TRUE | cmd_next calls load_settings on every call (scheduler.py:660). |
| Engine retries every 2 seconds after an upload drop | TRUE | `liquidsoap -h output.url` in the image: restart_delay default 2.0; resilience B PASS. |
| Typo in catalog.yaml: keeps airing from the last good copy | TRUE | resilience D and live_run 3d PASS. |
| Typo in config.yaml: standby, alert, no restart | TRUE | resilience C (alert and standby); "no restart" is proven by the unit test and its killed mutant, not by resilience C (R15a). |
| Missing file skipped, counted by `check` | TRUE | Read present_episodes; test_missing_files_and_a_long_window_are_mentioned passes. |
| Damaged file counted under "picked with no on-air report" | TRUE | audit_probe P7: `2 picked with no on-air report`. |
| YouTube not live: one restart, then an alert | TRUE against canned answers only | Unit tests pass; never run against YouTube (also stated in the README). |
| Liquidsoap pinned by digest | TRUE | Dockerfile:4; `liquidsoap --version` in the image: 2.4.6. |
| Proven on Ubuntu 26.04 with Liquidsoap 2.4.6 | TRUE | /etc/os-release: Ubuntu 26.04.1 LTS; image reports Liquidsoap 2.4.6. |
| Prep gives identical formats at the target loudness | TRUE | make_demo: 9 files on one format line; loudness -15.99 -16.02 -16.02 -16.05 -16.05 -16.03 -16.05 -15.96. |
| --cut removes the stretch from picture and sound | TRUE | audit_probe P6: `5 5`. R8 covers the cut that is out of range. |
| Joins with no gaps, decode errors or dropouts | TRUE for the demo, and with bumpers | run_demo PASS; l4 0 gaps, 0 decode errors. |
| Window held across a simulated year, restarts and simultaneous picks | TRUE for the year and simultaneous picks; FALSE for restarts after a lost report | test_no_repeat_inside_window_over_a_simulated_year; audit_probe P5 (40 of 40 distinct); R7. |
| Resumes after the receiver disappears | TRUE | resilience B: 33 s received after reconnect. |
| Watchdog starts a stopped engine; picks never played are dropped | TRUE | resilience E: dropped 1; live_run 3a. |
| "Stop the stream: docker stop playout and stop the watchdog" | FALSE as ordered | R11. |
| "Status: version 0.2"; "The two audits" | FALSE | R9: HEAD is a third pass. |

docs/AUDIT-0.2.md

| Claim | Result | How checked |
|---|---|---|
| Unit tests 91 of 91 | FALSE at HEAD (104), TRUE at a4793c1 | Ran both. |
| Mutation check 79 of 79 | FALSE at HEAD (95 of 95), list length 79 at a4793c1 | Ran mutants.py at HEAD (exit 0); counted the list at a4793c1 but did not run it there. |
| Demo 11 of 11, overlay on and off | TRUE for overlay on (11 PASS lines); overlay off not run | run_demo.sh 100 and 60 (clone). |
| Resilience 26 of 26 in 5 scenarios | TRUE | 26 PASS, exit 0. |
| Audit probes 24 of 24 in 8 probes | TRUE | 24 PASS, exit 0. |
| Version 0.1: 38 tests, 36 mutants, 11 survived | 38 and 36 TRUE; 11 COULD NOT CHECK | Clone at 7ffcdaf: `Ran 38 tests`, 36 entries; mutants not run on 0.1. |
| M7: 8 masters land at -16.0 LUFS within 0.05 | TRUE | make_demo output, range -15.96 to -16.05. |
| N3: judging at pick time "can only make the gap longer" | FALSE as a guarantee | R7. |
| Section 5: real gap is "never less than the window" | FALSE | R6, R7, R10. |
| Section 5: a hung engine is noticed within one episode plus grace | TRUE for noticing; it is never alerted | live_run 3b; R1. |
| L4: run.sh uses Docker's normal network, not host | TRUE | live_run: `engine is on Docker's normal network`. |
| L6: titles over 60 characters shortened by characters | TRUE | audit_probe P7 engine line ends `...` after 57 characters. |
| O3: image packages unpinned | TRUE | Dockerfile:7. |
| Prep safety tests skip without ffmpeg | TRUE | tests/test_prep_watchdog.py:277 skipUnless. |

## 4. WHAT I RAN

All from . unless noted. Docker runs one at a time.

| Command | Exit | Result |
|---|---|---|
| `python3 -m unittest discover -s tests` | 0 | Ran 104 tests, OK (about 3 s). |
| `python3 scripts/dev/mutants.py` | 0 | mutants: 95 killed: 95 survived: 0 could not apply: 0 (about 6 min). |
| `bash scripts/dev/make_demo.sh` | 0 | 8 episodes plus standby; one format; loudness -15.96 to -16.05. |
| `bash scripts/dev/run_demo.sh 100` | 0 | DEMO RUN: ALL PASS (11 checks). |
| `bash scripts/dev/resilience.sh` | 0 | RESILIENCE: ALL PASS (26 checks), 267 s. |
| `bash scripts/dev/audit_probe.sh` | 0 | PROBES: ALL PASS (24 checks), 103 s. |
| `bash scripts/dev/live_run.sh` | 0 | LIVE RUN: ALL PASS (24 checks), 208 s. |
| `git clone` into docs/reviews/scratch/clone, then `python3 -m unittest discover -s tests` | 0 | Ran 104 tests, OK. |
| clone: `git checkout 7ffcdaf` and `a4793c1`, unit tests, count mutants | 0 | 38 tests and 36 mutants; 91 tests and 79 mutants. |
| clone: `bash scripts/dev/make_demo.sh`, `bash scripts/dev/run_demo.sh 60`, `git status --short --ignored` | 0, 0, 0 | make_demo identical output (one format, same loudness list); DEMO RUN: ALL PASS (11 checks, 58 s stream); git status shows only ignored demo/ and __pycache__/. Nothing depends on the original working tree. |
| `python3 docs/reviews/probes/p1_window_breach.py` | 0 | Breach of 5 min with report 0 (R7). |
| `bash docs/reviews/probes/p2_id_rename.sh` | 0 | Same file re-aired at once, report 0 (R6). |
| `python3 docs/reviews/probes/p3_watchdog_silent_loop.py` | 0 | 69 and 51 restarts, 0 alerts (R1). |
| `bash docs/reviews/probes/p4_watchdog_crash.sh` | 0 | Watchdog traceback and alert on every run (R4). |
| `bash docs/reviews/probes/p5_prep_edges.sh` | 0 | Out-of-range cut and short sound accepted (R8). |
| `python3 docs/reviews/probes/p6_watchdog_frozen_with_typo.py` | 0 | 0 restarts, 0 DOWN alerts in 12 h (R5). |
| `python3 docs/reviews/probes/p8_clock_jump.py` | 0 | Repeat after a boot-time clock error (R10). |
| `bash docs/reviews/probes/l1_outside_paths.sh` | 0 | Host check ok; 0 episodes picked in 40 s (R2). |
| `bash docs/reviews/probes/l2_names_and_short_sound.sh` | 0 | Accented file name cataloged and aired twice with on-air reports (works). Short-sound episode: slot 7.2 s against 14.0 s of picture (R8). Ran twice; the first run's weights missed the accented id. |
| `bash docs/reviews/probes/l3_empty_key.sh` | 0 | run.sh exit 0; 12 restarts; 0 watchdog actions, 0 alerts (R3). |
| `bash docs/reviews/probes/l4_bumpers.sh` | 0 | Bumper path works (R16). |
| CRLF .env probe (docker run --env-file, entrypoint sh, od -c) | 0 | Not a finding: Docker strips the CR; the key arrives as `abcd-1234`. Probe deleted. |
| `liquidsoap -h output.url` and `-h request.dynamic` in the image | 0 | restart_delay 2.0; prefetch default from settings. |
| Python 3.10 grammar parse of every .py file | 0 | All parse. |

## 5. WHAT I DID NOT CHECK

- Anything against YouTube: the live check's real answers, auto-stop behavior, and whether `liveBroadcastContent`
  stays "live" while ingest is stalled. UNCERTAIN whether the check can see a stalled-but-not-ended broadcast.
- Real masters: long files, interlaced, HDR, variable frame rate, multiple audio tracks, cover-art video streams.
- Multi-day runs, CPU on modest hardware (soak.sh was not run; the WO did not list it), Docker log growth
  over weeks (the container has no log size limit; I measured about 55 KB of engine log in 4.5 min of resilience
  testing but did not project it).
- Python 3.10 and 3.11 behavior at runtime (no PyYAML there, no installs allowed).
- macOS or Windows hosts. By reading, the dev scripts use GNU `timeout`, `stat -c` and `sed -i`, and resilience
  uses `--network host`, so the README's "any machine that runs Docker" is LIKELY overstated.
- Overlay off (`run_demo.sh 100 0`).
- Mutant survival on version 0.1 (the "11 survived" figure).
- A watchdog running as root next to an engine running as the user, which could leave a root-owned SQLite journal.
- Container hardening beyond reading: no --cap-drop, no --read-only, no memory or pid limit (by reading run.sh).

## 6. LEGEND

- Bumper: a short clip the engine plays between episodes (media/bumpers/).
- Cooldown window: hours that must pass before an episode may air again (`cooldown_hours`).
- Crash loop: a program that exits and is restarted over and over.
- Grace period: STALL_GRACE_S, how long the watchdog waits after a start, or past the expected sign of life,
  before calling the engine hung.
- Heartbeat: the time by which the watchdog expects the engine's next pick or on-air report.
- Mutant: a copy of the code with one deliberate defect; a test suite should fail on it.
- On-air report: the engine running `scheduler.py aired ID` when an episode starts.
- Planned start: the start time the scheduler writes when it picks, before the episode airs.
- Prefetch: the engine asks for the next episode while the current one plays (one ahead).
- READ / REPRODUCED: found by reading the code only / shown by running the named command.
- Standby clip: media/standby.mp4, played when no episode is ready.
- Station: the folder holding one stream's config, catalog, library, media and state.
