# REPRISE 0.3.1 - Seven Independent Reviews, Two Documentation Audits and Eight Re-reads, Fix Record and Evidence

- REPRISE was developed under the working name Playout; the engine and its files still carry that name. Commit names
  in this document and in docs/reviews/ refer to the development history, except those called commits of the
  public history (section 9, and the commit named in section 1). The public repository starts at
  REPRISE 0.3 with the code of the last of them and differs from it in names and documents only. REPRISE 0.3.1 adds the fixes of the two documentation audits
  and of the eight re-reads that checked them (section 9); eleven of them change code (Z3, Z15, Z22, Z24 to
  Z26, Z31 to Z33, Z36, Z37).
- Date: 2026-12-10. Scope: version 0.3.1. The evidence in section 1 was measured on commit e17d885; the
  commits after it change documents only.
- Verdict: seven independent reviewers read this code cold, one after another. They found 15, then 7, then
  10, then 8, then 5, then 4, then 3 defects; from the second round on, most had been introduced by the fixes
  for the round before. The severity fell: three HIGH in the first round, one in the second, one in the third,
  none since; the sixth and the seventh found nothing above LOW. The fifth to the seventh were short reads of
  the round before's fixes only. The seventh's verdict was "ship after": correct two statements in this
  document and the README (Y1, Y2), and it would send the code to a stranger; it also found one rule no test
  reached (Y3). Both statements are corrected and the test is added (section 8). The scheduling code did
  not change after the seventh read, so no further review was run. No review has come back clean.
  After publishing, two more independent audits, on two different models, checked every statement of the
  public documentation against the code (section 9): 23 and 17 findings, most of them wrong or missing facts
  in the README, one a check that did not do what the README said. Two fresh re-reads of those fixes found
  10 and 8 more, among them reproduction scripts that could write outside their folder and alerts that
  Discord would have refused; following one of them, the author found that a library file in a folder the
  engine may not enter stopped every pick on the engine's own Python (Z22). Two more re-reads of those
  fixes found 8 and 10, none HIGH: a test command for alerts that could look successful when nothing was
  sent, and smaller faults of the same kind as Z22. Two final checks of all the public documentation and
  of those fixes found 6 and 11, none HIGH, one MEDIUM: this document named two commits of the history
  that was removed. Two last checks of the same kind found 5 and 7, all LOW. All are fixed in 0.3.1.
- What that does not mean: this document has itself claimed more than was true in every earlier version
  (R9, T10, U8, V5, X4, Y1, Y2, and section 9); read its claims as claims. And this code has never streamed to YouTube,
  never prepared a real episode, and never run for days (section 12). Treat it as a well-tested prototype.
- Tags: VERIFIED = a test, probe or proof script in this repo showed it. INFERRED = concluded from
  reading the code. LIKELY = expected from how the tool is documented to behave, not run.
- The earlier records, docs/AUDIT-0.1.md and docs/AUDIT-0.2.md, are kept as history. Their numbers describe
  those versions, and some of their statements were wrong (R7, R9 below).

## 1. Evidence (all VERIFIED on commit e17d885, 2026-12-10)

Host: Ubuntu 26.04.1, Python 3.14.4, ffmpeg 8.0.1, Docker 29.1.3. Engine image: Liquidsoap 2.4.6, Python 3.13.5.
`bash scripts/dev/all_checks.sh` runs every row except the soak and prints these results.

| Check | Result | Re-run |
|---|---|---|
| Unit tests, this machine (Python 3.14) | 247 of 247 pass | `python3 -m unittest discover -s tests` |
| Unit tests, inside the engine image (Python 3.13) | 247 of 247 pass | part of `all_checks.sh` |
| Unit tests, Python 3.10 | 247 of 247 pass | `bash scripts/dev/test_py310.sh` |
| Fuzz: simulated engine lives | 600 runs of 400 steps, 0 with a problem | `python3 scripts/dev/fuzz.py` |
| Mutation check | 250 deliberate defects, 250 caught, 0 survived | `python3 scripts/dev/mutants.py` |
| Demo stream, overlay on | 12 of 12 checks pass | `bash scripts/dev/run_demo.sh 100 1` |
| Demo stream, overlay off | 12 of 12 checks pass | `bash scripts/dev/run_demo.sh 100 0` |
| Resilience | 26 of 26 checks pass across 5 scenarios | `bash scripts/dev/resilience.sh` |
| Probes | 24 of 24 checks pass across 8 probes | `bash scripts/dev/audit_probe.sh` |
| Live run: real start-up path, real watchdog loop, local receiver and webhook | 52 of 52 checks pass | `bash scripts/dev/live_run.sh` |
| Spell sweep: a spell ended at every one of its picks, two engine models | every end point of a 180-minute spell on 3 libraries whose window is 40 to 56 percent of the library, 3 seeds each, both engine orders: at most 1 early airing, never the same episode twice | `python3 scripts/dev/spell_sweep.py` |
| Soak | 13 of 13 checks pass: 744 s, 42 episodes with a bumper after each, picture and sound 33 ms apart at the end, memory 286 to 382 MiB, CPU 44 percent of one core on average (generated test patterns, a fast 32-core machine) | `bash scripts/dev/soak.sh` |

Earlier versions for comparison: 0.1 had 38 tests and 36 mutants; 0.2 had 91 and 79; the third pass
(commit b60c198) had 104 and 95; the code the second reviewer read (bcf444e) had 146 and 147; the code
the third reviewer read (dac4695) had 168 and 168; the code the fourth read (affe0cd) had 191 and 190; the code the fifth read (9867a29) had 207 and 210; the code the sixth read (58c0c10) had 216 and 219; the code the seventh read (ca5a029) had 226 and 228; 0.3 as published (v0.3; 8c8bc19 in the development history) had 227 and 229; 0.3.1 as
first fixed, which the re-readers read (the public history's second commit, 9cc8707; Z23), had 228 and 230; its third
commit (b7e66e9), which E and F read, had 232 and 236; its fourth (35d50f8), which G and H read, had 240 and 243;
its fifth (ff00580), which K and L read, had 243 and 246.

## 2. The first independent review: 15 findings

A cold read of commit b60c198 by a different model (Claude Opus 5.5) that had seen none of the work.
Its verdict was "Not yet". "Probe" is that reviewer's own reproduction script, re-run on the fixed code.
The last column is the second reviewer's judgment of the fix as it stood at commit bcf444e.

| ID | Sev | What was wrong | What changed | Proof | Second review |
|---|---|---|---|---|---|
| R1 | HIGH | An engine that failed again after every restart was restarted forever and nobody was told: each restart reset the failure count. | The watchdog counts restarts in a sliding hour. Three or more, by anyone, is an alert, repeated hourly; a quiet hour afterwards is announced once. | R1RestartLoopTests. Probe: 0 alerts in 6 hours before, 6 after. Live run step f. | PARTLY: see S1. |
| R2 | HIGH | A library on another disk passed the start-up check but was invisible inside the engine's container: standby clip forever. | Everything must be inside the station folder, named by relative paths, with no links leading out. `run.sh` repeats the check from inside the container before starting. | R2StationFolderTests. Probe: the host check exits 2 with the reason. Live run step e. | FIXED |
| R3 | HIGH | An empty stream key started an engine that exited at once, over and over, unseen. | `run.sh` refuses an empty address or key. The watchdog also reads Docker's own restart count, so a crash loop from any cause is reported. | R3CrashLoopTests. Probe: `run.sh` exits 1. Live run steps e and f. | FIXED |
| R4 | MEDIUM | A damaged history file crashed the watchdog, which then restarted in a loop sending one alert per restart. | An unreadable history is "unknown": named in a config alert, never a crash and never a reason to restart. No single failing check can end the watchdog. | R4DamagedHistoryTests. Probe: 3 runs, 0 tracebacks. | FIXED |
| R5 | MEDIUM | A catalog typo left unfixed switched off hang recovery, although episodes were still airing. | The restart is withheld only when no episode can be picked. With a last good catalog in use, a frozen engine is restarted as usual. | R5TypoDoesNotSwitchOffRecoveryTests. Live run step d (engine frozen during a typo: restarted). The probe cannot show it: it builds the watchdog without the new input. | FIXED |
| R6 | MEDIUM | The cooldown followed the episode id. Renaming an id let the same file air again at once, and the report saw no repeat. | History records the file. The cooldown and the report follow the file as well as the id. | R6RenamedEpisodeTests. Probe (a 2-episode library, so the same file must come round): it now comes as a fallback pick, and the report counts the repeat and exits 1. | FIXED for a rename; see S4. |
| R7 | MEDIUM | With a lost on-air report, history kept the planned start, which a bumper makes too early. After a restart the episode could air inside the window by the bumper's length. | A pick with no report counts from the next reported airing after it (it must have started before that). The engine retries a failed report once. | R7LostReportTests. Probe: the episode is drawn for 0 of 100 seeds. Fuzz with 300 s bumpers and no tolerance. | FIXED |
| R8 | MEDIUM | Prep never compared what it wrote with what it should have written: a cut past the end silently threw away the rest of the episode; sound shorter than picture ended the episode early on air. | A cut past the end is refused. Short sound is padded with silence and said so. The prepared file's picture and sound lengths are verified before it enters the library. | R8PrepChecksItsOwnWorkTests. Probe: both bad cuts exit 2; the short-sound file comes out 12.0 s picture, 11.99 s sound. | FIXED; see S6. |
| R9 | MEDIUM | The README pointed at numbers that described an older commit. | This document. Numbers come from one run on the commit named at the top. | Section 1. | PARTLY: the first version of this document contradicted itself about that run and claimed too much. Corrected here. |
| R10 | LOW | An engine that started before the clock was set wrote history days in the past; those episodes then looked rested. | No pick is made while the clock is behind the newest history entry. And an episode waits a number of airings, whatever the clock says. | R10ClockTests. | PARTLY: the number of airings was far too small. See the R10 row in section 3. |
| R11 | LOW | "Stop the stream" was documented in an order in which the watchdog starts it again. | README: stop the watchdog first. | README, Day to day. | FIXED |
| R12 | LOW | Starting a second station silently replaced the engine that was on air. | The container carries its station as a label. `run.sh` refuses to replace another station's engine without `--replace`; `ENGINE_CONTAINER` names a second one. | Live run step e. | FIXED |
| R13 | LOW | "About 6 Mbps upload" is less than the stream itself. | README: at least 8 Mbps. | README, What you need. | FIXED |
| R14 | LOW | Ids made from accented titles lost letters. | Accents are removed, letters kept. | R14SlugTests. Probe: `episode-special-n-2`. | FIXED |
| R15 | LOW | Three checks could not fail: resilience C ran inside the grace period; no script ever played a bumper; the fuzz allowed a repeat one bumper inside the window. | Resilience C runs with a 15 s grace period. The demo station has a bumper and the demo run requires it to play. The fuzz has no tolerance. | Section 1. | FIXED |

## 3. The second independent review: 7 new findings and 3 partly fixed

A second cold read, of commit bcf444e, by a fresh instance of the same reviewing model, told to break each
fix and to distrust the first version of this document. Its verdict was "Not yet, but close". It found no
CRITICAL defect. The tests named are in tests/test_review2.py. "Probe" is its reproduction script
(docs/reviews/pass2/probes/), re-run on the fixed code.

| ID | Sev | What was wrong | From | What changed | Proof |
|---|---|---|---|---|---|
| S1 | HIGH | The restart-loop alert needed 3 restarts inside an hour. A frozen engine is only noticed once its episode should have ended, so on hour-long episodes an engine that froze after every restart was restarted about once an hour, forever, with no alert. | There before; the R1 fix did not reach it. | A second hang inside a day is reported. As first built it then repeated hourly for up to a day although the engine had recovered: T1. | S1SlowHangLoopTests. Probe (60-minute episodes, 12 hours): 0 alerts before, 10 after, the first at the second hang. |
| S2 | MEDIUM | `fix-clock`, which the wrong-clock alert told people to run, re-dated history with no check that the clock was right. Run under a clock that was behind, it moved the whole window into the past and recently aired episodes came back. | Introduced (W1). | `fix-clock` shows what it would change and changes nothing without `--apply`. It refuses while the system reports its clock is not synchronized (`--clock-is-right` overrides). The alert now says to check the clock first. | S2FixClockTests. Probe: nothing changed, 0 of 40 picks re-aired (5 before). |
| S3 | MEDIUM | `run.sh` ran the length check at every start and refused the whole station over one unreadable or mis-timed file, although the engine itself skips such a file. | Introduced. | In `run.sh` a length problem is a warning; the stream starts. As first built that also let a station start with no readable file at all, and printed only the first five problems: T2, T7. | S3OneBadFileTests. Probe: `run.sh` exits 0 with the file named. Live run step g. |
| S4 | LOW | A file was identified by its name as typed, so `e1.mp4` and `./e1.mp4` under two ids were two episodes, and so was a link to the same file. | There before; R6 inherited it. | Paths are normalized when the catalog is read, so the existing duplicate check catches other spellings. `check` refuses two ids that reach one file through a link (a hard link slipped through: T5). | S4OneFileOneNameTests. Probe: `check` exits 2. |
| S5 | LOW | `run.sh` removed the engine on air before creating the new one, and its log limits fail outright on a Docker set up to log to journald, leaving no engine at all. | Log limits introduced; order there before. | The new engine is created first; only then is the old one removed. The log driver is named explicitly. | Live run (start, restart after delete, step g; checks the driver and that no half-made engine is left). The failure path itself is INFERRED from the script, not run. |
| S6 | LOW | The new length check allowed 1 percent, so a master missing its last seconds (4 of 600) passed silently. | Introduced. | The tolerance is 2 seconds. A file outside it is refused with the likely cause; `--accept-length` keeps it and says so. | S6ShortMasterTests. Probe: prep exits 2. |
| S7 | LOW | A link inside the station written as an absolute path passed the host check and was refused in the container with the wrong reason. | Introduced. | The host check refuses it too, with the real reason: make it a relative link (two more link shapes slipped through: T4). | S7AbsoluteLinkTests. Probe: both checks exit 2, the host one with that reason. |
| R10 | LOW | The count rule covered a quarter of the library, at most 20 airings: far short of a 96-hour window. A machine that booted with a stale clock later than its newest history entry (which the clock rule cannot see) re-aired a boot-time episode inside the window in 138 of 200 runs. | The R10 fix was too weak. | The count is now as many episodes as normally fit in the window (the window divided by the median episode length), up to half the library. The fallback pick respects it too. | R10WindowHeldByCountingTests. Probe: 0 of 200. |
| R9 | MEDIUM | The first version of this document said both that the full run "will be repeated" and that it "was re-run on the final commit", and claimed all 15 fixed and nothing open. | Author's error. | This version. Section 1 is one run on one named commit; the verdict says what is and is not known. | Section 1. |

Checked by the second reviewer and found sound: the lost-report query on 100,000 history rows (0.13 s for a
pick); the length check on a 300-file station (15 s inside the container); the stream key stays out of the
engine log during failed connections; the engine works under the dropped privileges; the wrong-clock alert
does not repeat every minute; a station reached through a link, or with spaces and accents in its path,
works.

## 4. The third independent review: 10 new findings and 2 partly fixed

A third cold read, of commit dac4695, by another fresh instance of the reviewing model. Its verdict: "No,
not yet". It judged S2, S3, S5, S6, R1 and R10 fixed, could not break the count rule on six awkward
libraries, and found the unit tests stable over 20 runs. It found no CRITICAL defect. The tests named are
in tests/test_review3.py. "Probe" is its reproduction script (docs/reviews/pass3/probes/), re-run on the fixed code.

| ID | Sev | What was wrong | From | What changed | Proof |
|---|---|---|---|---|---|
| T2 | HIGH | A station whose library files the engine could not read went on air and stayed on the standby clip, and nothing said so: `run.sh` only warned, the watchdog saw fresh picks and called the engine healthy, and the daily report counted nothing because nothing had ever aired. Each failed pick also made the next one slower. | The start: introduced (S3). The silence: there before. | Five changes. A file the scheduler's user cannot open is treated like a missing file, in `check` and at every pick (this hid such files from the start-up warning: U1). `run.sh` refuses when the engine can read none of the files. The watchdog alerts when 5 picks in a row have not reached the air. The report counts failed picks also when nothing has aired. The scheduler reads history in one pass, so a long run of failed picks no longer slows it. | T2NothingOnAirTests, UnreadableFileTests. Probe: `run.sh` exits 1; a pick after 3 days of failed picks takes 0.01 s (16 s before). Live run steps e, h and i. |
| T1 | MEDIUM | After a second hang inside a day the alert repeated every hour for up to 21 hours, saying the engine "keeps failing", although it had recovered at once; "stable again" came 21 hours late. | Introduced (S1). | The alert is sent at the moment of a hang, when it is the second or later inside a day, and not again without a new hang. "Stable again" was made to wait one and a half times the gap between the last two hangs; on a library of mixed episode lengths that still called a hang loop stable between hangs: U4. | T1HangAlertTests. Probe: 2 alerts (22 before). The S1 probe still shows alerts through a hang loop, at most one an hour. |
| T3 | LOW | `run.sh` removed any container named after the engine plus "-next" without asking whose it was. | Introduced (S5). | It refuses unless that container is a stopped leftover of the same station. | Probe case 2: refused, the other station's engine untouched. Not in the unit tests. |
| T4 | LOW | Two link shapes passed the host check and failed only in the container: a relative link through a folder that is itself an absolute link, and a link that leaves the station by name and comes back. | S7 fix incomplete. | The check now walks the path one link at a time, as the container will, and refuses an absolute link anywhere on the way and any step above the station folder. One shape still fooled it, a library path written with `..` through a link: U6. | T4T5LinkTests. Probe cases b and c: host check exits 2 with the reason. |
| T5 | LOW | Two ids naming one file through a hard link passed `check`. | S4 fix incomplete. | Files are compared by what they are on disk, not by path. | T4T5LinkTests. Probe case a: exits 2. |
| T6 | LOW | Where the system cannot say whether its clock is synchronized (no timedatectl), `fix-clock --apply` went ahead under any clock without a word. | S2 fix incomplete. | Unknown is treated like "not synchronized": it needs `--clock-is-right`. Looking without `--apply` is always allowed. | T6UnknownClockTests. Probe: exits 2, 0 of 40 picks re-aired (4 before). |
| T7 | LOW | `check --durations` printed only the first five problems, with one piece of advice for every kind. | Introduced (S3). | Every problem is printed on its own line, with advice that fits it, and a count of how many files can be read. | T2NothingOnAirTests (8 of 8 listed). |
| T8 | LOW | A master whose picture starts seconds after its sound was refused with the wrong cause ("cut short or damaged"), and `--accept-length` put the offset file into the library. | There before; the new length rule gave it a wrong message and an override. | Such a master is refused up front with the real reason, and no flag overrides it. Prep does not line the two up; the master has to be exported again. | T8LatePictureTests. |
| T9 | LOW | The test that `simulate` applies the count rule had been removed, and nothing replaced it. | Introduced (a removed test). | A test that fails without it: 9 one-hour episodes, a 4-hour window, no episode back within 4 airings. | T9SimulateTests. The reviewer's extra mutant is now caught. |
| T10 | LOW | This document again claimed more than was true: "everything fixed"; two statements about S1 and S3; "no other test changed" (one more had been); a cost estimate that was wrong when no file could be read. | Author's error, again. | Corrected in place: the verdict, the S1, S3, S4 and S7 rows, W6 and W8. | This document. |

Found by the author while fixing these:

| ID | Sev | Finding | Status |
|---|---|---|---|
| W11 | MEDIUM | Re-running the T2 probe showed the host check still calling a station of unreadable files "8 playable episodes": the scheduler only asked whether a file exists. | FIXED as part of T2 (UnreadableFileTests). |
| W13 | LOW | The full run after the third-review fixes left 1 of 190 mutants alive. It was not a missing test: two lines of the watchdog both forgot old hangs, so removing either changed nothing. | FIXED: one place does the forgetting, and both mutants on it are caught. |
| W12 | LOW | With the slow-loop rule in place, a fast hang loop would have been reported in the words of the slow one. | FIXED: the hourly rule speaks when it applies. |

## 5. The fourth independent review: 8 new findings and 2 partly fixed

A fourth cold read, of commit affe0cd. Its verdict: "Not today, but close, and closer than any round
before." No CRITICAL or HIGH finding; it judged every one of T1 to T10, S4 and S7 fixed for the case that had
been reported, found the unit tests stable over 20 runs and every proof script passing, also from a fresh
clone. It said it would send the code to a stranger once U1 and U2 were fixed and the documents corrected,
with U3 to U7 listed as known limits, and that the fixes for U1 and U2 should get a short independent read.
All eight were fixed instead of listed. The tests named are in tests/test_review4.py. "Probe" is its
reproduction script (docs/reviews/pass4/probes/), re-run on the fixed code.

| ID | Sev | What was wrong | From | What changed | Proof |
|---|---|---|---|---|---|
| U1 | MEDIUM | A library the host user reads through a group went on air with only the files the engine's container could open (1 of 8 in the probe, over and over), and nothing said so: the container had none of the user's groups, files it could not open were no longer listed, and its own summary was thrown away. | Introduced (T2). | The engine and the start-up checks run with the user's groups, so the engine can open what the user can. Files this user may not open are listed and counted by `check --durations`. `run.sh` shows the station as the engine sees it. | U1ClosedFilesAreNamedTests. Probe case A: all 8 episodes playable in the container and on air. |
| U2 | MEDIUM | When the engine could play nothing while files were still offered (a failing disk, a library of damaged files), every failed pick rested its file for a full window. Twenty minutes of that left dozens of real repeats inside the window over the following days, and the daily report showed thousands of "episodes" and "repeats" with nothing on air. | There before. | After 5 picks in a row with no on-air report, each followed by the next request within three quarters of the shortest one's length, further picks are recorded as tries. While nothing has aired since, a try counts like an airing, so that the failing engine is handed other files; it never counts once an episode has aired after it. (As first built, a pick that would otherwise be a fallback was judged again without the tries, and on a library shorter than its window that handed out one damaged file for good: V1.) A try that does get on air becomes an ordinary pick. Tries are left out of the report's episode, hour and repeat numbers and counted under "picked with no on-air report". | U2TriesDoNotSpendTheWindowTests. Probe: 0 airings came back inside the window after spells of 20, 30 and 60 minutes (80, 20 and 16 before). |
| U3 | LOW | The never-airing alert could fire while an episode was on air (four damaged files skipped behind it), a single check that sent it still exited "healthy", and a restart during a stall would have been announced as "going on air again". | Introduced (T2). | Only picks made after the episode on air should have ended are counted. "Going on air again" is said only when an episode has aired since. `watchdog.py --once` exits 1 when a stall is reported. | U3StallAlertTests. Probe: no alert while the episode is on air. |
| U4 | LOW | In a hang loop on a library of mixed lengths, "stable again" was sent between hangs. | Introduced (T1). | "Stable again" needs an hour without a restart and a new sign of life from the engine since the restart settled. A frozen engine gives none. | U4MixedLengthHangLoopTests, S1SlowHangLoopTests. Probe: 0 "stable again" in 24 hours (7 before). |
| U5 | LOW | A master whose sound and picture start up to half a second apart was accepted, and `--cut` then shifted the sound against the picture by that offset. | There before; the T8 tolerance declared such masters fine. | With `--cut`, picture and sound must start within a frame of each other, or prep refuses and says why. Without a cut the master's own offset is kept, as before. | U5CutWithOffsetTests. Probe: the cut is refused. |
| U6 | LOW | A library path written with `..` through a link made the host check look at a different file from the one the engine opens. | Introduced in part (T4). | `..` is refused in the paths of config.yaml and in catalog file names, so the path checked is the path used. | U6NoDotDotTests. Probe case g: refused on the host. |
| U7 | LOW | No test saw a pick discarded by an engine restart in the never-airing count. | Introduced (T2 test). | The test has one. | U3StallAlertTests; the reviewer's extra mutant is caught. |
| U8 | LOW | This document and the README again said more than the code did, in seven places. | Author's error, a third time. | Each statement corrected in place (the T1, T2 and T4 rows above; the README's alert and warning rows). | This document. |

Found by the author while fixing these:

| ID | Sev | Finding | Status |
|---|---|---|---|
| W14 | MEDIUM | The first version of the U2 fix failed an old test: picks made at the same moment were no longer all different. And the first pick after a spell of tries was judged with the tries still counted, which could have brought a really aired episode back inside the window. | FIXED before it was committed: tries keep counting while nothing has aired since, and a fallback pick is judged again without them. The old test passes unchanged. |
| W16 | LOW | The full run after the fourth-review fixes left 1 of 210 mutants alive: the limit on how far ahead a start is planned. Its test asks for 40-minute episodes many times at once; since U2, picks beyond the fifth are tries and no longer push the plan out, so that test never reached the four-hour limit. The limit itself still matters for long episodes. | FIXED after that run, in the tests only: a test with three-hour episodes. That mutant, run alone, is caught; the 207 unit tests pass. |
| W15 | LOW | The new `..` check looked at the catalog path after it had been normalized, so it could not fire. | FIXED before it was committed; the new test caught it. |

Tests of the third round changed in this round, each because the behavior it described was a finding: the
all-clear timing test (U4), and the never-airing tests, whose input gained a third value and stopped counting
picks made while an episode is on air (U3).

## 6. The fifth independent review: 5 findings

A fifth cold read, short and aimed at the fourth round's fixes (commit 9867a29). Verdict: "SHIP AFTER".
No CRITICAL or HIGH finding. It judged U1 fixed for the reported case with a residue by another route (V4),
U2 partly fixed (its fix had introduced V1 and V2), U3 to U7 fixed, U8 partly (V5). The tests named are in
tests/test_review5.py. "Probe" is its reproduction script (docs/reviews/pass5/probes/), re-run on the fixed code.

| ID | Sev | What was wrong | From | What changed | Proof |
|---|---|---|---|---|---|
| V1 | MEDIUM | On a library shorter than its window, once 5 failed picks had turned the following ones into tries, the scheduler handed the engine the same damaged file every 10 seconds for good, and playable episodes were never offered. A small station that added six new episodes with damaged files went to the standby clip until a person acted (probe: 0 aired in 6 hours; 12 before the fourth round). | Introduced (U2 fix, W14). | The second judgment of a fallback pick now moves on: episodes rested by real airings are offered first, the least-offered first, each at most twice in one spell. (This row first went on to say that the first answer then takes the whole library in turn and so reaches the files that play. The sixth review showed that was false: X1, X2, section 7.) | V1BadFilesDoNotHoldTheStreamTests (5 tests; the fifth added under W18). Probe: 12 aired in 6 hours in every case where 12 fit (one case: 6, the most that fit), as before the fourth round; control case unchanged. Mutants: 5. |
| V4 | MEDIUM | Started by root, `run.sh` checked the library with root's full rights, while the engine runs with those rights dropped. Files the engine could not open passed every check, and the station aired what was left over and over with nothing said. | There before; the fourth round's README claimed it was covered. | One list of settings (user, groups, all capabilities dropped, no new privileges) is used for both the start-up checks and the engine. | Test of the script's text (U1 tests in tests/test_review4.py). Probe: its two cases differ by exactly these settings. Not run as root end to end (section 13). |
| V2 | LOW | With on-air reports lost while episodes aired, one skipped damaged file pulled the average gap under the line, and an episode that really aired was recorded as a try, resting nothing later (probe: 2 real repeats in 1 of 20 runs). | Introduced (U2 fix). | Each of the last 5 gaps must be short, not their average: one gap as long as an episode ends the run. | V2OneGapBreaksTheRunTests (4 tests). Probe: 0 aired picks recorded as tries, 0 repeats in 20 runs. Mutants: 3. |
| V3 | LOW | Four deliberate defects at the edges of the try rule passed every test. | Introduced (new code, thin tests). | Tests at each edge: four failed picks are not tries and the sixth is; an episode a little shorter than its catalog length is no retry; the shortest episode sets the pace; the second judgment keeps the count rule. | Probe: the two of its defects that still apply are caught; the other three target code that no longer exists, and the same defects written against the new code are in scripts/dev/mutants.py and caught. |
| V5 | LOW | Three statements again said more than the code did: that a failing engine "is handed a different file each time" (false: V1), that `run.sh` lists every file the engine may not open (false for root: V4), and the lost-reports limit, which left out its consequence (V2). | Author's error, a fourth time. | Each corrected in place: the U2 row of section 5, the README, section 13 (numbered 10 then). | This document. |

Found by the author while fixing these:

| ID | Sev | Finding | Status |
|---|---|---|---|
| W17 | MEDIUM | The fix for V1 cannot keep one promise of the U2 fix in full. A test of the fourth round required that a spell of 60 minutes with nothing playing costs the window nothing. That only held because every fallback was judged without tries, which is V1. A scheduler cannot tell a dead disk from damaged files; it has to move on at some point. | The test was changed, and says why: up to the point where every rested episode has failed twice (about 33 minutes in that test) nothing is spent; beyond it, at most one episode comes back early. The sixth review judged the change correct: the old assertion could hold only by never offering an episode inside its window while nothing plays, which is V1 itself. It also found that the bound did not hold with the engine's prefetch (X2), and that the sweep first quoted here was in a script this repo leaves out. Both fixed: section 7. |
| W18 | LOW | The first run of the new mutants left 4 of 12 alive: two of the new tests did not reach the code they were written for, one test used the very constant it should have pinned, and one line was a shortcut that changes no result. | FIXED before it was committed: the two tests rewritten, a test added that each rested episode is offered in turn, the constant written out, the shortcut removed. |

## 7. The sixth independent review: 4 findings

A sixth cold read, short and aimed at the fifth round's fixes (commit 58c0c10). Verdict: "SHIP AFTER" (correct
X4; X1 to X3 may ship as stated limits). No CRITICAL, HIGH or MEDIUM finding. It judged V1 fixed for every
reported case, V2 to V5 fixed, and the W17 test change correct. All four findings were fixed rather than
stated. The tests named are in tests/test_review6.py. "Probe" is its reproduction script
(docs/reviews/pass6/probes/), re-run on the fixed code.

| ID | Sev | What was wrong | From | What changed | Proof |
|---|---|---|---|---|---|
| X1 | LOW | With nearly all of a library damaged, the count rule kept every playable file out of reach for a whole spell: the first 5 failed picks and the episodes aired before them filled it, tries never moved it, and nothing offered its episodes. 1 airing in 72 hours with 1 good file of 12. | Introduced (U2 fix). | The rules for a spell now work in steps: rested episodes first, each twice at most; then the other episodes outside the count rule; then those inside it, oldest airing first, each twice at most (with a rested one again after each: X2, Y1); then the whole library in turn, the one handed out longest ago first. | X1PlayableFilesInsideTheCountRuleTests (3 tests). Probe: 1 good of 12, 12 aired in 12 hours (3 seeds); 2 good of 24, 12; 3 good of 40, 11; 4 good of 40, 12; control unchanged. |
| X2 | LOW | After a spell of an hour or more the fallback handed out one file every 10 seconds (tries were ordered by planned start, and those all tied), and because the engine fetches the next episode the moment one starts, before its report, the first two episodes back on air could be the same one, or two early airings. | Introduced (V1 fix). | Inside a spell, episodes are ordered by when they were last handed out. The episode handed out last is never handed out next while there is another. After an episode inside its window has been handed out (it may be going on air), the next is a rested one when one exists. | X2NoRepeatsWhenASpellEndsTests (3 tests) and X2LastFileNotHandedOutNextTests. Probe: different first two picks in all 10 cases; at most 1 early airing in both engine models. Spell sweep (section 1). |
| X3 | LOW | Three plausible wrong changes to the spell rules passed every test: three offers instead of two, the rules also replacing topic-relaxed picks, offers counted by id only. | Introduced (new code, incomplete tests). | A test that each rested episode is offered exactly twice before any early one; one that a topic-relaxed pick in a spell keeps its rules; one that a renamed file keeps its offers. The spell-rule mutants were rewritten for the new code (14). | Probe: its three survivors, written against the new code, are in scripts/dev/mutants.py and caught. |
| X4 | LOW | Four statements claimed more than the code did: the README's "then the rest of the library in turn, so damaged files cannot keep playable ones off the air"; "one, never more" early airing (W17 and section 13), backed by a sweep in a script this repo leaves out; "12 aired in every case" in the V1 row; and a process limit for the start-up checks, which they did not have. | Author's error, a fifth time. | The README row and the W17, V1 and section 13 text rewritten for the new rules; the sweep is now scripts/dev/spell_sweep.py, in the repo and in section 1; the start-up checks get the same process limit as the engine (one list of settings). | This document; the spell sweep. |

Found by the author while fixing these:

| ID | Sev | Finding | Status |
|---|---|---|---|
| W19 | LOW | One of the new mutants first survived: no test reached the rule that the episode handed out last is not handed out next, because the order of offers already avoids it in a natural spell. It matters when that episode is the only rested one with an offer left, the case the prefetch makes dangerous. | FIXED before it was committed: X2LastFileNotHandedOutNextTests builds that case. A fifteenth mutant (the spell rules used with no try in history) was dropped as equivalent: without tries nothing is rested in either view, and the steps then give the same answer as the ordinary fallback. |

## 8. The seventh independent review: 3 findings

A seventh cold read, short and aimed at the sixth round's fixes (code ca5a029, documents 2e33ee3). Verdict:
"SHIP AFTER" (correct Y1 and Y2; no code change needed). No CRITICAL, HIGH or MEDIUM finding. It judged X1
to X3 fixed, X4 partly fixed (Y1, Y2), and agreed that the mutant dropped in W19 is equivalent. It built
partial damage, flaky storage, damage that comes and goes, bumpers, a restart, clock steps, a rename, a
disabled episode, a lost report and two spells back to back, and found no repeat of a file, no more than one
early airing in any of them, and no crash. Its probes are in docs/reviews/pass7/probes/.

| ID | Sev | What was wrong | From | What changed | Proof |
|---|---|---|---|---|---|
| Y1 | LOW | The README and section 13 said rested episodes are offered "each twice at most" and that a damaged episode costs "up to two requests". The step that keeps two early airings apart hands out a rested episode again after each early one, without a cap, so a damaged rested file is handed out about every other request once a spell has moved past the rested ones (5 to 23 times in its probes). The behavior is needed: with a cap, two early airings can follow each other (20 tests fail). | Introduced (this round's statements). | The README row, section 13 and the X1 row say what the code does. | Its probe: offers per rested episode 5 to 23, as now stated. |
| Y2 | LOW | "One [early airing] at most per spell (on a library longer than its window)" is false for a library only a little longer than its window: the spell's first 5 failed picks are ordinary picks, rest a full window and use up the few rested episodes, and then two early airings can follow (12 episodes with a 10-hour window, 100 with 96 hours). The code before the sixth round did the same. The spell sweep only covers windows of 40 to 56 percent of the library. | There before; the claim was this round's. | Stated as it is: one at most when the window is at most about 60 percent of the library (the README's rule of thumb); with a window close to the library's length, two can. The sweep's VERIFIED is limited to its libraries. | Its probe: 2 for 12/10 h, 24/20 h, 100/96 h; 1 for 100/90 h and 60/50 h. |
| Y3 | LOW | The rule that the episode handed out last is never handed out next matches by file as well as by id, but no test reached the file half: matching by id only passed every test. | Introduced (new code, test gap). | A test in which the file just handed out is renamed before the next pick; the mutant is in the list. | X2LastFileNotHandedOutNextTests (2 tests). Mutant caught. |

## 9. After publishing: two documentation audits (23 and 17 findings) and eight re-reads (10, 8, 8, 10, 6, 11, 5 and 7)

After 0.3 was published, two fresh auditors, one on each of two different models and neither seeing the
other's work, checked every statement in README.md, the templates, this document and docs/reviews/README.md
against the code. A ran every command in the README that needs no stream key or YouTube; B, without Docker,
every one that needs no Docker either. Most findings overlap; they are merged here. "A" and "B" give each
auditor's own ID. Fixed in 0.3.1. The audits' and re-reads' own reports are not published (they name the
machine and its local paths); their IDs are given so that each row can be matched to them.

| ID | Sev | What was wrong | Found as | What changed |
|---|---|---|---|---|
| Z1 | HIGH | 50 of the 68 reproduction scripts under docs/reviews/ found the repository from their own location. They were moved one folder deeper when published, so the Python ones crashed, and many of the shell ones exited 0 printing results from a script that never ran. | A D1 | Each now goes one folder further up. All 35 Python scripts were run in a copy of the tree, and every shell script's repository path was resolved. Their temporary folders were missed: Z13. |
| Z2 | HIGH | The README never named `ALERT_WEBHOOK`. Without it the watchdog's alerts and daily report reach nobody: a stranger following the README had no notifications and was not told. | B D1 | Step 5 sets it, says what it must accept, and says what happens without it. |
| Z3 | MEDIUM | `check --durations` did not name a missing library file, although the README said it names each one: it only counted it, and exited 0. | A D3, B D2 | Code: a missing file is now listed by name and counts as unreadable (a test, a mutant). |
| Z4 | MEDIUM | The README's first three promises (no repeat inside the window, topics spaced, no loop) hold only for a library longer than its window. | B D3 | Stated with that condition, and what a shorter library does. |
| Z5 | MEDIUM | An example title in the README was not a made-up one. | A D2, B D4 | A made-up title. |
| Z6 | MEDIUM | Not said: Docker must be usable without sudo; the first run downloads the engine image (internet once); how to install PyYAML and ffmpeg; the "ten minutes" did not count the image build. | A D18, D19, B D5 | "What you need" and "Try it" say so. |
| Z7 | MEDIUM | `all_checks.sh` "about 50 minutes": it takes about two hours (the mutation check is most of it), and its Python 3.10 part needs network access. | A D18, B D6 | README and the script's own header give the measured time and `--quick`. |
| Z8 | MEDIUM | The proof date was a day early, and this document said the commits after the measured one change documents only, though a test's sample title and two comments also changed. | A D8, D10, B D7, D12 | Corrected; the evidence is measured again on the new commit. |
| Z9 | MEDIUM | "If the clock reads earlier than the newest history entry, no episode is picked": only when it is more than 5 minutes earlier. | A D4, B D8 | "More than 5 minutes" in both places. |
| Z10 | MEDIUM | The never-airing alert also waits for the grace period (5 minutes by default), and tries start after 5 fast picks with no on-air report, not after the episode on air ended. | A D5, D7 | The README row says both. |
| Z11 | MEDIUM | `fix-clock` "shows the entries dated in the future": it says how many and the newest one's date. | A D6, B D9 | Corrected. |
| Z12 | LOW | Smaller facts: ids must start with a letter or digit; "within a frame" is 0.04 s; alerts carry the error on one line, up to 300 characters; the scheduler's command list left out `fix-clock`; `.env`'s OVERLAY and VIDEO_KBPS were never explained, nor that the stream is always 1080p30 whatever `format:` says; the station "outside this repository" while every example put it inside, with no command to create it; the systemd example's path assumed a folder named playout; "Fallback pick" was defined too narrowly; a V1 test count; the build plan named in R13 is not in the repository; AUDIT-0.1 and AUDIT-0.2 did not say on their face that they are history; .gitignore named development files the repository does not have. | A D9, D11 to D17, D20 to D23; B D10, D11, D13 to D17 | Each corrected in place. |

Two more fresh readers, again one on each model, then re-read 0.3.1 as first fixed (the public history's second
commit, 9cc8707; Z23) against those 40 findings, without Docker. They judged 36 and 37 of the 40 fixed and the rest
partly fixed (completed below as Z13, Z14, Z19 and Z20), and found 10 and 8 new faults, most of them brought in by
the fixes. Following one of them (Z22), the author found a defect in code. "C" (the same model as A) and "D"
(as B) give each reader's own ID. Fixed in 0.3.1.

| ID | Sev | What was wrong | Found as | What changed |
|---|---|---|---|---|
| Z13 | HIGH | The Z1 repair stopped at the first path. 14 reproduction scripts of the fourth to seventh reviews kept their temporary files in a `review/` folder at the top of the development tree. Three of them did not create it, so on a fresh copy `mktemp` failed, the folder variable was empty, and their files were aimed at the root of the file system (one at `/bin/timedatectl`; only an ordinary user's lack of rights stopped it); they then printed results and exited 0. The other 11 created `review/` in the copy, which .gitignore no longer covered. | C E1, D E1 | They now use `docs/reviews/passN/scratch/` (ignored by git), create it first, and stop if they cannot; the five that copy the repository leave that folder out of the copy. docs/reviews/README.md says so, and names the three scripts that cannot run as they stand. VERIFIED: in a fresh copy of the tree, as an ordinary user, u8, u9 and u11 run and write only inside the copy, and no `review/` folder appears. |
| Z14 | MEDIUM | The README's first sentence still promised "never repeats" with no condition, and its bullets said "longer than the window", which is not enough: with a library only just longer than its window there is no choice left, topics cannot be spaced and the order is a fixed loop (D ran 97 episodes of just under an hour against a 96-hour window: a loop of 97). The window also has known exceptions (section 13). | C E2, D E5 | The first sentence and the bullets say "comfortably longer" (the 60 percent rule of thumb), name the exceptions, and say what a library only just longer does. |
| Z15 | MEDIUM | The README named Discord for `ALERT_WEBHOOK`, but the watchdog sent its alerts with Python's default User-Agent, which Discord's front end refuses. Every alert and daily report would have been lost, with one log line each. The webhook had only been tested against a local receiver, and the README did not say so. | C E4 | Code: alerts name their sender (`REPRISE-watchdog`); a test and a mutant. VERIFIED by a request to a Discord webhook address that does not exist: Python's default User-Agent got "403, error code 1010" from the front end; the named one reached Discord's own "Unknown Webhook" answer. No alert has been delivered to a real channel: the README says so, gives a one-line test to send, and lists it under "Not yet proven". |
| Z16 | MEDIUM | Z5's first wording, and a line in docs/reviews/README.md, said more about the replaced example title than the fix needed. | C E9 | Both reworded. |
| Z17 | MEDIUM | The test added for Z3 sat in a class that is skipped as root, so it never ran in the Python 3.10 check, which runs as root; the README's "6 skipped" became 7. | C E3, D E2 | The test moved to a class that runs as root too (Z18MissingFileWarnsAndStartsTests). Later rounds added tests that need an ordinary user, so the Python 3.10 check now runs as one (Z30): none is skipped there, and section 1 shows it. |
| Z18 | LOW | That test could not tell a warning from a refusal: its station's other files were not media, so the command refused (exit 4) and the test only asked for "not 0". A change that made one missing file refuse the whole start passed all tests. | D E3 | The test uses real clips and asks for exit 2 and "2 of 3 can be read"; a mutant for that change. |
| Z19 | LOW | The `all_checks.sh` run time did not add up: 116 minutes with 83 of them the mutation check, but about 20 without it. | C E6, D E4 | All three numbers come from one measured run (section 1). |
| Z20 | LOW | The README said picks become tries when each comes "sooner than the shortest of them could have played"; the rule is within three quarters of the shortest one's length. | C E7, D E8 | Corrected, and in two comments in the code and the U2 row above. |
| Z21 | LOW | Smaller statements in this document: Z12 credited a README fix (the YouTube row) to audit findings that do not contain it (now W20); "All are fixed in 0.3.1" was written before these re-reads; Z1 said two shell scripts exited 0 where at least seven did; this section said both auditors ran the Docker commands. | C E8, C E10, D E6, D E7 | Each corrected in place. |
| Z22 | HIGH | `check --durations` called a file in a folder this user may not enter "missing" and advised preparing it again (C E5, LOW). Checking that, the author found worse: before Python 3.14, Python's own file test raises an error for such a file instead of answering no. On Python 3.10 to 3.13, which includes the engine image's 3.13, one library file in such a folder made every pick stop with a Python error, so only the standby clip aired, and `check` stopped with the same error instead of naming the file. The README says such a file is skipped. | C E5; the author | Code: the scheduler tests library files, links and the standby clip in a way that answers no on every Python version, and names a file in a closed folder as such. Tests: the real case (as a non-root user, in the engine image too), and Python 3.10 to 3.13's behavior imitated so that it runs on any version and as root; a mutant for each of the three file tests and one for the naming. VERIFIED before and after: in the engine image, `check`, `check --durations` and `next` stopped with PermissionError on 0.3.1 as first fixed, and now name or skip the file. |
| Z23 | MEDIUM | Z5 and Z16 changed the current text only. The real example title stayed in version 0.3 as published, and in the first fix's notes that pointed at it, in the public history. | The author, after C E9; the owner's ruling | The public history was rewritten. In every version the example is the made-up title, the test data's topic is neutral, and the notes say only that an example title was replaced (the re-readers read the first fix under its name from before the rewrite; it differed from 9cc8707 in those two notes only). Each commit keeps its message, author and date; v0.3 names the rewritten first commit; the public repository was replaced, so the earlier commits are not in it. The evidence in section 1 was measured on the rewritten history. |

Two more fresh readers, one on each model, then re-read the fixes above (the third commit of the public
history, b7e66e9, under its name from before the rewrite: the same files), without Docker. Both judged the code changes
correct (one of them: "the first round whose fixes I could not break"), and Z22 held on Python 3.10 to 3.12 and 3.14 in
every shape they built. They found 8 and 10 new faults, none HIGH. "E" (the same model as A) and "F" (as B)
give each reader's own ID. Fixed in 0.3.1.

| ID | Sev | What was wrong | Found as | What changed |
|---|---|---|---|---|
| Z24 | MEDIUM | The README's test alert could look like a success when nothing was sent. With `ALERT_WEBHOOK` empty (likely: the watchdog command above it held the terminal, so the test was typed in a new one), it printed the same single line as a delivered alert. An address answering with a redirect looked delivered too: Python followed it as a GET, without the message. | E F1, F F1 | The test line comes before the watchdog, in the same terminal, and refuses an empty variable; the README says the message arriving is the only proof. Code: an alert answered by a redirect is reported as not delivered and not followed (a test with a local receiver, a mutant). |
| Z25 | LOW | Z22's fault was left in prep and the watchdog, and in the scheduler's copy of the last good catalog: a folder the user may not enter ended `prep.py add` (on Python 3.10 to 3.13) or `prep.py catalog` (on every version) in a Python traceback, and on 3.10 to 3.13 stopped each watchdog check early; on 3.14 the watchdog read such a state folder as "no history yet". | E F2, F F2, F F3 | No program uses pathlib's file tests any more (a test reads the three programs and fails on any). The watchdog treats a state folder it may not enter as unreadable, not as empty (a test, mutants). |
| Z26 | LOW | Wrong messages beside Z22: a standby clip in a folder the user may not enter was called "missing"; prep called such a master "not found", and any other file or folder it could not use ended in a traceback. | E F3, F F4 | Each is named as what it is, and prep turns any such error into its own error, without a traceback (tests, mutants). |
| Z27 | LOW | The test that imitates Python 3.10 to 3.13 looked at every folder name on the path, so it failed when the temporary folder lay under a folder named `media` or `closed`. | F F5 | It looks only below the test's own station. |
| Z28 | LOW | Smaller statements: Z13 said four probes copy the repository (five do) and that all 14 stop if they cannot make their folder (three did not); a section 10 row reused the ID W11; this section cited reports the repository does not hold without saying so, and left Z20 out of the completed partial fixes; the new test file named a row that did not exist; two commit names would not survive the history rewrite (Z23). | E F4 to E F8, F F6 to F F10 | Each corrected in place; the three probes now stop too. |

Two final fresh readers, one on each model, then checked all the public documentation, every commit of the
rewritten history and the fixes above (35d50f8, the public history's fourth commit), without Docker. Neither could break the code; every commit and
the tag v0.3 carry the company identity only and neither the old title nor the wording that pointed at it. They
found 6 and 11 faults, none HIGH. "G" (the same model as A) and "H" (as B) give each reader's own ID. Fixed in
0.3.1.

| ID | Sev | What was wrong | Found as | What changed |
|---|---|---|---|---|
| Z29 | MEDIUM | This document printed the names of two commits of the history Z23 removed. Both lead to the old title wherever a host still serves unreachable commits, and a mirror push from the author's copy would have sent the old commits back. | H G1, G G6 | Both names taken out of the current text; two earlier commits of the published history (b7e66e9, 35d50f8) still print them, which is harmless because the public repository was deleted and created again, so no host holds the commits they name. It was filled with the rewritten branch and tags by name, never by a mirror push. |
| Z30 | LOW | The tests that need an ordinary user (12 by then) never ran in the Python 3.10 check, which ran as root; Z17 still said 7. | G G2, H G4 | The Python 3.10 check runs as an ordinary user, as the engine does: none is skipped there (section 1). |
| Z31 | LOW | A standby clip that is there but may not be read passed `check`, which says it passes only if a stream could run. | H G8 | `check` names it (a test, a mutant). |
| Z32 | LOW | `prep.py add` with a library folder it may not write measured the whole master first and then failed with ffmpeg's own words. | H G9 | It refuses before reading the master, by name (a test, a mutant). |
| Z33 | LOW | A `REPORT_HOUR` past 23 was accepted and the daily report never came. | H G10 | Refused by name, like every other setting it cannot use (a test, a mutant). |
| Z34 | LOW | Two new tests sent their request through a proxy when the machine had one set, and failed there. | H G3 | They reach the local receiver directly. |
| Z35 | LOW | Smaller statements: Z13 still said four probes copy the repository; Z25 limited the `prep.py catalog` traceback to Python 3.10 to 3.13 (it came on every version); a quote was given as both readers' words; the scheduler's own description kept the promises Z4 and Z14 conditioned; a commit was called the third 0.3.1 commit (it is the second); `all_checks.sh` was said to run every check (not the soak); a development commit name stood among public ones without saying so. | G G1, G G3 to G G5; H G2, H G5 to H G7, H G11 | Each corrected in place. |

Two last fresh readers, one on each model, checked ff00580 (the public history's fifth commit) the same way,
without Docker. Neither could break the code, and every commit and the tag were again free of the old title
and of any pointer to it. They found 5 and 7 faults, all LOW. "K" (the same model as A) and "L" (as B) give
each reader's own ID. Fixed in 0.3.1; these last fixes were checked by the author and the evidence run, not by
another cold read (section 14).

| ID | Sev | What was wrong | Found as | What changed |
|---|---|---|---|---|
| Z36 | LOW | The watchdog took `nan` and `inf` as numbers: for `REPORT_HOUR` that ended in a traceback, for `STALL_GRACE_S` a frozen engine was never called hung. An `ALERT_WEBHOOK` without http:// or https:// was accepted at start and only reported each time an alert was lost, and half of the YouTube settings turned the YouTube check off without a word. | K J2, L J2 | Each is refused by name at start (tests, mutants). |
| Z37 | LOW | `prep.py add` with a catalog it may not write measured and encoded the whole master, left the file in the library without a catalog entry, and only then stopped. | L J3 | It refuses before any work (a test, a mutant). |
| Z38 | LOW | Smaller statements: Z29 said both old commit names were taken out (two earlier commits still print them) and that one leads to the old title (both do); Z32 said the old prep "encoded" the master (it measured it); the comparison line in section 1 stopped one commit short; the top said every commit name here is of the development history; the README said `all_checks.sh` runs every check (not the reviewers' scripts, nor the soak); `mutants.py` did not state its options and started the full run on any other argument; the scheduler said `check` passes only if a stream could run, though it does not play the standby clip (now a known limit, section 13). | K J1, K J3 to K J5; L J1, L J4 to L J7; H G6 | Each corrected in place; `mutants.py` states its usage and refuses an argument it does not know. |

## 10. Found by the author while fixing

| ID | Sev | Finding | Status |
|---|---|---|---|
| W1 | MEDIUM | The new clock rule had a trap: if the clock ran ahead for a while and was then corrected, history held entries "from the future" and no episode would have been picked until real time caught up. | FIXED with `fix-clock`, which then needed S2. |
| W2 | MEDIUM | The wrong-clock message contained the current time, and the watchdog re-sends a config alert whenever its wording changes: one alert per minute. | FIXED: the message is the same every time. |
| W3 | LOW | An unreadable history looked the same as "no history yet", which is answered with a restart. A file locked for a moment could have cost a restart. | FIXED: unknown is its own answer. |
| W4 | LOW | Opening a damaged history file left a file handle open. | FIXED. |
| W5 | LOW | One of the new mutants survived its first run: nothing read the "distinct" count of the report for a renamed file. | FIXED: the test reads it. |
| W6 | INFO | An existing watchdog test asserted that 8 failed checks in 7 minutes raise no alert. That is R1 itself, written down as correct behavior. | The test was changed: its blips are now two hours apart, and R1RestartLoopTests covers the case it used to wave through. After the second review the author's own test of the count rule (`test_floor_sizes`) was rewritten for the new rule, the fix-clock test was given `--apply`, and a simulation test was removed (wrongly: T9). After the third review two of the second round's tests were replaced: one said an unknown clock state may be applied (that was T6), one read the wording of `run.sh`. |
| W7 | LOW | The fallback pick (library shorter than the window) ignored the count rule. | FIXED. |
| W8 | LOW | Working out the latest start of a pick with a lost report read every later history row. | First fix: stop at the first later report. That was still slow for a long run of picks that never aired, which a station of unreadable files produces in a day (T2). Final fix: history is read in one pass. |
| W9 | LOW | A watchdog whose own checks failed every time only wrote to its log. | FIXED: after 3 failures in a row it alerts, repeats hourly, and says when it can check again. |
| W10 | LOW | The first full run after the second-review fixes left 2 of 167 mutants alive. One showed a real gap: the list of recent airings was kept by id, so a renamed file lost the count rule and the never-twice-in-a-row rule (the time rule still held it). The other showed that only an absolute link was tested for leading outside the station. | FIXED: the list follows the file, with a test decided for every seed instead of by one draw (RenamedFileTests); a relative link is tested too. The run in section 1 is the one after this. |
| W20 | LOW | While fixing the documentation audits: the README's YouTube row said "one restart, then an alert"; both happen at the third check in which YouTube reports the broadcast not live. | FIXED in the README (Z21). |
| W21 | LOW | The first evidence run after the last checks left one of 250 mutants alive: with Z37, the only test that reached prep's last-resort error handler stopped earlier, so removing that handler went unnoticed. | FIXED: a test reaches it another way (`prep.py catalog` with a catalog it may not write); the run in section 1 is the one after this. |

## 11. The third pass (commit b60c198), recorded here because it had no document

Before the first independent review the author made a third pass, which that review then read:

- A simulated engine was built to attack the scheduler with random crashes, bumpers, lost reports and damaged
  files (now `scripts/dev/fuzz.py`). It found two real defects, both fixed: after a lost report and a restart
  the scheduler forgot an episode that had aired; and picks skipped for damaged files could hide the
  episode on air from the watchdog's hang detection.
- A history file that cannot be written now fails the station check (it used to pass).
- Misspelled settings in config.yaml and misspelled fields in catalog.yaml are refused by name instead of
  being ignored.
- `scripts/dev/live_run.sh` and `scripts/dev/soak.sh` were added.

## 12. Still open

| ID | What | Why it is open |
|---|---|---|
| O1 | The YouTube live check has never been run against YouTube. It is not known whether YouTube keeps reporting a broadcast as live while its ingest is stalled. | Needs an API key and a real broadcast. Until then, treat "is it really live" as not answered. |
| O2 | No real ingest, no real episode masters, no multi-day run, no CPU measurement on modest hardware. | Needs a channel and real files. One unlisted test stream answers all four. |
| O3 | Packages added to the engine image (python3, ffmpeg, fonts) are not version-pinned. | Pinning Debian package versions breaks rebuilds when the archive moves on. Accepted; the base image is pinned by digest. |
| O4 | Only Linux has been tested. The helper scripts use GNU tools. | No other host was available. The README says Linux. |
| O5 | The sixth-review fixes (section 7) were read cold once, by the seventh reviewer, who found statement errors and a test gap, both fixed (section 8); no scheduling code changed after that read. | Each earlier review found faults in the fixes before it. The first weeks of a real test stream are the next check. |
| O6 | A frozen engine is noticed only when the episode it froze in should have ended: up to an episode length of frozen picture before the first restart, and two before the first alert. | The watchdog has no direct view of the outgoing stream. The YouTube check (O1) is meant to be that view. |

What the reviewers could not check, and what was done about it:

| Gap | Now |
|---|---|
| Python 3.10 at runtime | VERIFIED: the unit tests pass on 3.10 (section 1). |
| Overlay off | VERIFIED: demo run with the overlay off (section 1). |
| Docker log growth | FIXED: `run.sh` caps the engine log at 3 files of 10 MB. Live run checks it. |
| Container hardening | DONE in part, for the engine and since V4 and X4 for the start-up checks too: all capabilities dropped, no new privileges, a process limit. The container's file system is not read-only. |
| Soak | VERIFIED: section 1. |
| Alerts to a real webhook service | Not tested. A request reaches Discord's own webhook check (Z15); no alert has been delivered to a real channel. |
| A real boot with a dead clock battery; a Docker that logs to journald; a watchdog run as root beside an engine run as a user; the watchdog under systemd | Not tested. The first two are handled by reading (the count rule; the named log driver). |
| YouTube, real masters, multi-day runs, other hosts | Open: O1, O2, O4. |

## 13. Known limits (by design, not defects)

The window can still be broken in these cases. Each is stated because an earlier audit claimed "never":

- If every on-air report is lost for a whole window, a pick counts from its planned start, which can be one
  bumper early. The daily report shows this state as "picked with no on-air report". VERIFIED by test.
- With a wrong clock, the count rule holds the window only as far as it reaches: half the library at most.
  A library shorter than twice the window is only partly covered while the clock is wrong. INFERRED.
- The same content saved as a second file is a second episode. INFERRED.
- A library shorter than the window cannot hold it: the scheduler then airs whatever has rested longest and
  says so (`check`, `simulate` and the daily report all show it). VERIFIED.

Other limits:

- The real gap between two airings is normally the window plus up to one episode. After the machine was
  off for days, recently aired episodes still wait out the count rule, so some rest longer than the window.
- One incident can produce both a "DOWN" alert and a restart-loop alert. VERIFIED (live run).
- Two unrelated hangs inside one day raise the repeated-hang alert, once, at the second hang. That is
  intended: a healthy engine does not hang.
- An episode whose catalog length is too short by more than the grace period is cut off by a hang restart
  at every airing. One such airing raises no alert; the second inside a day does. `check --durations`
  finds the cause.
- A master whose picture and sound start more than half a second apart is refused; prep does not line
  them up.
- If every file is damaged (readable, but not playable), the standby clip airs until someone acts on
  the watchdog's alert. History gains a try every 10 seconds meanwhile; tries rest nothing, but the
  first 5 failed picks of such a spell are ordinary picks and those 5 episodes rest a full window.
- The never-airing alert comes one episode length plus the grace period after the trouble starts at
  the latest, because picks made while an episode is on air are not counted.
- A pick becomes a try only when each of the last 5 requests came sooner than three quarters of the
  shortest of those episodes could have played. If on-air reports are lost and 5 files in a row then
  fail, the next episode is recorded as a try although it airs, and once reports work again that
  airing rests nothing: the episode can return inside its window. INFERRED; the fifth reviewer's
  script for the milder case (lost reports, single damaged files) shows 0 such airings in 20 runs.
- In a spell where nothing plays, after its first 5 failed picks: rested episodes are offered first,
  least-offered first, each twice at most; then the other episodes outside the count rule; then those
  inside it (the newest airings), oldest airing first, each twice at most; then the whole library in turn,
  the one handed out longest ago first. The episode handed out last is never handed out next while there
  is another. After an episode inside its window has been handed out, the next is a rested one when one
  exists, whatever its offers, so two early airings never follow each other; once the spell has moved past
  the rested episodes, a damaged rested file is therefore handed out about every other request (5 to 23
  times in one spell in the seventh reviewer's probes). A playable file is always reached in the end. Once
  the rested episodes have had their two offers, one episode back on air may be inside its window: one at
  most per spell, whether the engine reports the first episode before fetching the next or after, when the
  window is at most about 60 percent of the library (VERIFIED for windows of 40 to 56 percent:
  scripts/dev/spell_sweep.py ends a 180-minute spell at every one of its picks on three such libraries).
  With a window close to the library's length, the spell's first 5 failed picks use up the few rested
  episodes and two early airings can follow (the seventh reviewer's probe; the same before this round). On
  a library shorter than its window nothing is rested and every airing is a fallback anyway. With most of a
  large library damaged, reaching the playable files can take up to about five requests per episode in the
  library (INFERRED from the steps; 2.0 to 2.6 measured by the seventh reviewer). Weights and topic gaps are
  not consulted for episodes offered this way.
- An engine that crashes on a damaged file in a loop: each restart turns up to 5 picks into dropped
  picks, which rest a full window. INFERRED by the fifth reviewer; not run.
- When root starts `run.sh`, the start-up checks now drop root's special rights as the engine does.
  The shared settings are checked by a test of the script's text and the reviewer's script shows
  the two cases differ exactly by those settings; `run.sh` as a whole has not been run as root.
- Rootless Docker and user-namespace remapping are not tested. There a group id outside the mapped
  range (common on domain-joined machines) may make Docker refuse to start the container. LIKELY.
- The engine's container is given the groups of the user who started it. Access granted some other
  way (an ACL naming that user, a network mount with its own rules) is not tested.
- The library must be inside the station folder. A link to another disk is refused; put the station folder
  on the big disk instead.
- Prep uses the first picture track and the first sound track of a master, and does not deinterlace or
  convert HDR. Not tested on real masters.
- A real master whose own header is off by more than 2 seconds is refused until `--accept-length` is given.
  How common that is among real masters is not known.
- If the loudness target cannot be reached without clipping, ffmpeg quietly reverts to its one-pass mode. LIKELY.
- `check` tests that the standby clip is there and may be read, not that it plays: an empty or damaged
  standby.mp4 passes. Make it with `prep.py standby`, which verifies what it writes. What the engine does with
  a damaged one is not tested (LIKELY: it fails at start, which the watchdog reports as a restart loop).
- `check --durations` allows the catalog to differ from the file by 2 seconds or 2 percent, whichever is more.
- The engine prints one harmless cache warning at each start.
- The prep tests need ffmpeg; without it they are skipped, not failed.

## 14. How this was done

1. A second model, given only the repository and an instruction to distrust the author's tests, reviewed it
   cold and wrote reproduction scripts for what it found (15 findings).
2. Each finding was fixed with a test written to fail without the fix, and a deliberate defect added to the
   mutation list for each new rule. Survivors were treated as findings (W5).
3. The reviewer's reproduction scripts were re-run against the fixed code.
4. The new code was read again line by line for failure behavior (W1 to W4, W7 to W9).
5. A fresh instance of the reviewing model was then given the fixes, the first review and the first version
   of this document, and told to break each fix (7 new findings, 3 partly fixed).
6. Steps 2 and 3 were repeated for those.
7. A third fresh instance was given all of that and told to break the second round (10 new findings,
   2 partly fixed). Steps 2 and 3 were repeated again.
8. A fourth fresh instance was given all of that, told to check this document hardest, and asked for a
   plain verdict (8 new findings, none HIGH). Steps 2 and 3 were repeated again.
9. A fifth fresh instance read only the fourth round's fixes and this document (5 findings, none
   HIGH, "ship after"). Steps 2 and 3 were repeated again.
10. A sixth fresh instance read only the fifth round's fixes and this document (4 findings, all LOW,
   "ship after"). Steps 2 and 3 were repeated again, and its limits were fixed rather than stated.
11. A seventh fresh instance read only the sixth round's fixes and this document (3 findings, all LOW,
   "ship after", documents and one test). Those were corrected; no scheduling code changed.
12. After publishing, two fresh instances of two different models each checked every statement of the
   public documentation against the code, running what could be run (section 9). Every finding was fixed.
13. Two more fresh instances, one on each model, re-read those fixes cold (section 9). Every finding was
   fixed, and the code defect one of them led to (Z22).
14. Two more fresh instances, one on each model, re-read the fixes of step 13 (section 9). Every finding
   was fixed.
15. Two final fresh instances, one on each model, checked all the public documentation, the rewritten
   history and the fixes of step 14 (section 9). Every finding was fixed.
16. Two last fresh instances did the same for the fixes of step 15 (section 9): 5 and 7 findings, all LOW.
   They were fixed and checked by the author and by the evidence run. With nothing above LOW left, no
   further cold read was made, so those last fixes have not been read cold.
17. Every proof was then run once, from scratch, on the commit named at the top of this document.

## Words used here

- Bumper: a short clip the engine plays between episodes.
- Cold review: a review by someone who has seen none of the work and is told to distrust it.
- Count rule: rule 6 of the scheduler; an episode waits a number of airings, whatever the clock says.
- Crash loop: a program that exits and is restarted over and over.
- Fallback pick: a pick made outside the normal rules: no episode had rested a full window, or the topic gap
  had to be relaxed. The daily report counts both.
- Fuzz: testing with many random situations instead of a few chosen ones.
- Grace period: how long the watchdog waits past the expected sign of life before calling the engine hung.
- Hang: the engine is running but has stopped asking for episodes.
- History: the record of what was picked and what aired.
- Last good catalog: the most recent catalog that loaded without error.
- Mutant: a copy of the code with one deliberate defect. A good test suite fails on it.
- On-air report: the engine telling the scheduler that an episode has started playing.
- Planned start: the start time the scheduler writes when it picks, before the episode airs.
- Probe: a small experiment aimed at one suspected weakness.
- Soak: letting the stream run for a stretch while measuring memory, CPU and drift.
- Spell: a stretch in which the engine is handed episode after episode and none of them plays.
- Try: a pick made during a spell. It rests nothing once an episode has aired after it.
- Station: the folder holding one stream's config, catalog, library, media and state.
- Other terms: see the README word list.
