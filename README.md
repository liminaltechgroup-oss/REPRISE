# REPRISE - a 24/7 live rebroadcast engine

Plays a library of episodes as one continuous live stream, in an order that is random and, while
the library is comfortably longer than a window you set, does not repeat an episode inside that
window. For any channel with a back catalog. (REPRISE was developed as "Playout": the engine, its
Docker image and its files still carry the name `playout`.)

With a library comfortably longer than the window (the rule of thumb under "The scheduling rules":
the window at most 60 percent of the library's hours):

- No episode repeats inside the cooldown window (default 96 hours), apart from the cases under
  "When something goes wrong" and in docs/AUDIT-0.3.md, section 13.
- Similar topics are spaced apart.
- The order never settles into a loop.

With a library only just longer than the window, no episode repeats inside it, but there is little
or no choice left and the order comes close to a fixed loop. With a library shorter than the window,
the episodes air in turn, the one that has rested longest first. `check` and `simulate` say when the
window is too long for the library. In every case:

- New episodes join by running one command.
- A standby clip carries the stream if anything fails. A watchdog restarts a stopped or hung engine,
  says so when the engine keeps failing, reports config mistakes by name, and can ask YouTube
  whether the broadcast is really live.
- Every rule is in one config file. The scheduler is one Python file with tests.

Status: version 0.3.1. It has been tested on generated clips only, never yet against YouTube or real
episodes. See "What has been proven, and what has not" at the end, and docs/AUDIT-0.3.md. Known limitations and open items are tracked in issue #1.

## How it works

```
masters -> prep.py (ffmpeg) -> library/ + catalog.yaml
                                   |
                         scheduler.py  (rules + history.db)
                              ^    |
            "on air" reports  |    v  next episode
                         Liquidsoap engine (in a container)
                         episodes + bumpers + standby + overlay
                                   |
                                 RTMP -> YouTube Live
         watchdog.py checks the engine, the config and (optionally) YouTube every minute
```

## What you need

- A Linux machine with a wired connection. The scripts are written for Linux and tested only there.
- Steady upload of at least 8 Mbps; 10 or more is comfortable. The stream itself is about 6.2 Mbps
  (6000 kbps video, 160 kbps sound) and needs headroom. That is about 2 TB of upload per month.
- Docker, usable by your user without sudo (on most systems: be in the `docker` group, so that
  `docker run hello-world` works). `run.sh`, the watchdog and the systemd unit all call `docker` as
  that user.
- Python 3.10 or newer with PyYAML, and ffmpeg (on Debian or Ubuntu: `sudo apt install python3-yaml ffmpeg`).
- Internet once, for the first run: it builds the engine image, which downloads the Liquidsoap image
  and a few Debian packages (about 1.2 GB on disk).
- Storage: about 2.8 GB per hour of library at the default 6000 kbps video and 192 kbps sound.
- CPU: the engine re-encodes the stream live. Budget 4 or more modern cores for 1080p30 (an estimate;
  not yet measured on modest hardware).

## Try it (no account; nothing is streamed out)

```
bash scripts/dev/make_demo.sh        # builds demo/ from generated test patterns
bash scripts/dev/run_demo.sh 100     # streams to a file for 100 s and checks it
bash scripts/dev/resilience.sh       # network loss, broken config, broken catalog, stopped engine
python3 -m unittest discover -s tests
```

With the engine image already built these take about ten minutes; the first `run_demo.sh` builds it
first (see "What you need").

`bash scripts/dev/all_checks.sh` runs every row of the evidence table in docs/AUDIT-0.3.md but the soak, and prints one PASS
or FAIL line per part. On a 32-core machine it took 125 minutes, 105 of them the mutation
check; `all_checks.sh --quick` leaves the mutation check out (20 minutes there). Its Python 3.10
part needs network access. The soak runs on its own: `bash scripts/dev/soak.sh`.

## Set up a real station

A station is a folder that holds your files. It can live anywhere; the examples use `~/station`.
Everything the stream uses must be inside that folder, and paths in config.yaml are relative to it:
the engine runs in a container that can see the station folder and nothing else. Run the commands
below from this repository's folder.

```
~/station/
  config.yaml          copy of config.example.yaml
  .env                 copy of .env.example, with your stream key (chmod 600)
  catalog.yaml         written by prep.py, edited by you
  library/             prepared episodes
  media/standby.mp4    plays when nothing else can (required; keep it short)
  media/bumpers/       optional short clips played between episodes
  state/               history.db and the last good catalog copy (created automatically)
```

0. Create the folder and copy the two templates:
   ```
   mkdir -p ~/station && cp config.example.yaml ~/station/config.yaml
   cp .env.example ~/station/.env && chmod 600 ~/station/.env
   ```
1. Prepare episodes. Masters are only read, never changed. Each one is measured, then encoded.
   ```
   python3 playout/prep.py --config ~/station/config.yaml add "/masters/My First Episode.mov" --title "My First Episode"
   python3 playout/prep.py --config ~/station/config.yaml add "/masters/Some Episode.mov" --cut 312 398   # removes 5:12-6:38
   ```
2. Make the standby clip, and any bumpers:
   ```
   python3 playout/prep.py --config ~/station/config.yaml standby /masters/standby.mov
   python3 playout/prep.py --config ~/station/config.yaml bumper /masters/ident.mov
   ```
   Prep checks its own work: a cut that runs past the end of the master is refused, and a prepared
   file more than 2 seconds longer or shorter than the master says it should be is not added to the
   library (usually the master is damaged or cut short; `--accept-length` keeps it anyway). A master
   whose picture and sound start more than half a second apart is refused: export it again. With
   `--cut` they must start within 0.04 seconds of each other, or the cut would shift the sound.
   `prep.py catalog` adds library files that are not in the catalog yet.
3. Edit `~/station/catalog.yaml`: add topics, weights and publish dates where you want them.
   Ids may use letters, digits, dot, dash and underscore, and must start with a letter or digit.
   `enabled` is true or false, without quotes. Write `file` as a path under the library folder,
   without `..`.
4. Check the station, then check the rules against your library:
   ```
   python3 playout/scheduler.py --config ~/station/config.yaml check --durations
   python3 playout/scheduler.py --config ~/station/config.yaml simulate --days 365
   ```
   `--durations` measures every file and compares it with the catalog. Use it after editing
   `duration_s` by hand. `run.sh` runs it at every start, inside the engine's container, and lists
   every file that is missing, may not be opened by the engine, cannot be read as media, or whose
   length is off. That is a warning and the stream still starts, unless the engine can read none of
   the files: then it refuses. That check runs with exactly the engine's rights, also when root
   starts `run.sh`. The engine runs as the user who ran `run.sh`, with that user's groups.
5. In YouTube Studio create a live stream and copy its stream key into `~/station/.env` (no quotes).
   That file also holds `STREAM_URL` (YouTube's ingest address, already filled in), `OVERLAY` (1
   draws the now-playing line, 0 leaves the picture clean) and `VIDEO_KBPS` (the stream's video
   bitrate, default 6000). Then:
   ```
   bash scripts/run.sh ~/station
   export ALERT_WEBHOOK='your webhook address'
   python3 -c 'import sys; sys.path.insert(0, "."); from playout import watchdog; watchdog.send_alert(sys.argv[1], "test")' "${ALERT_WEBHOOK:?set ALERT_WEBHOOK first}"
   python3 playout/watchdog.py --config ~/station/config.yaml
   ```
   `ALERT_WEBHOOK` is where alerts and the daily report go: a webhook that accepts a JSON body
   `{"content": "..."}`, as Discord's webhooks do. Without it they are only printed in the watchdog's
   own output, and nobody is told. The third line sends a test alert. The word test arriving in your
   channel is the only proof that alerts reach you; if it was not delivered, the line also prints
   why. Alerts have been delivered only to a local test receiver so far, never to a real Discord
   channel. The watchdog then keeps that terminal; run it in the same terminal as the `export`.
   Run `run.sh` and the watchdog as the same user, so both can write the history file.
   `run.sh` refuses to start when the stream address or key is empty, when the station fails its
   check, when the engine's container cannot use the station, or when the engine can read none of
   the library files. It creates the new engine before removing the one on air, so a failed start
   changes nothing. It will not replace an engine that is on air for a different station unless
   you pass `--replace`; to run two stations on one machine, give each its own `ENGINE_CONTAINER`
   name (for `run.sh` and for its watchdog).
   To keep the watchdog running across reboots, see `scripts/playout-watchdog.service.example`.

The stream is always 1920x1080 at 30 frames per second with a keyframe every 2 seconds (set in
`liquidsoap/playout.liq`); its bitrate is `VIDEO_KBPS` in `.env`. The `format:` section of
config.yaml shapes only the files prep makes; keep it at 1920x1080, 30 fps, or the engine rescales
and re-times every episode live.

## Day to day

| To do this | Do this |
|---|---|
| Add an episode | `prep.py add <master>`. It enters rotation at the next pick. |
| Rebuild an episode | `prep.py add <master> --id <id> --force`. The catalog duration is updated (if the entry is written on one line, prep says to set it by hand). |
| Pull an episode | Set `enabled: false` in catalog.yaml. |
| Air something more often | Raise its `weight` (2.0 is twice as likely). |
| Change the no-repeat window | Edit `cooldown_hours` in config.yaml. Read at every pick; no restart. |
| Check your edits | `scheduler.py check` (add `--durations` after editing lengths) |
| Rename an episode's id | Just edit it. The cooldown follows the file, so a renamed episode still rests its window. |
| See what aired | `scheduler.py history -n 50` |
| Daily health line | `scheduler.py report --hours 24` (exit code 1 if any repeat inside the window) |
| Stop the stream | Stop the watchdog first, then `docker stop playout` (or your `ENGINE_CONTAINER` name). In the other order the watchdog starts the engine again. |

## The scheduling rules

Each time an episode is needed:

1. Start with every enabled episode whose file exists and can be read.
2. Remove episodes that aired inside the last `cooldown_hours`.
3. Remove episodes sharing a topic with the last `topic_gap` episodes.
4. If rule 3 leaves nothing, ignore rule 3 for this pick. If rule 2 leaves nothing
   (the library is shorter than the window), air the episode that has rested longest.
5. Never air the same episode twice in a row when there is any alternative.
6. Whatever the clock says, an episode also waits until as many episodes have aired since as
   normally fit in the window (the window divided by the middle episode length), but never more
   than half the library. Clock times can be wrong; the order of airings cannot. This holds the
   window when the machine's clock was wrong for a while.
7. Draw one at random by `weight`. Episodes published in the last `fresh_days` get `fresh_boost`.
8. Record the pick, its file, its planned start, the pool size and the reason.

The engine reports each episode as it goes on air, so the cooldown is measured from real start
times. Where the truth is not known, the scheduler assumes the case that keeps the window safe:

- A pick whose on-air report was lost counts from the latest moment it could have started.
- A pick the engine fetched but never played (it restarted first) is left out of the reports, but
  still rests a full window, because it cannot be told apart from one that aired unreported.
- The same file under a new id is the same episode. Two ids may not name one file, by another
  spelling of its path, through a link or through a hard link; `check` refuses that.
- If the clock reads more than 5 minutes earlier than the newest history entry, no episode is
  picked until it is right again: the standby clip plays and the watchdog reports it.

Rule of thumb: keep `cooldown_hours` at or under 60 percent of your library's total hours.
`check` and `simulate` tell you if the window is too long for the library.

## When something goes wrong

| What happens | What the system does |
|---|---|
| Upload connection drops | Engine retries every 2 seconds and resumes by itself. |
| Engine stops or hangs | Watchdog starts or restarts it; alerts after 3 failed checks in a row. |
| Engine keeps failing after each restart | Alert once 3 restarts were needed inside an hour, whoever did the restarting (the watchdog or Docker), repeated hourly while it lasts. Alert at the moment of a second hang inside a day, and at further ones (at most one such alert an hour). One message once it has run an hour without a restart and has shown a new sign of life. A frozen engine can only be noticed once the episode it froze in should have ended. |
| Episodes are asked for but none gets on air | Standby clip plays. Once the episode on air should have ended, at least 5 more have been asked for with none airing, and the oldest of them is older than the grace period (5 minutes by default), the watchdog alerts (usually the files are damaged, or the disk is failing), repeats hourly, and says when an episode airs again. It does not restart the engine. After 5 picks in a row with no on-air report, each followed by the next request within three quarters of the shortest one's length, further picks are tries: they rest nothing (this can begin while the episode on air is still playing). Rested episodes are offered first, each twice at most. Then the others, the newest airings last, each twice at most, with a rested one handed out again after each of them, so that two episodes inside their window never follow each other. Then the whole library in turn. The episode handed out last is never handed out next. So a playable file is always reached, however many are damaged. Once the rested episodes have had their two offers, one episode back on air may be inside its window: one at most per spell when the window is at most about 60 percent of the library, as recommended above. With a window close to the library's length, two can. |
| Typo in catalog.yaml | Episodes keep airing from the last catalog that loaded. Watchdog alerts with the error (one line, up to 300 characters), and still restarts the engine if it hangs. |
| Typo in config.yaml | Standby clip plays. Watchdog alerts with the error and does not restart the engine. |
| History file damaged or not writable | Standby clip plays. Watchdog alerts with the error and keeps running. |
| The machine's clock is wrong | When it reads more than 5 minutes earlier than the newest history entry (a stale date at boot, or just after a spell of running ahead): standby clip plays and the watchdog alerts with the cause. Check the clock first. A stale date heals by itself when the clock syncs. Only if the clock is right now and ran ahead earlier: `scheduler.py fix-clock` says how many entries are dated in the future and the date of the newest, and `fix-clock --apply` re-dates them to now. It refuses while the system says its clock is not synchronized, or cannot say (`--clock-is-right` overrides). While a clock is wrong, rule 6 holds the window. |
| A library file is missing, or may not be opened by the engine's user (also when it is in a folder that user may not enter) | It is skipped. `check` reports how many and `check --durations` names each one. If that is every file: standby clip, and the watchdog alerts with the cause. |
| A library file is damaged | The engine cannot play it and moves on; the daily report counts it under "picked with no on-air report". `run.sh` and `check --durations` name the file. |
| YouTube is not showing the stream | With the YouTube check on: after 3 checks in a row in which YouTube reports the broadcast not live, one restart and an alert at the same moment, the alert repeated hourly. If YouTube gives no answer 10 checks in a row, the watchdog says the live check is not working. Without the check: nothing notices. Turn it on. |

Watchdog settings are environment variables, listed at the top of `playout/watchdog.py`:
`ENGINE_CONTAINER` (default `playout`), `ALERT_WEBHOOK`, `WATCH_INTERVAL_S` (60), `STALL_GRACE_S`
(300), `REPORT_HOUR` (9, local time) and, for the YouTube check, `YOUTUBE_API_KEY` (a free YouTube
Data API key) with `YOUTUBE_VIDEO_ID`.

## Files

| Path | What it is |
|---|---|
| `playout/scheduler.py` | The rules, the history, and the `next`, `check`, `fix-clock`, `history`, `report`, `simulate` commands (plus `aired` and `engine-start`, which the engine calls) |
| `playout/prep.py` | Normalizes masters, makes the standby clip and bumpers, maintains the catalog |
| `playout/watchdog.py` | Starts a stopped engine, restarts a hung one, reports restart loops and config problems, alerts, daily report |
| `liquidsoap/playout.liq` | The engine script: sources, standby, overlay, output |
| `Dockerfile` | Engine image: Liquidsoap (pinned by digest) plus Python |
| `config.example.yaml`, `.env.example` | Settings templates |
| `tests/` | The behavior contract. `python3 -m unittest discover -s tests -v` |
| `scripts/run.sh` | Checks a station and starts the engine |
| `scripts/playout-watchdog.service.example` | Keeps the watchdog running under systemd |
| `scripts/dev/` | Demo, proof, probe and mutation scripts |
| `docs/reviews/` | The seven independent reviews and their reproduction scripts |
| `docs/AUDIT-0.3.md` | The current record: evidence, the seven independent reviews and what was done about each finding, what is open |
| `docs/AUDIT-0.1.md`, `docs/AUDIT-0.2.md` | The two earlier audits, kept as history. Their numbers describe those versions. |

## What has been proven, and what has not

Proven on generated test clips (2026-12-10, Ubuntu 26.04, Liquidsoap 2.4.6 container). Every line can
be re-run with the scripts above; docs/AUDIT-0.3.md has the numbers and the commit they were measured on.

- Prep turns masters of mixed size, frame rate, sample rate and loudness into identical-format files at
  the target loudness, removes a cut from both picture and sound, pads sound that stops early, and refuses
  to add a file whose length is not what it should be.
- The engine joins episodes and bumpers with no timestamp gaps, no decode errors and no audio dropouts.
- The scheduler holds the no-repeat window across a simulated year, under simultaneous picks, and across
  hundreds of simulated engine lives with random crashes, bumpers, lost on-air reports and damaged files.
- The stream resumes on its own after the receiver disappears and comes back.
- A broken config falls to the standby clip without a restart loop; a broken catalog keeps airing episodes.
- The watchdog starts a stopped engine, restarts a frozen one (also while a catalog typo is outstanding),
  reports an engine that keeps crashing, reports when no episode gets on air, and survives a damaged
  history file.
- `run.sh` refuses an empty stream key, a station the engine's container cannot use or cannot read, and a
  second station under the same container name.
- A damaged library file does not stop the stream.
- The unit tests pass on Python 3.10 and 3.13 (run as an ordinary user) and 3.14.

Not yet proven:

- A real YouTube ingest, and multi-day runs. The YouTube live check has only been tested against canned answers.
- Alerts delivered to a real webhook service (only to a local test receiver so far).
- Real episode masters (long files, real audio, interlaced or HDR sources, several audio tracks).
- CPU load on modest hardware.
- Any host other than Linux.

Not built:

- Ad breaks at episode boundaries (designed, not built).
- A lighter mode that passes prepared files through without re-encoding.

## Words used here

- Bumper: a short clip between episodes.
- Catalog: the list of episodes and their settings.
- Cooldown window: hours that must pass before an episode can air again.
- Engine: the program that plays files out as one live stream (Liquidsoap).
- Fallback pick: a pick made outside the normal rules: no episode had rested a full window, or the
  topic gap had to be relaxed. The daily report counts both.
- History: the record of what was picked and what aired (state/history.db).
- Last good catalog: the most recent catalog that loaded without error; used while the current one is broken.
- Master: your original exported episode file.
- On-air report: the engine telling the scheduler that an episode has started playing.
- RTMP: the protocol used to send a live stream to YouTube.
- Spell: a stretch in which the engine is handed episode after episode and none of them plays.
- Standby clip: a clip that plays when no episode can be played.
- Station: the folder holding one stream's config, library and history.
- Stream key: the secret that lets software broadcast to your channel.
- Try: a pick made during a spell. It rests nothing once an episode has aired after it.
- Watchdog: a small program that checks the engine and restarts it.

## License

MIT. See LICENSE. Liquidsoap is a separate program under its own license (GPL); this
repository configures it and does not include it.
