#!/usr/bin/env python3
"""Watchdog: keeps the playout engine running and tells a person when it cannot.

Every interval it checks:
  1. the engine container is running, and how often it has been restarted,
  2. the config, catalog and library are usable (a typo is reported, not "fixed" by restarts),
  3. the engine is still asking the scheduler for episodes,
  4. optionally, that YouTube itself reports the broadcast as live.

A stopped engine is started. A hung engine is restarted. It alerts a webhook (Discord-compatible)
when starting fails three checks in a row, when the engine has needed three restarts within an
hour (whoever restarted it), when it has hung twice within a day, and when it keeps asking for
episodes while none gets on air: an engine that keeps
coming back and keeps failing is down, even though each single check looks like a recovery.
A frozen engine can only be noticed once the episode it froze in should have ended. Once a day it posts the scheduler report.

Settings (environment variables):
  ENGINE_CONTAINER   container name (default: playout)
  ALERT_WEBHOOK      webhook address for alerts (optional; without it alerts go to the log)
  WATCH_INTERVAL_S   seconds between checks (default 60)
  STALL_GRACE_S      seconds past the expected next sign of life before the engine
                     counts as hung (default 300)
  REPORT_HOUR        local hour (0-23) for the daily report (default 9)
  YOUTUBE_API_KEY    with YOUTUBE_VIDEO_ID, turns on the "is it really live" check
  YOUTUBE_VIDEO_ID   the id of the live broadcast (the part after watch?v=)

Run it as the same user that runs the engine, so both can write the history file.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from playout.scheduler import ConfigError, History, _closed_folder, can_pick, check_station, load_settings  # noqa: E402

OK, START, RESTART, CONFIG, ERROR = "ok", "start", "restart", "config", "error"
ALERT_AFTER_FAILURES = 3
ALERT_REPEAT_S = 3600
RESTART_WINDOW_S = 3600           # an engine restarted RESTARTS_BEFORE_ALERT times inside this is in a loop
RESTARTS_BEFORE_ALERT = 3
# A hang is only noticed one episode length after it happens, so an engine that hangs after every
# restart is restarted about once per episode: far fewer than three an hour. A healthy engine
# does not hang at all, so a second hang inside a day is reported.
HANG_WINDOW_S = 86400
HANGS_BEFORE_ALERT = 2
# Picks made since the last on-air report. One is normal (the episode waiting its turn). This many,
# the oldest older than the grace period, means episodes are asked for and none gets on air.
STALLED_PICKS = 5
MAX_PROBLEM_CHARS = 300
HEARTBEAT_UNKNOWN = float("inf")  # the history could not be read: no verdict, so no restart on its account
UNKNOWN_BEFORE_ALERT = 10         # consecutive checks with no answer from YouTube before saying so
YOUTUBE_API = "https://www.googleapis.com/youtube/v3/videos"
ALERT_USER_AGENT = "REPRISE-watchdog"


def assess(now: float, running: bool, last_end: float | None, started_at: float | None,
           grace_s: float) -> str:
    """Decide what to do. Pure function so the rules can be tested.

    last_end is the time by which the engine was expected to show a sign of life.
    """
    if not running:
        return START
    if started_at is not None and now - started_at < grace_s:
        return OK                      # just (re)started; give it time to ask for an episode
    if last_end is None or now > last_end + grace_s:
        return RESTART                 # running but no longer scheduling: hung
    return OK


def youtube_is_live(api_key: str, video_id: str, fetch) -> bool | None:
    """True if YouTube reports the broadcast live, False if not, None if it could not be asked."""
    query = urllib.parse.urlencode({"part": "snippet", "id": video_id, "key": api_key})
    try:
        data = fetch(f"{YOUTUBE_API}?{query}")
        items = data.get("items") or []
        if not items:
            return False               # deleted, private, or wrong id: not publicly live
        return items[0].get("snippet", {}).get("liveBroadcastContent") == "live"
    except Exception:                  # no network, quota, bad key: unknown, never "not live"
        return None


class Watch:
    """One watchdog cycle at a time. Everything it touches is passed in, so it can be tested."""

    def __init__(self, grace_s: float, container_state, run_docker, station_problem,
                 heartbeat, alert, log, youtube=None, restart_count=None, picks_blocked=None,
                 airing_stall=None):
        self.grace_s = grace_s
        self.container_state = container_state    # () -> (running, started_at)
        self.run_docker = run_docker              # (action) -> (exit code, output)
        self.station_problem = station_problem    # () -> None or an error message
        self.heartbeat = heartbeat                # () -> expected-by time or None
        self.alert = alert                        # (message) -> None
        self.log = log
        self.youtube = youtube                    # () -> True / False / None, or None when off
        self.restart_count = restart_count        # () -> how many times Docker itself restarted it, or None
        self.picks_blocked = picks_blocked or (lambda: True)   # () -> True if no episode can be picked
        self.failures = 0
        self.last_down_alert = float("-inf")
        self.problem_alerted: str | None = None
        self.last_problem_alert = float("-inf")
        self.youtube_misses = 0
        self.last_youtube_alert = float("-inf")
        self.youtube_unknown = 0
        self.last_unknown_alert = float("-inf")
        self.restarts: list = []                  # times of every recent restart, by anyone
        self.hangs: list = []                     # times the engine was restarted because it had hung
        self.last_restart = float("-inf")
        self.settled_beat = None                  # the expected sign of life once the last restart had settled
        self.airing_stall = airing_stall          # () -> (picks with nothing on air, oldest of them, last on-air report)
        self.aired_when_stalled = None            # the last on-air report at the moment the stall was reported
        self.stall_alerted = False
        self.last_stall_alert = float("-inf")
        self.docker_restarts_seen: int | None = None
        self.loop_alerted = False
        self.last_loop_alert = float("-inf")
        self.errors = 0                           # checks in a row that could not be completed
        self.last_error_alert = float("-inf")

    def safe_step(self, now: float) -> str:
        """step(), except that a failure inside it never ends the watch: it is logged, and reported
        by alert when it keeps happening, because a watchdog that cannot check is not watching."""
        try:
            action = self.step(now)
        except Exception as exc:        # one bad cycle must never end the watch
            self.errors += 1
            self.log(f"check failed and will be retried: {exc!r}")
            if self.errors >= ALERT_AFTER_FAILURES and now - self.last_error_alert >= ALERT_REPEAT_S:
                reason = " ".join(repr(exc).split())[:MAX_PROBLEM_CHARS]
                self.alert(f"Playout watchdog cannot complete its own checks ({self.errors} failed in a row): "
                           f"{reason}. The engine is not being watched until this is fixed.")
                self.last_error_alert = now
            return ERROR
        if self.errors >= ALERT_AFTER_FAILURES:
            self.alert("Playout watchdog can complete its checks again.")
        self.errors = 0
        return action

    def step(self, now: float) -> str:
        running, started_at = self.container_state()
        problem = self.station_problem()
        self._report_problem(problem, now)
        self._forget_old(now)
        self._note_docker_restarts(now)
        beat = self.heartbeat()
        action = assess(now, running, beat, started_at, self.grace_s)
        if action == RESTART and problem is not None and self.picks_blocked():
            # Nothing can be picked, so the engine looks hung. Restarting cannot fix a typo and
            # would drop the stream; the standby clip is carrying it. Report only.
            # When episodes ARE still being picked (a catalog typo with a last good copy), a
            # stale heartbeat is a real hang and is restarted like any other.
            action = CONFIG

        if action in (START, RESTART):
            self.failures += 1
            code, output = self.run_docker(action)
            self.restarts.append(now)
            self.last_restart = now
            if action == RESTART:
                self.hangs.append(now)
                self._report_repeated_hang(now)
            self.log(f"engine {'stopped' if action == START else 'hung'}; {action} -> "
                     f"{'done' if code == 0 else 'FAILED: ' + output}")
            if self.failures >= ALERT_AFTER_FAILURES and now - self.last_down_alert >= ALERT_REPEAT_S:
                self.alert(f"Playout stream is DOWN: {self.failures} checks failed in a row "
                           f"(last action: {action}). Check the upload connection, then the engine log.")
                self.last_down_alert = now
        elif action == OK:
            if self.failures >= ALERT_AFTER_FAILURES:
                self.alert(f"Playout stream recovered after {self.failures} failed checks.")
            self.failures = 0
            self._check_airing(now)
            self._check_youtube(now)
        self._check_restart_loop(now, beat)
        return action

    def _note_docker_restarts(self, now: float) -> None:
        """Count restarts Docker made by itself (a crashing engine under its restart policy)."""
        if self.restart_count is None:
            return
        count = self.restart_count()
        if count is None:
            return
        if self.docker_restarts_seen is not None and count > self.docker_restarts_seen:
            new = min(count - self.docker_restarts_seen, RESTARTS_BEFORE_ALERT)
            self.restarts.extend([now] * new)
            self.last_restart = now
            self.log(f"the engine crashed and Docker restarted it {count - self.docker_restarts_seen} time(s)")
        self.docker_restarts_seen = count

    def _forget_old(self, now: float) -> None:
        """Restarts count for an hour, hangs for a day. This is the only place either is forgotten."""
        self.restarts = [moment for moment in self.restarts if now - moment < RESTART_WINDOW_S]
        self.hangs = [moment for moment in self.hangs if now - moment < HANG_WINDOW_S]

    def _told_recently(self, now: float) -> bool:
        return now - self.last_loop_alert < ALERT_REPEAT_S or now - self.last_down_alert < ALERT_REPEAT_S

    def _report_repeated_hang(self, now: float) -> None:
        """Called when a hang has just been ended by a restart. A second one inside a day is reported,
        then, at that moment and not again until the engine hangs again."""
        fast_loop = len(self.restarts) >= RESTARTS_BEFORE_ALERT      # the hourly rule speaks for that case
        if len(self.hangs) >= HANGS_BEFORE_ALERT and not fast_loop and not self._told_recently(now):
            self.alert(f"Playout engine has hung {len(self.hangs)} times in the last 24 hours and was restarted "
                       "each time. One hang can be chance; a second usually has a cause: read the engine log "
                       "(docker logs) and run 'scheduler.py check --durations'.")
            self.last_loop_alert = now
            self.loop_alerted = True

    def _alive_since_restart(self, now: float, beat) -> bool:
        """Has the engine shown a NEW sign of life since the last restart settled?

        A frozen engine gives one sign of life right after each restart and then none: its expected
        next sign of life never moves. A healthy one moves it at every episode. Where the history
        cannot say (no history, or unreadable), the answer is yes: time alone decides then.
        """
        if now - self.last_restart < self.grace_s:
            self.settled_beat = None
            return False
        if self.settled_beat is None:
            self.settled_beat = beat
        if beat is None or self.settled_beat is None or HEARTBEAT_UNKNOWN in (beat, self.settled_beat):
            return True
        return beat > self.settled_beat

    def _check_restart_loop(self, now: float, beat=None) -> None:
        """An engine that needs restart after restart is down, even if each check after one looks fine."""
        if len(self.restarts) >= RESTARTS_BEFORE_ALERT:
            if not self._told_recently(now):
                self.alert(f"Playout engine has needed {len(self.restarts)} restarts in the last hour and keeps "
                           "failing. It is not recovering by itself: read the engine log (docker logs) and "
                           "run 'scheduler.py check --durations'.")
                self.last_loop_alert = now
                self.loop_alerted = True
        alive = self._alive_since_restart(now, beat)
        if len(self.restarts) < RESTARTS_BEFORE_ALERT and self.loop_alerted and alive \
                and now - self.last_restart >= RESTART_WINDOW_S:
            self.alert(f"Playout engine is stable again: no restart for {int((now - self.last_restart) // 60)} minutes.")
            self.loop_alerted = False

    def _check_airing(self, now: float) -> None:
        """The engine is alive and asking for episodes. Is any of them getting on air?"""
        if self.airing_stall is None:
            return
        count, oldest, last_aired = self.airing_stall()
        stalled = count >= STALLED_PICKS and oldest is not None and now - oldest > self.grace_s
        if stalled:
            if now - self.last_stall_alert >= ALERT_REPEAT_S:
                self.alert(f"Playout engine has asked for {count} episodes since the last one ended and none has "
                           "gone on air. The standby clip is carrying the stream. Most likely the engine cannot "
                           "play the library files: run 'scheduler.py check --durations' and read the engine "
                           "log (docker logs).")
                self.last_stall_alert = now
                self.stall_alerted = True
                self.aired_when_stalled = last_aired
        elif self.stall_alerted and last_aired != self.aired_when_stalled:
            # Said only when an episode really has gone on air since. A restart also empties the list of
            # waiting picks; that alone is not a recovery.
            self.alert("Playout episodes are going on air again.")
            self.stall_alerted = False
            self.last_stall_alert = float("-inf")

    def _report_problem(self, problem: str | None, now: float) -> None:
        if problem is None:
            if self.problem_alerted is not None:
                self.alert("Playout config problem is fixed.")
            self.problem_alerted = None
            return
        changed = problem != self.problem_alerted
        if changed or now - self.last_problem_alert >= ALERT_REPEAT_S:
            self.alert(f"Playout config problem: {problem}. Episodes may be off the air until it is fixed.")
            self.problem_alerted = problem
            self.last_problem_alert = now

    def _check_youtube(self, now: float) -> None:
        if self.youtube is None:
            return
        live = self.youtube()
        if live is None:
            # No answer is not "down", but a check that never gets an answer protects nothing.
            self.youtube_unknown += 1
            if (self.youtube_unknown >= UNKNOWN_BEFORE_ALERT
                    and now - self.last_unknown_alert >= ALERT_REPEAT_S):
                self.alert("Cannot ask YouTube whether the broadcast is live (check YOUTUBE_API_KEY, "
                           "YOUTUBE_VIDEO_ID and the API quota). The live check is not working.")
                self.last_unknown_alert = now
            return
        self.youtube_unknown = 0
        if live:
            if self.youtube_misses >= ALERT_AFTER_FAILURES:
                self.alert("YouTube reports the broadcast is live again.")
            self.youtube_misses = 0
            return
        self.youtube_misses += 1
        if self.youtube_misses == ALERT_AFTER_FAILURES:
            code, output = self.run_docker(RESTART)     # one reconnect attempt, then leave it to a person
            self.restarts.append(now)
            self.log(f"YouTube says not live; restart -> {'done' if code == 0 else 'FAILED: ' + output}")
        if self.youtube_misses >= ALERT_AFTER_FAILURES and now - self.last_youtube_alert >= ALERT_REPEAT_S:
            self.alert("The engine is running but YouTube reports the broadcast is NOT live. "
                       "Check the stream key and the broadcast in YouTube Studio.")
            self.last_youtube_alert = now


# ---------------------------------------------------------------- real-world plumbing

def _env_number(name: str, default: float, minimum: float = 0.0, strict: bool = True) -> float:
    raw = os.environ.get(name, "")
    try:
        value = float(raw) if raw else default
    except ValueError:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from None
    if not math.isfinite(value):
        raise ConfigError(f"{name} must be a finite number, got {raw!r}")
    if value < minimum or (strict and value == minimum):
        raise ConfigError(f"{name} is out of range: {raw!r}")
    return value


def log(message: str) -> None:
    print(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} watchdog: {message}", flush=True)


def docker(*args: str) -> tuple[int, str]:
    try:
        result = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    return result.returncode, (result.stdout or result.stderr).strip()


def container_state(name: str) -> tuple[bool, float | None]:
    code, out = docker("container", "inspect", "-f", "{{.State.Running}} {{.State.StartedAt}}", name)
    if code != 0:
        return False, None
    parts = out.split()
    running = bool(parts) and parts[0] == "true"
    started = None
    if running and len(parts) > 1:
        try:
            stamp = parts[1][:19] + "+00:00"            # docker reports UTC
            started = dt.datetime.fromisoformat(stamp).timestamp()
        except ValueError:
            started = None
    return running, started


def docker_restart_count(name: str) -> int | None:
    code, out = docker("container", "inspect", "-f", "{{.RestartCount}}", name)
    try:
        return int(out) if code == 0 else None
    except ValueError:
        return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """An alert answered with a redirect was not delivered: urllib would follow it as a GET, without the message."""

    def redirect_request(self, *args, **kwargs):
        return None


def send_alert(webhook: str, message: str) -> None:
    log(f"ALERT: {message}")
    if not webhook:
        return
    if not webhook.startswith(("https://", "http://")):
        log("alert not delivered: ALERT_WEBHOOK must start with https:// or http://")
        return
    body = json.dumps({"content": message}).encode("utf-8")
    # A named User-Agent: Discord's front end refuses urllib's own ("Python-urllib/3.x") with HTTP 403.
    request = urllib.request.Request(webhook, data=body, headers={"Content-Type": "application/json",
                                                                  "User-Agent": ALERT_USER_AGENT})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=15):
            pass
    except Exception as exc:  # an alert that cannot be sent must not stop the watchdog
        log(f"alert could not be delivered: {exc}")
        if isinstance(exc, urllib.error.HTTPError):
            exc.close()                  # an HTTP error answer holds the connection open until closed


def fetch_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def station_problem(config: Path) -> str | None:
    try:
        check_station(config)
    except ConfigError as exc:
        return " ".join(str(exc).split())[:MAX_PROBLEM_CHARS]    # one line, short enough for an alert
    return None


def airing_stall(history_path: Path) -> tuple[int, float | None, float | None]:
    """History.airing_stall(), or (0, None, None) when the history cannot be read."""
    if not os.path.exists(history_path):
        return 0, None, None
    try:
        history = History(history_path)
        try:
            return history.airing_stall()
        finally:
            history.close()
    except (sqlite3.Error, OSError):
        return 0, None, None


def heartbeat(history_path: Path) -> float | None:
    """Expected-by time from the history file. None: no history yet. HEARTBEAT_UNKNOWN: unreadable."""
    if not os.path.exists(history_path):
        return HEARTBEAT_UNKNOWN if _closed_folder(history_path) else None     # a closed folder is not "no history"
    try:
        history = History(history_path)
        try:
            return history.heartbeat()
        finally:
            history.close()
    except (sqlite3.Error, OSError):
        return HEARTBEAT_UNKNOWN        # damaged or locked: reported as a config problem, never a crash


def daily_report(config: Path) -> str:
    script = Path(__file__).resolve().parent / "scheduler.py"
    result = subprocess.run([sys.executable, str(script), "--config", str(config), "report", "--hours", "24"],
                            capture_output=True, text=True, timeout=60, check=False)
    return (result.stdout or result.stderr).strip() or "report produced no output"


def run(config: Path, once: bool) -> int:
    config = Path(config).resolve()
    name = os.environ.get("ENGINE_CONTAINER", "playout")
    webhook = os.environ.get("ALERT_WEBHOOK", "")
    interval = _env_number("WATCH_INTERVAL_S", 60)
    grace = _env_number("STALL_GRACE_S", 300)
    report_hour = _env_number("REPORT_HOUR", 9, minimum=0, strict=False)
    if report_hour != int(report_hour) or report_hour > 23:
        raise ConfigError("REPORT_HOUR must be a whole hour from 0 to 23")
    report_hour = int(report_hour)
    if webhook and not webhook.startswith(("https://", "http://")):
        raise ConfigError("ALERT_WEBHOOK must start with https:// or http://")
    api_key, video_id = os.environ.get("YOUTUBE_API_KEY", ""), os.environ.get("YOUTUBE_VIDEO_ID", "")
    if bool(api_key) != bool(video_id):
        raise ConfigError("YOUTUBE_API_KEY and YOUTUBE_VIDEO_ID go together: set both for the YouTube check, or neither")
    youtube = (lambda: youtube_is_live(api_key, video_id, fetch_json)) if api_key and video_id else None

    def beat() -> float | None:
        try:
            return heartbeat(load_settings(config).history_path)
        except ConfigError:
            return None                 # reported through station_problem

    def stall() -> tuple[int, float | None, float | None]:
        try:
            return airing_stall(load_settings(config).history_path)
        except ConfigError:
            return 0, None, None        # reported through station_problem

    watch = Watch(
        grace_s=grace,
        container_state=lambda: container_state(name),
        run_docker=lambda action: docker(action, name),
        station_problem=lambda: station_problem(config),
        heartbeat=beat,
        alert=lambda message: send_alert(webhook, message),
        log=log,
        youtube=youtube,
        restart_count=lambda: docker_restart_count(name),
        picks_blocked=lambda: not can_pick(config),
        airing_stall=stall,
    )
    log(f"watching container '{name}', config {config}, YouTube check {'on' if youtube else 'off'}")
    reported_on = None
    while True:
        action = watch.safe_step(time.time())
        try:
            today = dt.date.today()
            if dt.datetime.now().hour == report_hour and reported_on != today:
                reported_on = today             # one attempt a day, whether or not it succeeds
                send_alert(webhook, "Playout daily report - " + daily_report(config))
        except Exception as exc:        # a report that cannot be made is not a reason to stop watching
            log(f"daily report failed: {exc!r}")
        if once:
            healthy = action == OK and watch.problem_alerted is None and not watch.stall_alerted
            return 0 if healthy else 1
        time.sleep(interval)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Keep the playout engine running.")
    parser.add_argument("--config", default="config.yaml", type=Path)
    parser.add_argument("--once", action="store_true", help="check one time and exit (0 healthy, 1 acted or problem)")
    args = parser.parse_args(argv)
    try:
        return run(args.config, args.once)
    except ConfigError as exc:
        log(f"error: {exc}")
        return 2
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
