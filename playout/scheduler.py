#!/usr/bin/env python3
"""Episode scheduler for a 24/7 playout stream.

Picks the next episode to air. While the library is comfortably longer than the cooldown window (see the
README), it does so that:
  1. no episode repeats inside the window (hours), apart from the known limits in docs/AUDIT-0.3.md,
  2. episodes sharing a topic are spaced apart when possible,
  3. the order never settles into a fixed cycle (weighted random draw).
In every case it answers with an episode, or with a named reason (no readable file, a wrong clock, a
config mistake), and the engine plays the standby clip meanwhile.

History lives in a SQLite file, so a restart does not reset the cooldown.

Commands:
  next          pick the next episode, record it, print it for the playout engine
  aired ID      the engine reports that an episode has started playing
  engine-start  the engine reports that it has (re)started
  check         verify config, catalog, library and standby clip; exit 0 only if all of them pass
  fix-clock     after the clock ran ahead: re-date history entries dated in the future
  history       print what aired
  report        summarize the last N hours (repeats inside the window should be 0)
  simulate      run the rules for N simulated days without touching history

Only PyYAML is needed beyond the Python standard library.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import math
import os
import random
import re
import sqlite3
import subprocess
import sys
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import yaml

# A pick is never planned further ahead than this. It bounds the damage if
# something calls "next" in a tight loop (for example an engine retrying).
MAX_PLAN_AHEAD_S = 4 * 3600
# When the engine restarts, picks it fetched but never played are dropped from
# history. Only picks this recent can be dropped, so a broken "aired" report
# can never erase more than this much history.
DROP_WINDOW_S = 6 * 3600

REASON_NORMAL = "normal"
REASON_TOPIC_RELAXED = "topic_gap_relaxed"
REASON_COOLDOWN_EXHAUSTED = "cooldown_exhausted"

# Ids travel through file names, a shell command and the engine's metadata line.
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# Longest title handed to the engine for the on-screen line; longer ones end in "...".
MAX_TITLE_CHARS = 60
# Anything else in config.yaml or a catalog entry is treated as a misspelling.
# The engine asks again within seconds when it cannot play what it was given. After this many picks
# in a row with no on-air report, each followed by the next request within three quarters of the
# shortest of those episodes' lengths (TRY_SPACING), further picks
# are recorded as tries: they rest no episode. Otherwise an hour of a failing disk would mark the
# whole library as freshly aired and the window would be gone for days.
TRIES_AFTER_PICKS = 5
TRY_SPACING = 0.75                # of the shortest of those episodes: closer together than this is a retry
RETRIES_PER_EPISODE = 2           # in one spell each episode is offered this often per step, then the next step
PICK, DROPPED, TRY = 0, 1, 2      # plays.dropped: a pick; a pick the engine restart discarded; a try
# A clock this far behind the newest history entry is treated as wrong, and picking stops.
CLOCK_SLACK_S = 300
KNOWN_SETTINGS = {"cooldown_hours", "topic_gap", "fresh_days", "fresh_boost", "paths", "format"}
KNOWN_PATHS = {"catalog", "library_root", "history_db"}
KNOWN_FIELDS = {"id", "title", "file", "duration_s", "published", "topics", "weight", "enabled", "notes"}


class ConfigError(Exception):
    """The config or catalog cannot be used. The message says what to fix."""


class NothingReadable(ConfigError):
    """No enabled library file can be read as media: the stream would show only the standby clip."""


@dataclass(frozen=True)
class Episode:
    id: str
    title: str
    file: str
    duration_s: float
    published: dt.date | None = None
    topics: frozenset = frozenset()
    weight: float = 1.0
    enabled: bool = True


@dataclass(frozen=True)
class Rules:
    cooldown_hours: float = 96.0
    topic_gap: int = 2
    fresh_days: int = 30
    fresh_boost: float = 1.5


@dataclass(frozen=True)
class Pick:
    episode: Episode
    pool_size: int
    reason: str


@dataclass
class Spell:
    """What the engine was handed since the last on-air report, while it is playing nothing."""
    offers_by_id: dict          # how often each id was handed out
    offers_by_file: dict        # the same by file, so a renamed episode is still the same one
    offered_by_id: dict         # when each id was last handed out
    offered_by_file: dict
    newest_id: str              # the episode handed out last
    newest_file: str | None


@dataclass(frozen=True)
class Settings:
    rules: Rules
    catalog_path: Path
    history_path: Path
    library_root: Path

    @property
    def last_good_catalog(self) -> Path:
        return self.history_path.parent / "catalog.last-good.yaml"


# ---------------------------------------------------------------- loading

def _parse_yaml(text: str, path: Path):
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {path}: {exc}") from None


def _read_text(path: Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfigError(f"file not found: {path}") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from None


def _reject_unknown(mapping: dict, known: set, what: str) -> None:
    """A misspelled name must not be silently ignored (the default would apply instead)."""
    unknown = sorted(str(key) for key in mapping if str(key) not in known)
    if unknown:
        raise ConfigError(f"{what}: {', '.join(unknown)} (check the spelling; "
                          f"allowed: {', '.join(sorted(known))})")


def _number(value, name: str, minimum: float, strict: bool = False) -> float:
    if isinstance(value, bool):
        raise ConfigError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ConfigError(f"{name} must be a number, got {value!r}") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise ConfigError(f"{name} must be a finite number, got {value!r}")
    if number < minimum or (strict and number == minimum):
        bound = "greater than" if strict else "at least"
        raise ConfigError(f"{name} must be {bound} {minimum}, got {value!r}")
    return number


def _date(value, name: str) -> dt.date | None:
    if value is None or value == "":
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        raise ConfigError(f"{name} must be a date like 2024-03-01, got {value!r}") from None


def parse_rules(data: dict | None) -> Rules:
    data = data or {}
    defaults = Rules()
    gap = _number(data.get("topic_gap", defaults.topic_gap), "topic_gap", 0)
    if gap != int(gap):
        raise ConfigError(f"topic_gap must be a whole number, got {gap}")
    return Rules(
        cooldown_hours=_number(data.get("cooldown_hours", defaults.cooldown_hours), "cooldown_hours", 0),
        topic_gap=int(gap),
        fresh_days=int(_number(data.get("fresh_days", defaults.fresh_days), "fresh_days", 0)),
        fresh_boost=_number(data.get("fresh_boost", defaults.fresh_boost), "fresh_boost", 0, strict=True),
    )


def parse_catalog(entries) -> list[Episode]:
    if not isinstance(entries, list) or not entries:
        raise ConfigError("catalog must be a non-empty list of episodes")
    seen: set[str] = set()
    files: dict = {}
    episodes: list[Episode] = []
    for position, raw in enumerate(entries, 1):
        where = f"catalog entry {position}"
        if not isinstance(raw, dict):
            raise ConfigError(f"{where} must be a mapping of fields")
        _reject_unknown(raw, KNOWN_FIELDS, f"{where}: unknown field")
        for key in ("id", "file", "duration_s"):
            if raw.get(key) in (None, ""):
                raise ConfigError(f"{where} is missing '{key}'")
        episode_id = str(raw["id"])
        if not ID_PATTERN.fullmatch(episode_id):
            raise ConfigError(f"{where}: id {episode_id!r} may only contain letters, digits, "
                              "dot, dash and underscore, and must start with a letter or digit")
        where = f"episode {episode_id}"
        if episode_id in seen:
            raise ConfigError(f"duplicate episode id: {episode_id}")
        seen.add(episode_id)
        topics = raw.get("topics") or []
        if not isinstance(topics, (list, tuple)):
            raise ConfigError(f"{where}: topics must be a list")
        enabled = raw.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ConfigError(f"{where}: enabled must be true or false (no quotes), got {enabled!r}")
        file_name = os.path.normpath(str(raw["file"]))     # "./e1.mp4" and "e1.mp4" are one file
        if ".." in Path(str(raw["file"])).parts:
            raise ConfigError(f"{where}: file {str(raw['file'])!r} may not contain '..'; name the file by its "
                              "path under the library folder")
        if file_name in files:
            raise ConfigError(f"{where}: file {file_name!r} is already used by episode {files[file_name]}; "
                              "one file under two ids would repeat inside the window")
        files[file_name] = episode_id
        episodes.append(Episode(
            id=episode_id,
            title=str(raw.get("title") or episode_id),
            file=file_name,
            duration_s=_number(raw["duration_s"], f"{where}: duration_s", 0, strict=True),
            published=_date(raw.get("published"), f"{where}: published"),
            topics=frozenset(str(t).strip().lower() for t in topics if str(t).strip()),
            weight=_number(raw.get("weight", 1.0), f"{where}: weight", 0, strict=True),
            enabled=enabled,
        ))
    return episodes


def load_settings(config_path: Path) -> Settings:
    config_path = Path(config_path).resolve()
    data = _parse_yaml(_read_text(config_path), config_path)
    if not isinstance(data, dict):
        raise ConfigError(f"{config_path} must contain settings as key: value lines")
    _reject_unknown(data, KNOWN_SETTINGS, f"{config_path}: unknown setting")
    base = config_path.parent
    paths = data.get("paths") or {}
    if not isinstance(paths, dict):
        raise ConfigError("paths must be a mapping")
    _reject_unknown(paths, KNOWN_PATHS, f"{config_path}: unknown entry under paths")

    def resolve(key: str, default: str) -> Path:
        candidate = Path(str(paths.get(key) or default)).expanduser()
        return candidate if candidate.is_absolute() else (base / candidate)

    return Settings(
        rules=parse_rules(data),
        catalog_path=resolve("catalog", "catalog.yaml"),
        history_path=resolve("history_db", "state/history.db"),
        library_root=resolve("library_root", "."),
    )


def load_catalog(path: Path) -> list[Episode]:
    return parse_catalog(_parse_yaml(_read_text(Path(path)), Path(path)))


def load_catalog_or_last_good(settings: Settings, warn) -> list[Episode]:
    """Load the catalog; if it is broken, keep the stream going on the last copy that loaded.

    A bad hand edit should not take every episode off the air. The watchdog
    reports the error; this keeps episodes playing until someone fixes it.
    """
    good = settings.last_good_catalog
    try:
        text = _read_text(settings.catalog_path)
        episodes = parse_catalog(_parse_yaml(text, settings.catalog_path))
    except ConfigError as exc:
        if not os.path.isfile(good):
            raise
        warn(f"catalog error, using the last good copy ({good}): {exc}")
        return load_catalog(good)
    try:
        if not os.path.isfile(good) or good.read_text(encoding="utf-8") != text:
            good.parent.mkdir(parents=True, exist_ok=True)
            partial = good.with_name(f"{good.name}.{os.getpid()}.partial")
            partial.write_text(text, encoding="utf-8")
            os.replace(partial, good)
    except OSError as exc:
        warn(f"could not save the last good catalog copy: {exc}")
    return episodes


# ---------------------------------------------------------------- the rules

def pick_next(episodes, rules: Rules, last_played: dict, recent_ids, now: float,
              rng: random.Random, floor_ids: frozenset = frozenset()) -> Pick:
    """Choose the next episode. Pure function: no clock, no disk.

    last_played: episode id -> start time (seconds) of its most recent airing.
    recent_ids:  ids of recently aired episodes, newest first.
    floor_ids:   ids that aired too few picks ago to return yet, whatever their times say.
    """
    enabled = [e for e in episodes if e.enabled]
    if not enabled:
        raise ConfigError("no enabled episodes in the catalog")
    recent_ids = list(recent_ids)
    last_id = recent_ids[0] if recent_ids else None
    cooldown_s = rules.cooldown_hours * 3600.0

    rested = [e for e in enabled
              if e.id not in floor_ids
              and (e.id not in last_played or now - last_played[e.id] >= cooldown_s)]
    if not rested:
        # Library is smaller than the window. Air whatever has rested longest,
        # and avoid the episode that just aired when there is any alternative.
        others = [e for e in enabled if e.id != last_id]
        candidates = [e for e in others if e.id not in floor_ids] or others or enabled
        oldest = min(candidates, key=lambda e: (last_played.get(e.id, float("-inf")), e.id))
        return Pick(oldest, 0, REASON_COOLDOWN_EXHAUSTED)

    by_id = {e.id: e for e in episodes}
    recent_topics: set = set()
    for recent_id in recent_ids[:rules.topic_gap]:
        recent = by_id.get(recent_id)
        if recent is not None:
            recent_topics |= recent.topics

    pool = [e for e in rested if not (e.topics & recent_topics)]
    reason = REASON_NORMAL
    if not pool:
        pool, reason = rested, REASON_TOPIC_RELAXED
    not_last = [e for e in pool if e.id != last_id]
    if not_last:
        pool = not_last

    today = dt.datetime.fromtimestamp(now, dt.timezone.utc).date()
    weights = []
    for episode in pool:
        weight = episode.weight
        if episode.published is not None and rules.fresh_days > 0:
            age_days = (today - episode.published).days
            if 0 <= age_days <= rules.fresh_days:
                weight *= rules.fresh_boost
        weights.append(weight)
    return Pick(rng.choices(pool, weights=weights, k=1)[0], len(pool), reason)


# ---------------------------------------------------------------- history

class History:
    """What was picked and what aired. One SQLite file; ':memory:' for tests.

    Each row is one pick. started_at is the planned start; aired_at is set when
    the engine reports the episode on air. A pick the engine fetched but never
    played (it restarted first) is marked dropped: it is left out of planning and
    reports, but still rests a full window, because it cannot be told apart from
    an episode that aired and whose report was lost.
    """

    def __init__(self, path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), timeout=30, isolation_level=None)
        try:
            self._prepare()
        except BaseException:
            self.conn.close()               # a damaged file must not leave a handle open
            raise

    def _prepare(self) -> None:
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS plays ("
            " seq INTEGER PRIMARY KEY AUTOINCREMENT,"
            " episode_id TEXT NOT NULL,"
            " started_at REAL NOT NULL,"
            " duration_s REAL NOT NULL,"
            " pool_size INTEGER NOT NULL,"
            " reason TEXT NOT NULL,"
            " picked_at REAL NOT NULL,"
            " aired_at REAL,"
            " dropped INTEGER NOT NULL DEFAULT 0,"
            " file TEXT)")
        for column, definition in (("aired_at", "REAL"), ("dropped", "INTEGER NOT NULL DEFAULT 0"), ("file", "TEXT")):
            if column not in self._columns():
                try:
                    self.conn.execute(f"ALTER TABLE plays ADD COLUMN {column} {definition}")
                except sqlite3.OperationalError:
                    if column not in self._columns():   # not just another process adding it first
                        raise
        self.conn.execute("CREATE INDEX IF NOT EXISTS plays_episode ON plays(episode_id, started_at)")

    def _columns(self) -> set:
        return {row[1] for row in self.conn.execute("PRAGMA table_info(plays)")}

    def close(self) -> None:
        self.conn.close()

    @contextlib.contextmanager
    def locked(self):
        """Hold the write lock, so reading history and recording a pick is one step."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        else:
            self.conn.execute("COMMIT")

    def assert_writable(self) -> None:
        """Raise sqlite3.Error unless a row can really be written. Leaves no trace.

        Taking the write lock is not enough: SQLite opens a read-only file without
        complaint and only refuses when something is actually written.
        """
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self.conn.execute(
                "INSERT INTO plays (episode_id, started_at, duration_s, pool_size, reason, picked_at)"
                " VALUES ('write-test', 0, 0, 0, 'write-test', 0)")
        finally:
            self.conn.execute("ROLLBACK")

    def latest_starts(self, tries: bool = True) -> tuple[dict, dict]:
        """(by episode id, by file): the latest moment each may last have started.

        With an on-air report, that report. Without one, the planned start, or the next reported
        airing after it when there is one: it must have started before that. Erring late can only
        lengthen a gap, never shorten it. Dropped picks are included: one of them may have aired
        with its report lost. Tries (picks made while the engine could play nothing) count only
        until an episode airs after them, and not at all with tries=False. One pass, newest first.
        """
        by_id: dict = {}
        by_file: dict = {}
        next_report = None
        for episode_id, file, started_at, aired_at, kind in self.conn.execute(
                "SELECT episode_id, file, started_at, aired_at, dropped FROM plays ORDER BY seq DESC"):
            if kind == TRY and (next_report is not None or not tries):
                continue                # a try, and something has aired since: it rested nothing
            if aired_at is not None:
                latest = aired_at
                next_report = aired_at
            else:
                latest = started_at if next_report is None else max(started_at, next_report)
            if latest > by_id.get(episode_id, float("-inf")):
                by_id[episode_id] = latest
            if file is not None and latest > by_file.get(file, float("-inf")):
                by_file[file] = latest
        return by_id, by_file

    def last_played(self) -> dict:
        return self.latest_starts()[0]

    def last_played_files(self) -> dict:
        return self.latest_starts()[1]

    _PENDING = ("dropped IN (0, 2) AND seq > COALESCE("
                "(SELECT MAX(seq) FROM plays WHERE aired_at IS NOT NULL), 0)")   # since the last on-air report

    def retrying(self, now: float) -> bool:
        """True while the engine is being handed episode after episode and playing none of them.

        The last TRIES_AFTER_PICKS picks since the last on-air report must each have been followed
        by the next request within three quarters (TRY_SPACING) of the shortest of their lengths.
        One gap that long means something may have aired (with its report lost), and the answer is no.
        """
        rows = self.conn.execute(
            f"SELECT picked_at, duration_s FROM plays WHERE {self._PENDING} ORDER BY seq DESC LIMIT ?",
            (TRIES_AFTER_PICKS,)).fetchall()
        if len(rows) < TRIES_AFTER_PICKS:
            return False
        limit = TRY_SPACING * min(duration for _picked, duration in rows)
        times = [now] + [picked for picked, _duration in rows]
        return all(later - earlier < limit for later, earlier in zip(times, times[1:]))

    def spell(self) -> Spell | None:
        """The picks since the last on-air report, if a try is among them (the engine is in a spell
        of handing out files that do not play). None otherwise."""
        rows = self.conn.execute(
            f"SELECT episode_id, file, picked_at, dropped FROM plays WHERE {self._PENDING} ORDER BY seq").fetchall()
        if not any(kind == TRY for _id, _file, _picked, kind in rows):
            return None
        spell = Spell({}, {}, {}, {}, rows[-1][0], rows[-1][1])
        for episode_id, file, picked_at, _kind in rows:
            spell.offers_by_id[episode_id] = spell.offers_by_id.get(episode_id, 0) + 1
            spell.offered_by_id[episode_id] = max(picked_at, spell.offered_by_id.get(episode_id, picked_at))
            if file is not None:
                spell.offers_by_file[file] = spell.offers_by_file.get(file, 0) + 1
                spell.offered_by_file[file] = max(picked_at, spell.offered_by_file.get(file, picked_at))
        return spell

    def airing_stall(self) -> tuple[int, float | None, float | None]:
        """(picks made after the episode on air should have ended, when the oldest of them was made,
        when the last on-air report came).

        While an episode is on air the engine may ask several times (it skips damaged files); that
        is not counted. Once that episode should be over, every further pick with nothing on air is.
        """
        last = self.conn.execute(
            "SELECT seq, aired_at, aired_at + duration_s FROM plays WHERE aired_at IS NOT NULL"
            " ORDER BY seq DESC LIMIT 1").fetchone()
        after_seq, aired_at, on_air_until = last if last else (0, None, float("-inf"))
        count, oldest = self.conn.execute(
            "SELECT COUNT(*), MIN(picked_at) FROM plays WHERE dropped IN (0, 2) AND seq > ? AND picked_at > ?",
            (after_seq, on_air_until)).fetchone()
        return count, oldest, aired_at

    def future_entries(self, now: float) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM plays WHERE picked_at > ?", (now,)).fetchone()[0]

    def redate_future(self, now: float) -> int:
        """Re-date entries picked after `now` to `now`. Returns how many were changed.

        For use after the clock ran ahead for a while, and only when it is right again. Dating
        them "now" is then the safe choice: each of those episodes rests a full window from this
        moment. Under a clock that is BEHIND it would do the opposite, so the command that calls
        this refuses unless the clock can be trusted.
        """
        with self.locked():
            cursor = self.conn.execute(
                "UPDATE plays SET picked_at = ?, started_at = MIN(started_at, ?), aired_at = MIN(aired_at, ?)"
                " WHERE picked_at > ?", (now, now, now, now))
            return cursor.rowcount

    def newest_pick(self) -> float | None:
        return self.conn.execute("SELECT MAX(picked_at) FROM plays").fetchone()[0]

    def recent_picks(self, count: int) -> list:
        """The newest picks that count as aired, newest first, as (episode id, file or None)."""
        return self.conn.execute(
            "SELECT episode_id, file FROM plays WHERE dropped = 0 ORDER BY seq DESC LIMIT ?",
            (max(count, 1),)).fetchall()

    def recent_ids(self, count: int) -> list:
        return [episode_id for episode_id, _file in self.recent_picks(count)]

    def last_end(self) -> float | None:
        row = self.conn.execute(
            "SELECT COALESCE(aired_at, started_at) + duration_s FROM plays"
            " WHERE dropped = 0 ORDER BY seq DESC LIMIT 1").fetchone()
        return row[0] if row else None

    def record(self, pick: Pick, started_at: float, picked_at: float, as_try: bool = False) -> None:
        self.conn.execute(
            "INSERT INTO plays (episode_id, started_at, duration_s, pool_size, reason, picked_at, file, dropped)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (pick.episode.id, started_at, pick.episode.duration_s, pick.pool_size,
             pick.reason, picked_at, pick.episode.file, TRY if as_try else PICK))

    def mark_aired(self, episode_id: str, now: float) -> bool:
        """The engine says this episode just went on air. Returns False if no pick is waiting."""
        with self.locked():
            row = self.conn.execute(
                "SELECT seq FROM plays WHERE episode_id = ? AND aired_at IS NULL AND dropped IN (0, 2)"
                " ORDER BY seq DESC LIMIT 1", (episode_id,)).fetchone()   # newest: an older one lost its report
            if row is None:
                return False
            # A try that does get on air is a pick like any other from here on.
            self.conn.execute("UPDATE plays SET aired_at = ?, dropped = 0 WHERE seq = ?", (now, row[0]))
            return True

    def drop_unaired(self, now: float) -> int:
        """The engine restarted: picks it fetched but never played did not air.

        Only applies once at least one airing has been reported (so an engine
        that never reports cannot erase history), and only to recent picks.
        """
        with self.locked():
            newest_aired = self.conn.execute(
                "SELECT MAX(seq) FROM plays WHERE aired_at IS NOT NULL").fetchone()[0]
            if newest_aired is None:
                return 0
            cursor = self.conn.execute(
                "UPDATE plays SET dropped = 1 WHERE dropped = 0"   # newer than any aired row
                " AND seq > ? AND picked_at >= ?", (newest_aired, now - DROP_WINDOW_S))
            return cursor.rowcount

    def heartbeat(self) -> float | None:
        """Time by which the engine should next be heard from, or None with no history.

        The engine asks for a pick, and reports an airing, each time an episode
        starts. So after the latest sign of life, the next one is due within
        one episode length (the longest among the episode on air and later picks).
        """
        rows = self.conn.execute(
            "SELECT picked_at, aired_at, duration_s FROM plays ORDER BY seq DESC LIMIT 2").fetchall()
        if not rows:
            return None
        newest_aired = self.conn.execute(
            "SELECT MAX(seq) FROM plays WHERE aired_at IS NOT NULL").fetchone()[0]
        if newest_aired is not None:
            # Count from the episode on air onward. Picks fetched after it may have been
            # skipped (a damaged file), so the two newest rows alone could both be short
            # while a long episode is still playing.
            rows = self.conn.execute(
                "SELECT picked_at, aired_at, duration_s FROM plays"
                " WHERE seq >= ? ORDER BY seq DESC LIMIT 50", (newest_aired,)).fetchall()
        last_activity = max(max(picked, aired or picked) for picked, aired, _dur in rows)
        return last_activity + max(duration for _p, _a, duration in rows)

    def rows(self, limit: int | None = None, since: float | None = None, by_file: bool = False) -> list:
        """Picks that count as aired: (seq, id, start, duration, pool size, reason), newest first.

        by_file puts the file in place of the id, so a renamed episode still counts as the same one.
        """
        key = "COALESCE(file, episode_id)" if by_file else "episode_id"
        query = (f"SELECT seq, {key}, COALESCE(aired_at, started_at), duration_s, pool_size, reason"
                 " FROM plays WHERE dropped = 0")
        args: list = []
        if since is not None:
            query += " AND COALESCE(aired_at, started_at) >= ?"
            args.append(since)
        query += " ORDER BY seq DESC"
        if limit is not None:
            query += " LIMIT ?"
            args.append(limit)
        return list(self.conn.execute(query, args))

    def unreported_count(self, since: float) -> int:
        """Picks that have no on-air report and can no longer be waiting for one.

        A pick is past waiting once a later pick has aired, or once the engine has asked for two
        more since (the newest two may be the episode going on air and the one behind it). Usually
        a file the engine could not play, or a report that failed. Either way a person should
        look. This counts also when nothing at all has aired.
        """
        newest = self.conn.execute("SELECT MAX(seq) FROM plays").fetchone()[0]
        if newest is None:
            return 0
        newest_aired = self.conn.execute(
            "SELECT MAX(seq) FROM plays WHERE aired_at IS NOT NULL").fetchone()[0]
        return self.conn.execute(
            "SELECT COUNT(*) FROM plays WHERE aired_at IS NULL AND dropped IN (0, 2)"
            " AND (seq < ? OR seq <= ?) AND picked_at >= ?", (newest_aired or 0, newest - 2, since)).fetchone()[0]

    def dropped_count(self, since: float) -> int:
        return self.conn.execute(
            "SELECT COUNT(*) FROM plays WHERE dropped = 1 AND picked_at >= ?", (since,)).fetchone()[0]


def present_episodes(episodes, library_root: Path, warn=None) -> list:
    """Drop episodes whose file is missing or may not be read, so neither can stall the stream.

    os.path.isfile, not Path.is_file: before Python 3.14 (the engine image has 3.13) Path.is_file()
    raises PermissionError for a file inside a folder this user may not enter, and one such file
    would stop every pick.
    """
    kept = []
    for episode in episodes:
        path = Path(episode.file)
        path = path if path.is_absolute() else Path(library_root) / path
        if os.path.isfile(path) and os.access(path, os.R_OK):
            kept.append(episode)
        elif episode.enabled and warn is not None:
            warn(f"skipping {episode.id}: file not found, or not readable by this user: {path}")
    return kept


def recent_floor(episodes, rules: Rules) -> int:
    """How many of the newest picks may not air again yet, whatever the clock says.

    As many episodes as normally fit in the window (the window divided by the median episode
    length), but never more than half the library, so there is always something left to pick.
    Clock times can be wrong (a stale date at boot, a clock set by hand); the order of the
    picks cannot. This rule holds the window by counting.
    """
    lengths = sorted(e.duration_s for e in episodes if e.enabled)
    if not lengths or rules.cooldown_hours <= 0:
        return 0
    median = lengths[len(lengths) // 2]
    return min(len(lengths) // 2, math.ceil(rules.cooldown_hours * 3600.0 / median))


def _require_sane_clock(history: History, now: float) -> None:
    """Refuse to work with a clock that is behind the history: every gap would be measured wrong."""
    newest = history.newest_pick()
    if newest is not None and now < newest - CLOCK_SLACK_S:
        # No current time in this text: the watchdog re-sends an alert whenever its wording changes.
        raise ConfigError(f"the clock is behind the newest history entry ({_stamp(newest)}); "
                          "not picking until the clock is right. Check the clock first. Only if it is "
                          "right now and ran ahead earlier: see 'scheduler.py fix-clock'")


def _starts_by_current_id(history: History, episodes, tries: bool) -> dict:
    """Latest possible start per episode id as the catalog names it now."""
    last_played, by_file = history.latest_starts(tries)
    for episode in episodes:            # the same file under a new id is still the same episode
        seen = by_file.get(episode.file)
        if seen is not None and seen > last_played.get(episode.id, float("-inf")):
            last_played[episode.id] = seen
    return last_played


def _spell_pick(history: History, episodes, rules: Rules, floor_ids: frozenset, now: float) -> Pick | None:
    """The pick while the engine is in a spell (nothing it was handed has played), once pick_next
    has found nothing rested with the tries counted. None outside a spell.

    In this order, each step taking the episode offered least often in this spell, then the one
    offered (or aired) longest ago:
      1. If the episode handed out last was inside its window, it may be going on air right now:
         the engine fetches the next episode the moment one starts, before its on-air report can
         arrive. Then hand out an episode rested by real airings, if there is one, so that two
         early airings never follow each other.
      2. Episodes rested by real airings and outside the count rule, each RETRIES_PER_EPISODE
         times at most. Never early.
      3. Any episode outside the count rule, as often. Early: every rested episode has failed.
      4. Any episode, as often, the count rule's too: everything else has failed.
      5. Any episode, the one handed out longest ago first, so the library is taken in turn.
    The episode handed out last is never handed out next while there is any other. Weights and
    topics are not consulted.
    """
    spell = history.spell()
    if spell is None:
        return None
    settled = _starts_by_current_id(history, episodes, tries=False)
    cooldown_s = rules.cooldown_hours * 3600.0
    enabled = [e for e in episodes if e.enabled]

    def offers(episode: Episode) -> int:
        return max(spell.offers_by_id.get(episode.id, 0), spell.offers_by_file.get(episode.file, 0))

    def offered(episode: Episode) -> float:
        times = [when for when in (spell.offered_by_id.get(episode.id), spell.offered_by_file.get(episode.file))
                 if when is not None]
        return max(times) if times else settled.get(episode.id, float("-inf"))

    def rested(episode: Episode) -> bool:
        return episode.id not in floor_ids and (
            episode.id not in settled or now - settled[episode.id] >= cooldown_s)

    def handed_last(episode: Episode) -> bool:
        return episode.id == spell.newest_id or (spell.newest_file is not None and episode.file == spell.newest_file)

    def order(episode: Episode) -> tuple:
        return offers(episode), offered(episode), episode.id

    pool = [e for e in enabled if not handed_last(e)] or enabled
    rested_pool = [e for e in pool if rested(e)]
    last = [e for e in enabled if handed_last(e)]
    if rested_pool and last and not rested(last[0]):
        return Pick(min(rested_pool, key=order), len(rested_pool), REASON_NORMAL)
    steps = ((rested_pool, REASON_NORMAL),
             ([e for e in pool if e.id not in floor_ids], REASON_COOLDOWN_EXHAUSTED),
             (pool, REASON_COOLDOWN_EXHAUSTED))
    for step, reason in steps:
        fresh = [e for e in step if offers(e) < RETRIES_PER_EPISODE]
        if fresh:
            return Pick(min(fresh, key=order), len(step), reason)
    return Pick(min(pool, key=lambda e: (offered(e), e.id)), len(pool), REASON_COOLDOWN_EXHAUSTED)


def schedule_next(episodes, rules: Rules, history: History, now: float,
                  rng: random.Random) -> tuple[Pick, float]:
    """Pick, plan its start time, and record it. Returns (pick, planned start).

    The playout engine asks for the next episode while the current one is
    still airing, so the planned start is the end of the last recorded
    episode when that is still in the future. Reading history and recording
    the pick happen under one lock, so two callers cannot pick the same episode.
    """
    with history.locked():
        _require_sane_clock(history, now)
        last_end = history.last_end()
        planned = now if last_end is None else max(now, last_end)
        planned = min(planned, now + MAX_PLAN_AHEAD_S)
        floor = recent_floor(episodes, rules)
        # Recent airings are named by the id their file has NOW, so a renamed episode keeps its place.
        id_by_file = {e.file: e.id for e in episodes}
        recent = [id_by_file.get(file, episode_id)
                  for episode_id, file in history.recent_picks(max(rules.topic_gap, floor, 1))]
        last_played = _starts_by_current_id(history, episodes, tries=True)
        # The cooldown is judged at pick time, not at the planned start: an episode can start
        # earlier than planned (after a restart) but never before it is picked.
        pick = pick_next(episodes, rules, last_played, recent, now, rng, floor_ids=frozenset(recent[:floor]))
        if pick.reason == REASON_COOLDOWN_EXHAUSTED:
            again = _spell_pick(history, episodes, rules, frozenset(recent[:floor]), now)
            if again is not None:
                pick = again
        history.record(pick, started_at=planned, picked_at=now, as_try=history.retrying(now))
    return pick, planned


def engine_line(episode: Episode, path: Path) -> str:
    """The line handed to the engine: the file plus the title and id as metadata."""
    title = episode.title.replace("\\", " ").replace('"', "'")
    title = " ".join("".join(ch if ch.isprintable() else " " for ch in title).split())
    if len(title) > MAX_TITLE_CHARS:
        title = title[:MAX_TITLE_CHARS - 3].rstrip() + "..."
    return f'annotate:title="{title}",episode_id="{episode.id}":{path}'


def _inside(path: Path, station: Path) -> bool:
    try:
        Path(path).resolve().relative_to(station)
        return True
    except (ValueError, RuntimeError, OSError):     # outside, or links that lead nowhere
        return False


def _link_problem(path: Path, station: Path) -> str | None:
    """Follow `path` from the station folder one step at a time, as the engine's container will.

    The container sees the station folder under another name and nothing above it. So a link
    written as an absolute path, or one that climbs above the station folder (even if it comes
    back in by name), does not work there. Returns the reason, or None if every step is fine.
    """
    try:
        todo = list(Path(os.path.normpath(path)).relative_to(station).parts)
    except ValueError:
        return f"{path} is outside the station folder"
    current, steps = station, 0
    while todo:
        steps += 1
        if steps > 200:
            return f"{path} runs through links that never end"
        part = todo.pop(0)
        if part == "..":
            if current == station:
                return f"{path} climbs above the station folder"
            current = current.parent
            continue
        entry = current / part
        if os.path.islink(entry):           # Path.is_symlink() raises before Python 3.14 in a closed folder
            target = os.readlink(entry)
            if os.path.isabs(target):
                return f"{entry} is a link written as an absolute path"
            todo = [piece for piece in Path(target).parts if piece != "."] + todo
            continue
        current = entry
    return None


def check_station(config_path: Path, now: float | None = None) -> str:
    """Verify that a stream could run from this config. Returns a summary; raises ConfigError.

    The engine runs in a container that sees only the station folder (the folder holding
    config.yaml). So everything must live inside that folder and be named by relative paths.
    """
    config_path = Path(config_path).resolve()
    station = config_path.parent
    settings = load_settings(config_path)
    raw_paths = (_parse_yaml(_read_text(config_path), config_path) or {}).get("paths") or {}
    for key, value in raw_paths.items():
        if str(value).startswith(("/", "~")):
            raise ConfigError(f"paths.{key} must be relative to the station folder, not {str(value)!r}: "
                              "the engine can only see the station folder")
    for name, path in (("catalog", settings.catalog_path), ("library_root", settings.library_root),
                       ("history_db", settings.history_path)):
        if not _inside(path, station):
            raise ConfigError(f"paths.{name} points outside the station folder ({path}): "
                              "the engine can only see the station folder")
    for key, value in raw_paths.items():
        if ".." in Path(str(value)).parts:
            raise ConfigError(f"paths.{key} may not contain '..' ({str(value)!r}): write the path as it runs "
                              "from the station folder")
    episodes = load_catalog(settings.catalog_path)          # strict: no last-good fallback here
    enabled = [e for e in episodes if e.enabled]
    if not enabled:
        raise ConfigError("no enabled episodes in the catalog")
    real_files: dict = {}
    for episode in enabled:
        link = _link_problem(settings.library_root / episode.file, station)
        if link is not None:
            raise ConfigError(f"episode {episode.id}: {link}. Use a relative link that stays inside the "
                              "station folder: the engine sees that folder under another name and nothing above it")
        try:
            status = os.stat(settings.library_root / episode.file)
        except OSError:
            continue                    # a missing file is reported below, with the others
        target = (status.st_dev, status.st_ino)     # the file itself, whatever name or link leads to it
        if target in real_files:
            raise ConfigError(f"episode {episode.id}: file {episode.file!r} is the same file as episode "
                              f"{real_files[target]}'s, reached by another name or link; one file under two ids "
                              "would repeat inside the window")
        real_files[target] = episode.id
    missing: list = []
    playable = present_episodes(enabled, settings.library_root, missing.append)
    if not playable:
        raise ConfigError(f"none of the {len(enabled)} enabled episodes has its file in "
                          f"{settings.library_root} (missing, or not readable by this user)")
    standby = station / "media" / "standby.mp4"
    if not os.path.isfile(standby):
        if _closed_folder(standby):
            raise ConfigError(f"standby clip cannot be seen: this user may not enter a folder on the way to "
                              f"{standby} (check the folders' owner and permissions)")
        raise ConfigError(f"standby clip missing: {standby}")
    if not os.access(standby, os.R_OK):
        raise ConfigError(f"standby clip cannot be read by this user: {standby} (check its owner and permissions)")
    try:
        history = History(settings.history_path)
        try:
            history.assert_writable()
            _require_sane_clock(history, time.time() if now is None else now)
        finally:
            history.close()
    except (sqlite3.Error, OSError) as exc:
        raise ConfigError(f"history database {settings.history_path} cannot be written: {exc}") from None
    hours = sum(e.duration_s for e in playable) / 3600.0
    summary = (f"{len(playable)} playable episodes, {hours:.1f} h, "
               f"cooldown {settings.rules.cooldown_hours:g} h")
    if missing:
        summary += f"; {len(missing)} enabled episodes have no file (missing, or not readable)"
    if settings.rules.cooldown_hours > 0.6 * hours:
        summary += "; cooldown is over 60 percent of library hours, expect fallback picks"
    return summary


def can_pick(config_path: Path) -> bool:
    """True if the scheduler could still hand the engine an episode right now.

    Looser than check_station: a broken catalog still counts as able to pick when a last good
    copy exists. The watchdog uses this to tell "a typo, but episodes are airing" from "nothing
    can air until someone fixes this".
    """
    try:
        settings = load_settings(config_path)
        catalog = load_catalog_or_last_good(settings, lambda message: None)
        if not present_episodes([e for e in catalog if e.enabled], settings.library_root):
            return False
        history = History(settings.history_path)
        try:
            history.assert_writable()
            _require_sane_clock(history, time.time())
        finally:
            history.close()
        return True
    except (ConfigError, sqlite3.Error, OSError):
        return False


# ---------------------------------------------------------------- simulation

def simulate(episodes, rules: Rules, days: float, seed: int | None = None,
             start: float = 1_800_000_000.0) -> dict:
    """Run the rules for a simulated stretch of time. Touches no files."""
    rng = random.Random(seed)
    enabled = [e for e in episodes if e.enabled]
    floor = recent_floor(episodes, rules)
    last_played: dict = {}
    recent: deque = deque(maxlen=max(rules.topic_gap, floor, 1))
    counts: dict = {}
    reasons: dict = {}
    sequence: list = []
    min_gap = None
    back_to_back = 0
    now, end = start, start + days * 86400.0
    while now < end:
        newest_first = list(recent)
        pick = pick_next(episodes, rules, last_played, newest_first, now, rng,
                         floor_ids=frozenset(newest_first[:floor]))
        episode = pick.episode
        if episode.id in last_played:
            gap = now - last_played[episode.id]
            min_gap = gap if min_gap is None else min(min_gap, gap)
        if recent and recent[0] == episode.id:
            back_to_back += 1
        last_played[episode.id] = now
        recent.appendleft(episode.id)
        counts[episode.id] = counts.get(episode.id, 0) + 1
        reasons[pick.reason] = reasons.get(pick.reason, 0) + 1
        sequence.append(episode.id)
        now += episode.duration_s
    return {
        "days": days,
        "picks": len(sequence),
        "library_hours": sum(e.duration_s for e in enabled) / 3600.0,
        "min_repeat_gap_hours": None if min_gap is None else min_gap / 3600.0,
        "back_to_back": back_to_back,
        "never_aired": sorted(e.id for e in enabled if e.id not in counts),
        "plays_min": min(counts.values()) if counts else 0,
        "plays_max": max(counts.values()) if counts else 0,
        "reasons": reasons,
        "sequence": sequence,
    }


def repeats_inside_window(rows, cooldown_hours: float, only_seqs=None) -> int:
    """Count airings that started sooner than the cooldown after the same episode.

    only_seqs, when given, limits which airings are counted (earlier rows still
    serve as the "previous airing" to measure from).
    """
    last: dict = {}
    repeats = 0
    for seq, episode_id, started_at, _dur, _pool, _reason in sorted(rows):
        too_soon = episode_id in last and started_at - last[episode_id] < cooldown_hours * 3600.0
        if too_soon and (only_seqs is None or seq in only_seqs):
            repeats += 1
        last[episode_id] = started_at
    return repeats


def report_numbers(window, lookback, cooldown_hours: float, dropped: int = 0,
                   unreported: int = 0) -> dict:
    """Numbers for the report line. window: rows in the period; lookback: those plus one cooldown before."""
    return {
        "episodes": len(window),
        "hours": sum(row[3] for row in window) / 3600.0,
        "distinct": len({row[1] for row in window}),
        "fallbacks": sum(1 for row in window if row[5] != REASON_NORMAL),
        "repeats": repeats_inside_window(lookback, cooldown_hours, {row[0] for row in window}),
        "dropped": dropped,
        "unreported": unreported,
    }


# ---------------------------------------------------------------- command line

def _stamp(seconds: float) -> str:
    return dt.datetime.fromtimestamp(seconds).strftime("%Y-%m-%d %H:%M")


def _warn(message: str) -> None:
    print(f"scheduler: {message}", file=sys.stderr)


def cmd_next(args) -> int:
    settings = load_settings(args.config)
    catalog = load_catalog_or_last_good(settings, _warn)
    episodes = present_episodes(catalog, settings.library_root, _warn)
    if not any(e.enabled for e in episodes) and any(e.enabled for e in catalog):
        raise ConfigError(f"none of the enabled episodes has its file in {settings.library_root} "
                          "(missing, or not readable by this user)")
    history = History(settings.history_path)
    try:
        pick, _planned = schedule_next(episodes, settings.rules, history, time.time(), random.Random())
    finally:
        history.close()
    episode = pick.episode
    path = Path(episode.file)
    path = path if path.is_absolute() else settings.library_root / path
    if pick.reason != REASON_NORMAL:
        _warn(f"{episode.id} picked by fallback: {pick.reason}")
    print(path if args.plain else engine_line(episode, path))
    return 0


def cmd_aired(args) -> int:
    settings = load_settings(args.config)
    history = History(settings.history_path)
    try:
        if not history.mark_aired(args.episode_id, time.time()):
            _warn(f"aired report for {args.episode_id!r} matched no waiting pick")
    finally:
        history.close()
    return 0


def cmd_engine_start(args) -> int:
    settings = load_settings(args.config)
    history = History(settings.history_path)
    try:
        dropped = history.drop_unaired(time.time())
    finally:
        history.close()
    if dropped:
        _warn(f"engine start: {dropped} fetched pick(s) never aired and were dropped from history")
    return 0


def file_seconds(path: Path) -> float | None:
    """Length of a media file as ffprobe reports it; None if it cannot be read as media."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=60, check=False)
        return float(result.stdout.strip())
    except FileNotFoundError:
        raise ConfigError("ffprobe (part of ffmpeg) is needed for 'check --durations'") from None
    except (ValueError, subprocess.TimeoutExpired, OSError):
        return None


def _closed_folder(path: Path) -> bool:
    """True when this user may not enter a folder on the way to path: the file may be there, unseen."""
    try:
        os.stat(path)
    except PermissionError:
        return True
    except OSError:
        return False
    return False


def check_durations(config_path: Path) -> tuple[int, list]:
    """Compare every catalog length with the real file. Returns (files measured, problems found).

    The planned start times and the watchdog's hang detection both rest on duration_s. A wrong
    value (typed in minutes, or left over from an older cut of the file) goes unnoticed otherwise.
    """
    settings = load_settings(config_path)
    enabled = [e for e in load_catalog(settings.catalog_path) if e.enabled]
    problems = []
    playable = present_episodes(enabled, settings.library_root)
    for episode in enabled:
        path = settings.library_root / episode.file
        if episode not in playable and os.path.isfile(path):
            problems.append(f"episode {episode.id}: {episode.file} cannot be read as a media file: this user "
                            "may not open it (check the file's owner and permissions; the engine runs as "
                            "the user who started it)")
        elif episode not in playable and _closed_folder(path):
            problems.append(f"episode {episode.id}: {episode.file} cannot be read as a media file: this user "
                            "may not enter a folder on its path, so whether it is there cannot be seen (check "
                            "the folders' owner and permissions; the engine runs as the user who started it)")
        elif episode not in playable:
            problems.append(f"episode {episode.id}: {episode.file} is missing from {settings.library_root}, so it "
                            "cannot be read as a media file (prepare it again, or set enabled: false)")
    closed = len(problems)
    for episode in playable:
        real = file_seconds(settings.library_root / episode.file)
        if real is None:
            problems.append(f"episode {episode.id}: {episode.file} cannot be read as a media file "
                            "(check that the engine's user may read it; if it is damaged, rebuild it "
                            "with 'prep.py add ... --force')")
        elif abs(real - episode.duration_s) > max(2.0, 0.02 * real):
            problems.append(f"episode {episode.id}: the catalog says {episode.duration_s:.1f} s but "
                            f"the file is {real:.1f} s (correct duration_s, or rebuild the file)")
    return len(playable) + closed, problems


def cmd_check(args) -> int:
    summary = check_station(args.config)
    if args.durations:
        measured, problems = check_durations(args.config)
        if problems:
            for problem in problems:                    # every one, a line each
                _warn(problem)
            unreadable = sum(1 for problem in problems if "cannot be read as a media file" in problem)
            verdict = (f"{len(problems)} of {measured} enabled files have a problem (listed above); "
                       f"{measured - unreadable} of {measured} can be read")
            if unreadable == measured:
                raise NothingReadable(verdict + ". With no readable file only the standby clip would air")
            raise ConfigError(verdict)
        summary += f"; {measured} file lengths match the catalog"
    print(f"ok: {summary}")
    return 0


def clock_synchronized() -> bool | None:
    """True or False as the operating system reports it; None when it cannot be asked."""
    try:
        result = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                                capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    answer = result.stdout.strip().lower()
    return {"yes": True, "no": False}.get(answer) if result.returncode == 0 else None


def cmd_fix_clock(args) -> int:
    settings = load_settings(args.config)
    now = time.time()
    history = History(settings.history_path)
    try:
        newest = history.newest_pick()
        waiting = history.future_entries(now)
        if not waiting:
            print(f"the clock reads {_stamp(now)}; no history entry is dated after that. Nothing to do.")
            return 0
        ahead_h = (newest - now) / 3600.0
        print(f"the clock reads {_stamp(now)}; the newest history entry is dated {_stamp(newest)}, "
              f"{ahead_h:.1f} h after it; {waiting} entries are dated after the clock")
        synced = clock_synchronized()
        if synced is False and not args.clock_is_right:
            raise ConfigError("this machine reports that its clock is NOT synchronized, so the clock is more likely "
                              "wrong than the history. Set the clock (or wait for time sync) and the stream resumes "
                              "by itself. Nothing was changed. (--clock-is-right overrides this.)")
        if synced is None and args.apply and not args.clock_is_right:
            raise ConfigError("this machine cannot say whether its clock is synchronized (timedatectl gave no answer). "
                              "Compare the clock above with a clock you trust. If it is right, run this again "
                              "with --apply --clock-is-right. Nothing was changed.")
        if not args.apply:
            print("nothing was changed. If the clock above is right, and it ran ahead earlier, run this again "
                  "with --apply: those entries are then re-dated to now and each rests a full window from now.\n"
                  "If the clock above is wrong, do NOT apply: fix the clock and the stream resumes by itself.")
            return 0
        changed = history.redate_future(now)
    finally:
        history.close()
    print(f"{changed} history entries were re-dated to {_stamp(now)}")
    return 0


def cmd_history(args) -> int:
    settings = load_settings(args.config)
    titles = {e.id: e.title for e in load_catalog_or_last_good(settings, _warn)}
    history = History(settings.history_path)
    try:
        rows = history.rows(limit=args.count)
    finally:
        history.close()
    for _seq, episode_id, started_at, duration_s, pool_size, reason in rows:
        print(f"{_stamp(started_at)}  {duration_s / 60:5.0f} min  pool {pool_size:4d}  "
              f"{reason:18s}  {episode_id}  {titles.get(episode_id, '(not in catalog)')}")
    return 0


def cmd_report(args) -> int:
    settings = load_settings(args.config)
    cooldown = settings.rules.cooldown_hours
    history = History(settings.history_path)
    try:
        now = time.time()
        since = now - args.hours * 3600.0
        numbers = report_numbers(history.rows(since=since, by_file=True),
                                 history.rows(since=since - cooldown * 3600.0, by_file=True),
                                 cooldown, history.dropped_count(since),
                                 history.unreported_count(since))
    finally:
        history.close()
    print(f"last {args.hours:g} h: {numbers['episodes']} episodes, {numbers['hours']:.1f} h scheduled, "
          f"{numbers['distinct']} distinct, {numbers['fallbacks']} fallback picks, "
          f"{numbers['dropped']} fetched but never aired, "
          f"{numbers['unreported']} picked with no on-air report, "
          f"{numbers['repeats']} repeats inside the {cooldown:g} h window")
    return 0 if numbers["repeats"] == 0 else 1


def cmd_simulate(args) -> int:
    settings = load_settings(args.config)
    episodes = load_catalog(settings.catalog_path)
    result = simulate(episodes, settings.rules, args.days, args.seed)
    gap = result["min_repeat_gap_hours"]
    print(f"simulated days:        {result['days']:g}")
    print(f"library:               {result['library_hours']:.1f} h enabled")
    print(f"cooldown window:       {settings.rules.cooldown_hours:g} h")
    print(f"picks:                 {result['picks']}")
    print(f"shortest repeat gap:   {'no repeats' if gap is None else f'{gap:.1f} h'}")
    print(f"back-to-back repeats:  {result['back_to_back']}")
    print(f"plays per episode:     {result['plays_min']} to {result['plays_max']}")
    print(f"never aired:           {len(result['never_aired'])}")
    for reason, count in sorted(result["reasons"].items()):
        print(f"picks by {reason + ':':22s}{count}")
    if settings.rules.cooldown_hours > 0.6 * result["library_hours"]:
        print("note: cooldown is over 60 percent of library hours; expect fallback picks.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Episode scheduler for a 24/7 playout stream.")
    parser.add_argument("--config", default="config.yaml", type=Path, help="path to config.yaml")
    commands = parser.add_subparsers(dest="command", required=True)
    nxt = commands.add_parser("next", help="pick and record the next episode")
    nxt.add_argument("--plain", action="store_true", help="print only the file path")
    nxt.set_defaults(run=cmd_next)
    aired = commands.add_parser("aired", help="engine report: this episode just started playing")
    aired.add_argument("episode_id")
    aired.set_defaults(run=cmd_aired)
    start = commands.add_parser("engine-start", help="engine report: the engine has (re)started")
    start.set_defaults(run=cmd_engine_start)
    check = commands.add_parser("check", help="verify config, catalog and library")
    check.add_argument("--durations", action="store_true",
                       help="also measure every file and compare with the catalog (needs ffprobe)")
    check.set_defaults(run=cmd_check)
    fix = commands.add_parser("fix-clock", help="after the clock ran ahead: re-date future history entries "
                                               "to now (only when the clock is right)")
    fix.add_argument("--apply", action="store_true", help="make the change (without it, only show what would change)")
    fix.add_argument("--clock-is-right", action="store_true",
                     help="go ahead although the system says its clock is not synchronized")
    fix.set_defaults(run=cmd_fix_clock)
    hist = commands.add_parser("history", help="print what aired, newest first")
    hist.add_argument("-n", "--count", type=int, default=30)
    hist.set_defaults(run=cmd_history)
    rep = commands.add_parser("report", help="one-line summary; exit 1 if any repeat inside the window")
    rep.add_argument("--hours", type=float, default=24.0)
    rep.set_defaults(run=cmd_report)
    sim = commands.add_parser("simulate", help="run the rules for simulated days")
    sim.add_argument("--days", type=float, default=365.0)
    sim.add_argument("--seed", type=int, default=None)
    sim.set_defaults(run=cmd_simulate)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except NothingReadable as exc:
        _warn(f"error: {exc}")
        return 4
    except ConfigError as exc:
        _warn(f"error: {exc}")
        return 2
    except sqlite3.Error as exc:
        _warn(f"history database error: {exc}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
