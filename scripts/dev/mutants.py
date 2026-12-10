#!/usr/bin/env python3
"""Mutation check: break the code on purpose, one change at a time, and confirm the tests notice.

A mutant that SURVIVES marks behavior no test is watching. A mutant that cannot be
applied means this list has fallen behind the code and must be updated.
Run from anywhere: python3 scripts/dev/mutants.py [--list] [--only TEXT]     (needs ffmpeg for the prep mutants)
  --list       count the mutants and name any that no longer apply; run none
  --only TEXT  run only the mutants whose label contains TEXT
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
S, W, P = "playout/scheduler.py", "playout/watchdog.py", "playout/prep.py"

MUTANTS = [
    # --- scheduler: the rules
    ("cooldown edge: >= becomes >", S, "now - last_played[e.id] >= cooldown_s", "now - last_played[e.id] > cooldown_s"),
    ("cooldown inverted", S, "now - last_played[e.id] >= cooldown_s", "now - last_played[e.id] <= cooldown_s"),
    ("topic filter removed", S, "if not (e.topics & recent_topics)]", "if True]"),
    ("topic gap looks back only 1", S, "recent_ids[:rules.topic_gap]", "recent_ids[:1]"),
    ("back-to-back guard removed", S, "    if not_last:\n        pool = not_last", "    if False:\n        pool = not_last"),
    ("fallback may repeat the last episode", S, "        others = [e for e in enabled if e.id != last_id]\n", "        others = list(enabled)\n"),
    ("fallback ignores the recent floor", S, "[e for e in others if e.id not in floor_ids] or others or enabled", "others or enabled"),
    ("fallback airs newest instead of oldest", S, "oldest = min(candidates", "oldest = max(candidates"),
    ("fresh boost ignored", S, "weight *= rules.fresh_boost", "weight *= 1"),
    ("fresh boost never expires", S, "if 0 <= age_days <= rules.fresh_days:", "if 0 <= age_days:"),
    ("disabled episodes air", S, "enabled = [e for e in episodes if e.enabled]\n    if not enabled:\n        raise ConfigError(\"no enabled episodes in the catalog\")\n    recent_ids", "enabled = list(episodes)\n    recent_ids"),
    ("weights ignored", S, "rng.choices(pool, weights=weights, k=1)", "rng.choices(pool, k=1)"),
    ("planned start ignores the episode on air", S, "planned = now if last_end is None else max(now, last_end)", "planned = now"),
    ("plan-ahead clamp removed", S, "planned = min(planned, now + MAX_PLAN_AHEAD_S)", "planned = planned"),
    # --- scheduler: catalog checks
    ("duplicate ids accepted", S, "        if episode_id in seen:", "        if False:"),
    ("zero duration accepted", S, "f\"{where}: duration_s\", 0, strict=True)", "f\"{where}: duration_s\", 0)"),
    ("misspelled settings ignored", S, "    _reject_unknown(data, KNOWN_SETTINGS, f\"{config_path}: unknown setting\")\n", ""),
    ("misspelled paths ignored", S, "    _reject_unknown(paths, KNOWN_PATHS, f\"{config_path}: unknown entry under paths\")\n", ""),
    ("misspelled catalog fields ignored", S, "        _reject_unknown(raw, KNOWN_FIELDS, f\"{where}: unknown field\")\n", ""),
    ("two ids may share a file", S, "        if file_name in files:", "        if False:"),
    ("check passes without a standby clip", S, "    if not os.path.isfile(standby):", "    if False:"),
    ("check never tries to write history", S, "            history.assert_writable()\n            _require_sane_clock(history, time.time() if now is None else now)\n", "            _require_sane_clock(history, time.time() if now is None else now)\n"),
    ("can_pick never tries to write history", S, "            history.assert_writable()\n            _require_sane_clock(history, time.time())\n", "            _require_sane_clock(history, time.time())\n"),
    ("next blames the catalog when files are missing", S, "    if not any(e.enabled for e in episodes) and any(e.enabled for e in catalog):", "    if False:"),
    ("heartbeat forgets the episode on air after skipped picks", S, "\" WHERE seq >= ? ORDER BY seq DESC LIMIT 50\", (newest_aired,)).fetchall()", "\" WHERE seq >= ? ORDER BY seq DESC LIMIT 2\", (0,)).fetchall()"),
    ("unsafe ids accepted", S, "if not ID_PATTERN.fullmatch(episode_id):", "if False:"),
    ("id check ignores a trailing newline", S, "if not ID_PATTERN.fullmatch(episode_id):", "if not ID_PATTERN.match(episode_id):"),
    ("quoted enabled accepted", S, "        if not isinstance(enabled, bool):", "        if False:"),
    ("true accepted as a number", S, "    if isinstance(value, bool):\n        raise ConfigError(f\"{name} must be a number, got {value!r}\")\n", ""),
    ("title quotes not cleaned", S, ".replace('\"', \"'\")", ""),
    ("long titles not shortened", S, "    if len(title) > MAX_TITLE_CHARS:", "    if False:"),
    ("title control characters kept", S, "ch if ch.isprintable() else \" \"", "ch"),
    # --- scheduler: history truth
    ("dropped picks still count as recent", S, "\"SELECT episode_id, file FROM plays WHERE dropped = 0 ORDER BY seq DESC LIMIT ?\"", "\"SELECT episode_id, file FROM plays ORDER BY seq DESC LIMIT ?\""),
    ("dropped picks still listed", S, "\" FROM plays WHERE dropped = 0\")\n        args: list = []", "\" FROM plays WHERE 1 = 1\")\n        args: list = []"),
    ("drop ignores the time limit", S, "\" AND seq > ? AND picked_at >= ?\", (newest_aired, now - DROP_WINDOW_S))", "\" AND seq > ? AND picked_at >= ?\", (newest_aired, 0))"),
    ("drop without any aired report", S, "            if newest_aired is None:\n                return 0", "            if newest_aired is None:\n                newest_aired = 0"),
    ("aired report credited to the oldest waiting pick", S, "\" ORDER BY seq DESC LIMIT 1\", (episode_id,)).fetchone()", "\" ORDER BY seq ASC LIMIT 1\", (episode_id,)).fetchone()"),
    ("heartbeat ignores aired reports", S, "last_activity = max(max(picked, aired or picked) for picked, aired, _dur in rows)", "last_activity = max(picked for picked, aired, _dur in rows)"),
    ("heartbeat uses the shorter episode", S, "return last_activity + max(duration for _p, _a, duration in rows)", "return last_activity + min(duration for _p, _a, duration in rows)"),
    # --- scheduler: last-good catalog and station check
    ("no fallback to the last good catalog", S, "        if not os.path.isfile(good):\n            raise\n", "        raise\n"),
    ("last good copy never saved", S, "            os.replace(partial, good)", "            pass"),
    ("station check accepts no playable file", S, "    if not playable:\n        raise ConfigError(f\"none of the", "    if False:\n        raise ConfigError(f\"none of the"),
    ("station check uses the last good copy", S, "    episodes = load_catalog(settings.catalog_path)          # strict: no last-good fallback here", "    episodes = load_catalog_or_last_good(settings, lambda m: None)"),
    # --- scheduler: report and history commands
    ("repeat counter off by boundary", S, "started_at - last[episode_id] < cooldown_hours * 3600.0", "started_at - last[episode_id] <= cooldown_hours * 3600.0"),
    ("report never counts repeats", S, "        if too_soon and (only_seqs is None or seq in only_seqs):\n            repeats += 1", "        if too_soon and (only_seqs is None or seq in only_seqs):\n            repeats += 0"),
    ("report counts repeats outside the period", S, "        if too_soon and (only_seqs is None or seq in only_seqs):", "        if too_soon:"),
    ("report ignores fallbacks", S, "\"fallbacks\": sum(1 for row in window if row[5] != REASON_NORMAL),", "\"fallbacks\": 0,"),
    ("report exit code ignores repeats", S, "    return 0 if numbers[\"repeats\"] == 0 else 1", "    return 0"),
    ("history shows wrong order", S, 'query += " ORDER BY seq DESC"', 'query += " ORDER BY seq ASC"'),
    ("config error exit code", S, "        _warn(f\"error: {exc}\")\n        return 2", "        _warn(f\"error: {exc}\")\n        return 0"),
    # --- watchdog
    ("watchdog: stopped engine restarted not started", W, "    if not running:\n        return START", "    if not running:\n        return RESTART"),
    ("watchdog: no grace after restart", W, "if started_at is not None and now - started_at < grace_s:", "if False:"),
    ("watchdog: hung engine ignored", W, "        return RESTART                 # running but no longer scheduling: hung", "        return OK"),
    ("watchdog: stall grace ignored", W, "now > last_end + grace_s", "now > last_end"),
    ("watchdog: alert threshold", W, "ALERT_AFTER_FAILURES = 3", "ALERT_AFTER_FAILURES = 300"),
    ("watchdog: down alert repeats every check", W, "and now - self.last_down_alert >= ALERT_REPEAT_S:", "and True:"),
    ("watchdog: restarts on a config problem", W, "        if action == RESTART and problem is not None and self.picks_blocked():", "        if False:"),
    ("watchdog: config problem switches off all other checks", W, "        if action == RESTART and problem is not None and self.picks_blocked():", "        if problem is not None:"),
    ("watchdog: config problem never reported", W, "            self.alert(f\"Playout config problem: {problem}. Episodes may be off the air until it is fixed.\")", "            pass"),
    ("watchdog: config problem repeated every check", W, "        if changed or now - self.last_problem_alert >= ALERT_REPEAT_S:", "        if True:"),
    ("watchdog: config problem alert spans many lines", W, "        return \" \".join(str(exc).split())[:MAX_PROBLEM_CHARS]", "        return str(exc)[:MAX_PROBLEM_CHARS]"),
    ("watchdog: config problem alert has no length limit", W, "        return \" \".join(str(exc).split())[:MAX_PROBLEM_CHARS]", "        return \" \".join(str(exc).split())"),
    ("watchdog: youtube not-live ignored", W, "        self.youtube_misses += 1", "        self.youtube_misses += 0"),
    ("watchdog: youtube unknown treated as down", W, "                self.last_unknown_alert = now\n            return\n", "                self.last_unknown_alert = now\n            live = False\n"),
    ("watchdog: unanswered youtube check never reported", W, "            if (self.youtube_unknown >= UNKNOWN_BEFORE_ALERT\n", "            if (False\n"),
    ("watchdog: unanswered youtube count never resets", W, "            return\n        self.youtube_unknown = 0\n", "            return\n"),
    ("watchdog: unanswered youtube alert repeats every check", W, "                    and now - self.last_unknown_alert >= ALERT_REPEAT_S):", "                    and True):"),
    ("watchdog: youtube restart repeats", W, "        if self.youtube_misses == ALERT_AFTER_FAILURES:", "        if self.youtube_misses >= ALERT_AFTER_FAILURES:"),
    ("watchdog: youtube error means not live", W, "    except Exception:                  # no network, quota, bad key: unknown, never \"not live\"\n        return None", "    except Exception:\n        return False"),
    ("watchdog: youtube missing video means live", W, "            return False               # deleted, private, or wrong id: not publicly live", "            return True"),
    # --- prep
    ("prep: broken catalog gives a traceback", P, "    entries = _parse_yaml(_read_text(catalog_path), catalog_path) or []", "    entries = yaml.safe_load(open(catalog_path)) or []"),
    ("prep: non-mapping format accepted", P, "    if chosen is not None and not isinstance(chosen, dict):", "    if False:"),
    ("prep: master may be overwritten", P, "    if source.resolve() == target.resolve():", "    if False:"),
    ("prep: force not required", P, "    if os.path.exists(target) and not force:", "    if False:"),
    ("prep: partial file left behind", P, "    finally:\n        if os.path.exists(partial):\n            partial.unlink()", "    finally:\n        pass"),
    ("prep: silent master accepted", P, "        if needed not in streams:", "        if False:"),
    ("prep: cut applied to picture only", P, "    stream(\"0:a:0\", \"atrim\", \"asetpts\", \"a\", \"v=0:a=1\", audio, \"aout\")", "    parts.append(f\"[0:a:0]{audio}[aout]\")"),
    ("prep: cut keeps the removed stretch", P, "    return ([(0, start)] if start > 0 else []) + [(end, None)]", "    return ([(0, start)] if start > 0 else []) + [(start, None)]"),
    ("prep: keyframe spacing wrong", P, "gop = int(fps * fmt[\"keyframe_seconds\"])", "gop = int(fps * 10)"),
    ("prep: loudness never measured", P, "        measured = measure_loudness(source, fmt, cut)", "        measured = None"),
    ("prep: loudness target ignored", P, "    base = f\"loudnorm=I={fmt['loudness_lufs']}:TP=-1.5:LRA=11\"", "    base = \"loudnorm=I=-30:TP=-1.5:LRA=11\""),
    ("prep: silence accepted as a measurement", P, "    if not all(math.isfinite(value) for value in measured.values()):\n        return None", "    if False:\n        return None"),
    ("prep: force leaves the old duration", P, "    elif not update_duration(settings.catalog_path, episode_id, duration):", "    elif False:"),
    ("prep: duration update hits the wrong episode", P, "            inside = bool(id_line.match(line))", "            inside = True"),
    ("prep: catalog append loses newline separation", P, 'separator = "" if existing == "" or existing.endswith("\\n") else "\\n"', 'separator = ""'),
    ("prep: standby lands in the catalog folder", P, "    target = Path(args.config).resolve().parent / \"media\" / \"standby.mp4\"", "    target = Path(args.config).resolve().parent / \"standby.mp4\""),
    # --- added after the independent review
    ('cooldown judged at the planned start', S, '        pick = pick_next(episodes, rules, last_played, recent, now, rng, floor_ids=frozenset(recent[:floor]))', '        pick = pick_next(episodes, rules, last_played, recent, planned, rng, floor_ids=frozenset(recent[:floor]))'),
    ("pick lock removed (double picks)", S, "    with history.locked():\n        _require_sane_clock(history, now)\n", "    if True:\n        _require_sane_clock(history, now)\n"),
    ("recent floor ignored by the rules", S, "              if e.id not in floor_ids\n", "              if True\n"),
    ('scheduler does not pass the recent floor', S, '        pick = pick_next(episodes, rules, last_played, recent, now, rng, floor_ids=frozenset(recent[:floor]))', '        pick = pick_next(episodes, rules, last_played, recent, now, rng, floor_ids=frozenset())'),
    ("picking continues with the clock behind", S, "    with history.locked():\n        _require_sane_clock(history, now)\n", "    with history.locked():\n"),
    ("small clock steps back refused", S, "now < newest - CLOCK_SLACK_S", "now < newest"),
    ("station check ignores the clock", S, "            _require_sane_clock(history, time.time() if now is None else now)\n", ""),
    ("can_pick ignores the clock", S, "            _require_sane_clock(history, time.time())\n", ""),
    ("a renamed file is treated as new", S, "        if seen is not None and seen > last_played.get(episode.id, float(\"-inf\")):", "        if False:"),
    ("report counts distinct episodes by id only", S, "history.rows(since=since, by_file=True),", "history.rows(since=since, by_file=False),"),
    ("report counts repeats by id only", S, "history.rows(since=since - cooldown * 3600.0, by_file=True),", "history.rows(since=since - cooldown * 3600.0, by_file=False),"),
    ("absolute paths accepted", S, "        if str(value).startswith((\"/\", \"~\")):", "        if False:"),
    ("paths outside the station accepted", S, "        if not _inside(path, station):", "        if False:"),
    ("links leading outside are not followed", S, "        Path(path).resolve().relative_to(station)", "        Path(os.path.abspath(path)).relative_to(station)"),
    ("can_pick ignores missing files", S, "        if not present_episodes([e for e in catalog if e.enabled], settings.library_root):\n            return False", "        if False:\n            return False"),
    ("can_pick refuses the last good copy", S, "        catalog = load_catalog_or_last_good(settings, lambda message: None)", "        catalog = load_catalog(settings.catalog_path)"),
    ("watchdog: a typo with episodes still airing blocks hang recovery", W, "        if action == RESTART and problem is not None and self.picks_blocked():", "        if action == RESTART and problem is not None:"),
    ("watchdog: stopped engine left down during a config problem", W, "        if action == RESTART and problem is not None and self.picks_blocked():", "        if action in (START, RESTART) and problem is not None and self.picks_blocked():"),
    ("watchdog: restart loop threshold", W, "RESTARTS_BEFORE_ALERT = 3\n", "RESTARTS_BEFORE_ALERT = 300\n"),
    ("watchdog: old restarts never forgotten", W, "if now - moment < RESTART_WINDOW_S]", "if True]"),
    ("watchdog: its own restarts not counted", W, "            code, output = self.run_docker(action)\n            self.restarts.append(now)\n", "            code, output = self.run_docker(action)\n"),
    ("watchdog: Docker's restarts not counted", W, "            self.restarts.extend([now] * new)", "            pass"),
    ("watchdog: restarts from before it started are counted", W, "        if self.docker_restarts_seen is not None and count > self.docker_restarts_seen:", "        if count > (self.docker_restarts_seen or 0):"),
    ("watchdog: damaged history crashes it", W, "    except (sqlite3.Error, OSError):\n        return HEARTBEAT_UNKNOWN", "    except OSError:\n        return HEARTBEAT_UNKNOWN"),
    ("watchdog: unreadable history treated as no history", W, "    except (sqlite3.Error, OSError):\n        return HEARTBEAT_UNKNOWN", "    except (sqlite3.Error, OSError):\n        return None"),
    ("watchdog: one failing check ends it", W, "        except Exception as exc:        # one bad cycle must never end the watch", "        except ConfigError as exc:"),
    ("fix-clock re-dates nothing", S, "\" WHERE picked_at > ?\", (now, now, now, now))", "\" WHERE picked_at > ?\", (now, now, now, now + 1e12))"),
    ("fix-clock re-dates every entry", S, "\" WHERE picked_at > ?\", (now, now, now, now))", "\" WHERE picked_at > ?\", (now, now, now, 0))"),
    ("wrong-clock message changes every minute", S, "f\"the clock is behind the newest history entry ({_stamp(newest)}); \"", "f\"the clock ({now}) is behind the newest history entry ({_stamp(newest)}); \""),
    ("watchdog: its own failing checks never reported", W, "            if self.errors >= ALERT_AFTER_FAILURES and now - self.last_error_alert >= ALERT_REPEAT_S:", "            if False:"),
    ("watchdog: its own failing checks reported every time", W, "and now - self.last_error_alert >= ALERT_REPEAT_S:", "and True:"),
    ("watchdog: error count never resets", W, "            self.alert(\"Playout watchdog can complete its checks again.\")\n        self.errors = 0\n", "            self.alert(\"Playout watchdog can complete its checks again.\")\n"),
    ("watchdog: return to working checks not announced", W, "            self.alert(\"Playout watchdog can complete its checks again.\")\n", "            pass\n"),
    # --- added after the second independent review
    ('recent airings of a renamed file keep the old id', S, 'recent = [id_by_file.get(file, episode_id)', 'recent = [episode_id'),
    ('recent floor always zero', S, '    return min(len(lengths) // 2, math.ceil(rules.cooldown_hours * 3600.0 / median))', '    return 0'),
    ('recent floor may cover the whole library', S, '    return min(len(lengths) // 2, math.ceil(rules.cooldown_hours * 3600.0 / median))', '    return math.ceil(rules.cooldown_hours * 3600.0 / median)'),
    ('recent floor ignores the window', S, '    return min(len(lengths) // 2, math.ceil(rules.cooldown_hours * 3600.0 / median))', '    return len(lengths) // 2'),
    ('recent floor counts disabled episodes', S, '    lengths = sorted(e.duration_s for e in episodes if e.enabled)\n    if not lengths or rules.cooldown_hours <= 0:', '    lengths = sorted(e.duration_s for e in episodes)\n    if not lengths or rules.cooldown_hours <= 0:'),
    ('duration check accepts any length', S, '        elif abs(real - episode.duration_s) > max(2.0, 0.02 * real):', '        elif False:'),
    ('duration check stops at an unreadable file', S, '    except (ValueError, subprocess.TimeoutExpired, OSError):\n        return None\n\n\ndef _closed_folder', '    except (ValueError, subprocess.TimeoutExpired, OSError):\n        raise ConfigError(str(path)) from None\n\n\ndef _closed_folder'),
    ('clock error does not name the way out', S, 'see \'scheduler.py fix-clock\'")', 'ask someone")'),
    ('clock error does not say to check the clock', S, 'Check the clock first. ', ''),
    ('fix-clock changes history without --apply', S, '        if not args.apply:', '        if False:'),
    ('fix-clock ignores an unsynchronized clock', S, '        if synced is False and not args.clock_is_right:', '        if False:'),
    ('fix-clock treats an unknown clock as unsynchronized', S, '    return {"yes": True, "no": False}.get(answer) if result.returncode == 0 else None', '    return {"yes": True}.get(answer, False) if result.returncode == 0 else False'),
    ('file spellings not normalized', S, 'os.path.normpath(str(raw["file"]))', 'str(raw["file"])'),
    ('two ids may reach one file through a link', S, '        if target in real_files:', '        if False:'),
    ('links written as absolute paths accepted', S, '        if link is not None:', '        if False:'),
    ('watchdog: hang restarts not recorded', W, '            if action == RESTART:\n                self.hangs.append(now)\n', ''),
    ('watchdog: a single hang raises the alarm', W, 'HANGS_BEFORE_ALERT = 2', 'HANGS_BEFORE_ALERT = 1'),
    # --- added after the third independent review
    ('write test leaves a row behind', S, '        finally:\n            self.conn.execute("ROLLBACK")\n\n    def latest_starts', '        finally:\n            self.conn.execute("COMMIT")\n\n    def latest_starts'),
    ('unreported picks never counted', S, '" AND (seq < ? OR seq <= ?) AND picked_at >= ?", (newest_aired or 0, newest - 2, since)).fetchone()[0]', '" AND (seq < ? OR seq <= ?) AND picked_at >= ?", (0, 0, since)).fetchone()[0]'),
    ('unreported count ignores the period', S, '" AND (seq < ? OR seq <= ?) AND picked_at >= ?", (newest_aired or 0, newest - 2, since)).fetchone()[0]', '" AND (seq < ? OR seq <= ?) AND picked_at >= ?", (newest_aired or 0, newest - 2, 0)).fetchone()[0]'),
    ('failed picks not counted while nothing airs', S, '" AND (seq < ? OR seq <= ?) AND picked_at >= ?", (newest_aired or 0, newest - 2, since)).fetchone()[0]', '" AND (seq < ? OR seq <= ?) AND picked_at >= ?", (newest_aired or 0, 0, since)).fetchone()[0]'),
    ('a pick still waiting is counted as failed', S, '" AND (seq < ? OR seq <= ?) AND picked_at >= ?", (newest_aired or 0, newest - 2, since)).fetchone()[0]', '" AND (seq < ? OR seq <= ?) AND picked_at >= ?", (newest_aired or 0, newest - 1, since)).fetchone()[0]'),
    ('aired time ignored for cooldown', S, '                latest = aired_at\n', '                latest = started_at\n'),
    ('lost report: the pick is trusted at its planned start', S, 'latest = started_at if next_report is None else max(started_at, next_report)', 'latest = started_at'),
    ('duration problems do not fail the check command', S, '        if problems:\n            for problem in problems:', '        if False:\n            for problem in problems:'),
    ('only five problems are listed', S, '            for problem in problems:                    # every one, a line each', '            for problem in problems[:5]:'),
    ('nothing readable is an ordinary problem', S, '            if unreadable == measured:', '            if False:'),
    ('a link climbing above the station is followed', S, '            if current == station:\n                return f"{path} climbs above the station folder"', '            if False:\n                return f"{path} climbs above the station folder"'),
    ('an absolute link deeper in the path is accepted', S, '            if os.path.isabs(target):', '            if False:'),
    ('links in a circle are followed forever', S, '        if steps > 200:', '        if steps > 200 and False:'),
    ('hard links to one file accepted', S, '        target = (status.st_dev, status.st_ino)', '        target = (status.st_dev, id(episode))'),
    ('fix-clock applies under a clock it cannot ask about', S, '        if synced is None and args.apply and not args.clock_is_right:', '        if False:'),
    ('fix-clock cannot be overridden', S, '        if synced is False and not args.clock_is_right:', '        if synced is False:'),
    ('fix-clock refuses even to look under an unknown clock', S, '        if synced is None and args.apply and not args.clock_is_right:', '        if synced is None and not args.clock_is_right:'),
    ('simulate ignores the count rule', S, '                         floor_ids=frozenset(newest_first[:floor]))', '                         floor_ids=frozenset())'),
    ('watchdog: failure counter never resets', W, '            self.failures = 0\n            self._check_airing(now)', '            self._check_airing(now)'),
    ('watchdog: restart loop never reported', W, '        if len(self.restarts) >= RESTARTS_BEFORE_ALERT:\n            if not self._told_recently(now):', '        if False:\n            if not self._told_recently(now):'),
    ('watchdog: loop alert repeats every check', W, '            if not self._told_recently(now):\n                self.alert(f"Playout engine has needed', '            if True:\n                self.alert(f"Playout engine has needed'),
    ('watchdog: loop alert doubles the down alert', W, '        return now - self.last_loop_alert < ALERT_REPEAT_S or now - self.last_down_alert < ALERT_REPEAT_S', '        return now - self.last_loop_alert < ALERT_REPEAT_S'),
    ('watchdog: stability never announced', W, '            self.alert(f"Playout engine is stable again: no restart for {int((now - self.last_restart) // 60)} minutes.")', '            pass'),
    ('watchdog: stability announced again and again', W, '            self.alert(f"Playout engine is stable again: no restart for {int((now - self.last_restart) // 60)} minutes.")\n            self.loop_alerted = False', '            self.alert(f"Playout engine is stable again: no restart for {int((now - self.last_restart) // 60)} minutes.")'),
    ('watchdog: repeated hangs never reported', W, '        if len(self.hangs) >= HANGS_BEFORE_ALERT and not fast_loop', '        if False and not fast_loop'),
    ('watchdog: hangs forgotten after an hour', W, 'if now - moment < HANG_WINDOW_S]', 'if now - moment < RESTART_WINDOW_S * 2]'),
    ('watchdog: hangs never forgotten', W, 'if now - moment < HANG_WINDOW_S]', 'if True]'),
    ('watchdog: the hang alert repeats with no new hang', W, '                self._report_repeated_hang(now)\n', '                pass\n        self._report_repeated_hang(now)\n'),
    ('watchdog: picks that never air are not reported', W, '        if stalled:\n            if now - self.last_stall_alert >= ALERT_REPEAT_S:', '        if False:\n            if now - self.last_stall_alert >= ALERT_REPEAT_S:'),
    ('watchdog: the never-airing alert repeats every check', W, '            if now - self.last_stall_alert >= ALERT_REPEAT_S:', '            if True:'),
    ('watchdog: one waiting pick counts as never airing', W, 'STALLED_PICKS = 5', 'STALLED_PICKS = 1'),
    ('watchdog: never-airing check answered with a restart', W, '            self.failures = 0\n            self._check_airing(now)', '            self.failures = 0\n            self._check_airing(now)\n            self.run_docker(RESTART) if self.stall_alerted else None'),
    ('prep: a picture that starts late is accepted', P, '            and abs(starts["video"] - starts["audio"]) > START_TOLERANCE_S:', '            and False:'),
    ('prep: any difference in start is refused', P, 'START_TOLERANCE_S = 0.5 ', 'START_TOLERANCE_S = 0.0 '),
    ('missing files kept', S, '        if os.path.isfile(path) and os.access(path, os.R_OK):\n            kept.append(episode)', '        if os.access(path, os.R_OK) or not path.exists():\n            kept.append(episode)'),
    ('unreadable files kept', S, '        if os.path.isfile(path) and os.access(path, os.R_OK):', '        if os.path.isfile(path):'),
    ('a catalog file outside the station is accepted', S, '        link = _link_problem(settings.library_root / episode.file, station)\n', '        link = None\n'),
    # --- added after the fourth independent review
    ('aired report marks nothing', S, 'self.conn.execute("UPDATE plays SET aired_at = ?, dropped = 0 WHERE seq = ?", (now, row[0]))', 'pass'),
    ('a try that airs stays a try', S, '"UPDATE plays SET aired_at = ?, dropped = 0 WHERE seq = ?"', '"UPDATE plays SET aired_at = ? WHERE seq = ?"'),
    ('an on-air report cannot find a try', S, '"SELECT seq FROM plays WHERE episode_id = ? AND aired_at IS NULL AND dropped IN (0, 2)"', '"SELECT seq FROM plays WHERE episode_id = ? AND aired_at IS NULL AND dropped = 0"'),
    ('file not recorded with the pick', S, 'pick.reason, picked_at, pick.episode.file, TRY if as_try else PICK))', 'pick.reason, picked_at, None, TRY if as_try else PICK))'),
    ('dropped picks forgotten by the cooldown', S, '"SELECT episode_id, file, started_at, aired_at, dropped FROM plays ORDER BY seq DESC"', '"SELECT episode_id, file, started_at, aired_at, dropped FROM plays WHERE dropped != 1 ORDER BY seq DESC"'),
    ('tries keep resting episodes after the stream is back', S, '            if kind == TRY and (next_report is not None or not tries):', '            if False:'),
    ('tries rest nothing even while nothing airs', S, '            if kind == TRY and (next_report is not None or not tries):', '            if kind == TRY:'),
    ('failed picks are never recorded as tries', S, 'as_try=history.retrying(now))', 'as_try=False)'),
    ('every pick is recorded as a try', S, 'as_try=history.retrying(now))', 'as_try=True)'),
    ('picks discarded by a restart count as waiting', S, '"SELECT COUNT(*), MIN(picked_at) FROM plays WHERE dropped IN (0, 2) AND seq > ? AND picked_at > ?"', '"SELECT COUNT(*), MIN(picked_at) FROM plays WHERE seq > ? AND picked_at > ?"'),
    ('tries are not seen by the never-airing check', S, '"SELECT COUNT(*), MIN(picked_at) FROM plays WHERE dropped IN (0, 2) AND seq > ? AND picked_at > ?"', '"SELECT COUNT(*), MIN(picked_at) FROM plays WHERE dropped = 0 AND seq > ? AND picked_at > ?"'),
    ('picks made while an episode is on air count as a stall', S, '            (after_seq, on_air_until)).fetchone()', '            (after_seq, float("-inf"))).fetchone()'),
    ('tries are left out of the count of failed picks', S, '"SELECT COUNT(*) FROM plays WHERE aired_at IS NULL AND dropped IN (0, 2)"', '"SELECT COUNT(*) FROM plays WHERE aired_at IS NULL AND dropped = 0"'),
    ('a file this user may not open is passed over by the length check', S, '        if episode not in playable and os.path.isfile(path):', '        if False:'),
    ('closed files are not counted by the length check', S, '    return len(playable) + closed, problems', '    return len(playable), problems'),
    ('dot-dot in a catalog file is accepted', S, '        if ".." in Path(str(raw["file"])).parts:', '        if False:'),
    ('dot-dot in a config path is accepted', S, '        if ".." in Path(str(value)).parts:', '        if False:'),
    ('watchdog: stable again without a new sign of life', W, '        return beat > self.settled_beat', '        return True'),
    ('watchdog: stable again before an hour has passed', W, '                and now - self.last_restart >= RESTART_WINDOW_S:', '                and True:'),
    ('watchdog: never-airing ignores the grace period', W, 'stalled = count >= STALLED_PICKS and oldest is not None and now - oldest > self.grace_s', 'stalled = count >= STALLED_PICKS and oldest is not None'),
    ('watchdog: airing again is not announced', W, '            self.alert("Playout episodes are going on air again.")', '            pass'),
    ('watchdog: airing again is announced over and over', W, '            self.alert("Playout episodes are going on air again.")\n            self.stall_alerted = False', '            self.alert("Playout episodes are going on air again.")'),
    ('watchdog: an emptied waiting list is taken for recovery', W, '        elif self.stall_alerted and last_aired != self.aired_when_stalled:', '        elif self.stall_alerted:'),
    ('watchdog: a single check with a stall reports healthy', W, '            healthy = action == OK and watch.problem_alerted is None and not watch.stall_alerted', '            healthy = action == OK and watch.problem_alerted is None'),
    ('prep: a cut on a master with offset streams is accepted', P, '            and abs(starts["video"] - starts["audio"]) > CUT_START_TOLERANCE_S:', '            and False:'),
    ('prep: a cut is refused for any offset at all', P, 'CUT_START_TOLERANCE_S = 0.04 ', 'CUT_START_TOLERANCE_S = 0.0 '),
    # --- added after the fifth independent review
    ('lost reports at episode pace count as tries', S, '        return all(later - earlier < limit for later, earlier in zip(times, times[1:]))', '        return True'),
    ('one fast gap is enough to call it retrying', S, '        return all(later - earlier < limit for later, earlier in zip(times, times[1:]))', '        return any(later - earlier < limit for later, earlier in zip(times, times[1:]))'),
    ('tries are judged by the average gap', S, '        return all(later - earlier < limit for later, earlier in zip(times, times[1:]))', '        return (times[0] - times[-1]) / len(rows) < limit'),
    ('retrying is judged against the longest episode', S, 'limit = TRY_SPACING * min(duration for _picked, duration in rows)', 'limit = TRY_SPACING * max(duration for _picked, duration in rows)'),
    ('gaps up to nearly a full episode count as retries', S, 'TRY_SPACING = 0.75 ', 'TRY_SPACING = 0.95 '),
    ('two failed picks are enough for tries', S, 'TRIES_AFTER_PICKS = 5\n', 'TRIES_AFTER_PICKS = 2\n'),
    ('a fallback after a spell of tries is judged with the tries counted', S, '            if again is not None:\n                pick = again\n', '            if False:\n                pick = again\n'),
    ('the episode handed out last is matched by id only', S, '        return episode.id == spell.newest_id or (spell.newest_file is not None and episode.file == spell.newest_file)', '        return episode.id == spell.newest_id'),
    ('the spell rules may hand out the last file again', S, '    pool = [e for e in enabled if not handed_last(e)] or enabled\n', '    pool = list(enabled)\n'),
    ('after an early pick the next may be early too', S, '    if rested_pool and last and not rested(last[0]):', '    if False:'),
    ('the spell rules offer the count rule with the rest', S, '             ([e for e in pool if e.id not in floor_ids], REASON_COOLDOWN_EXHAUSTED),', '             (list(pool), REASON_COOLDOWN_EXHAUSTED),'),
    ('the spell rules offer the count rule first', S, "    steps = ((rested_pool, REASON_NORMAL),\n             ([e for e in pool if e.id not in floor_ids], REASON_COOLDOWN_EXHAUSTED),\n             (pool, REASON_COOLDOWN_EXHAUSTED))", "    steps = ((rested_pool, REASON_NORMAL),\n             (pool, REASON_COOLDOWN_EXHAUSTED),\n             ([e for e in pool if e.id not in floor_ids], REASON_COOLDOWN_EXHAUSTED))"),
    ('the spell rules ignore the count rule for rested episodes', S, '        return episode.id not in floor_ids and (\n            episode.id not in settled', '        return (\n            episode.id not in settled'),
    ('the spell rules offer a failing episode without end', S, '        fresh = [e for e in step if offers(e) < RETRIES_PER_EPISODE]', '        fresh = list(step)'),
    ('the spell rules never offer a failed episode again', S, 'RETRIES_PER_EPISODE = 2 ', 'RETRIES_PER_EPISODE = 0 '),
    ('the spell rules offer each episode three times', S, 'RETRIES_PER_EPISODE = 2 ', 'RETRIES_PER_EPISODE = 3 '),
    ('the spell rules always hand out the same episodes', S, '            return Pick(min(fresh, key=order), len(step), reason)', '            return Pick(min(fresh, key=lambda e: e.id), len(step), reason)'),
    ('the last resort ignores when each was handed out', S, '    return Pick(min(pool, key=lambda e: (offered(e), e.id)), len(pool), REASON_COOLDOWN_EXHAUSTED)', '    return Pick(min(pool, key=lambda e: e.id), len(pool), REASON_COOLDOWN_EXHAUSTED)'),
    ('the spell rules order by airings only, not by offers', S, '        return max(times) if times else settled.get(episode.id, float("-inf"))', '        return settled.get(episode.id, float("-inf"))'),
    ('offers in a spell are counted by id only', S, '        return max(spell.offers_by_id.get(episode.id, 0), spell.offers_by_file.get(episode.file, 0))', '        return spell.offers_by_id.get(episode.id, 0)'),
    ('the spell rules replace topic-relaxed picks too', S, '        if pick.reason == REASON_COOLDOWN_EXHAUSTED:\n            again = _spell_pick(', '        if pick.reason != REASON_NORMAL:\n            again = _spell_pick('),
    ('prep: one percent of the length may go missing', P, '        tolerance = LENGTH_TOLERANCE_S', '        tolerance = max(1.0, 0.01 * expected)'),
    ('prep: --accept-length ignored', P, '                if not accept_length or length is None:', '                if True:'),
    ('prep: --accept-length is silent', P, '                print(f"prep: note: {message}; accepted because of --accept-length", file=sys.stderr)', '                pass'),
    ("prep: cut past the end accepted", P, "        if cut[0] >= picture_s or cut[1] > picture_s + 0.5:", "        if False:"),
    ("prep: prepared length never verified", P, "            if length is None or abs(length - expected) > tolerance:", "            if False:"),
    ("prep: short sound not padded", P, "{_loudnorm(fmt, measured)},apad\"", "{_loudnorm(fmt, measured)}\""),
    ("prep: sound and picture mismatch not mentioned", P, "    if sound_s is not None and abs(sound_s - picture_s) > 1.0:", "    if False:"),
    ("prep: accented letters dropped from ids", P, "unicodedata.normalize(\"NFKD\", text)", "text"),
    ("prep: bumper lands outside media/bumpers", P, "/ \"media\" / \"bumpers\" /", "/ \"media\" /"),
    # --- added after the documentation audits of 2026-12-10
    ('a missing file is not named by the length check', S, '        elif episode not in playable:\n            problems.append(', '        elif False:\n            problems.append('),
    # --- added after the two re-reads of the 0.3.1 fixes
    ('a missing file alone refuses the start', S, '            if unreadable == measured:\n', "            if unreadable == measured or any('is missing from' in problem for problem in problems):\n"),
    ('a file in a closed folder is called missing', S, '        elif episode not in playable and _closed_folder(path):', '        elif False:'),
    ('library files are looked up with Path.is_file', S, '        if os.path.isfile(path) and os.access(path, os.R_OK):', '        if path.is_file() and os.access(path, os.R_OK):'),
    ('links are looked up with Path.is_symlink', S, '        if os.path.islink(entry):', '        if entry.is_symlink():'),
    ('the standby clip is looked up with Path.is_file', S, '    if not os.path.isfile(standby):', '    if not standby.is_file():'),
    ('alerts go out with urllib\'s own User-Agent', W, '"User-Agent": ALERT_USER_AGENT', '"X-Sender": ALERT_USER_AGENT'),
    # --- added after the second re-reads
    ('an alert answered by a redirect counts as delivered', W, 'urllib.request.build_opener(_NoRedirect).open(request, timeout=15)', 'urllib.request.urlopen(request, timeout=15)'),
    ('a standby clip in a closed folder is called missing', S, '        if _closed_folder(standby):', '        if False:'),
    ('the watchdog reads a closed state folder as no history', W, '        return HEARTBEAT_UNKNOWN if _closed_folder(history_path) else None', '        return None'),
    ('the watchdog tests the history with Path.exists', W, '    if not os.path.exists(history_path):\n        return HEARTBEAT_UNKNOWN', '    if not history_path.exists():\n        return HEARTBEAT_UNKNOWN'),
    ('prep: a master in a closed folder is called missing', P, '        if _closed_folder(source):', '        if False:'),
    ('prep: a file it may not write ends in a traceback', P, '    except (PrepError, ConfigError, OSError) as exc:', '    except (PrepError, ConfigError) as exc:'),
    ('prep: the master is tested with Path.is_file', P, '    if not os.path.isfile(source):', '    if not source.is_file():'),
    # --- added after the final checks
    ('a standby clip this user may not read passes the check', S, '    if not os.access(standby, os.R_OK):', '    if False:'),
    ('prep: measures and encodes before finding the library folder closed', P, '    if not os.access(target.parent, os.W_OK | os.X_OK):', '    if False:'),
    ('the watchdog accepts a report hour past 23', W, '    if report_hour != int(report_hour) or report_hour > 23:', '    if False:'),
    ('the watchdog accepts nan and inf as settings', W, '    if not math.isfinite(value):', '    if False:'),
    ('the watchdog starts with an alert address that is not one', W, '    if webhook and not webhook.startswith(("https://", "http://")):', '    if False:'),
    ('the watchdog starts with half of the YouTube settings', W, '    if bool(api_key) != bool(video_id):', '    if False:'),
    ('prep: encodes before finding the catalog closed', P, '    if not os.access(catalog if os.path.exists(catalog) else catalog.parent, os.W_OK):', '    if False:'),
]


def main() -> int:
    killed, survived, broken = 0, [], []
    args = sys.argv[1:]
    if args not in ([], ["--list"]) and not (len(args) == 2 and args[0] == "--only"):
        print("usage: mutants.py [--list] [--only TEXT]", file=sys.stderr)
        return 2
    if "--list" in sys.argv:
        stale = [label for label, rel, old, _new in MUTANTS
                 if (ROOT / rel).read_text(encoding="utf-8").count(old) != 1]
        print(f"mutants: {len(MUTANTS)}  not applicable: {len(stale)}")
        for label in stale:
            print(f"  NOT APPLIED  {label}")
        return 1 if stale else 0
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else ""    # --only TEXT: labels containing it
    for label, rel, old, new in [mutant for mutant in MUTANTS if only in mutant[0]]:
        source = (ROOT / rel).read_text(encoding="utf-8")
        if source.count(old) != 1:
            broken.append(label)
            continue
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder) / "repo"
            shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns("demo", "review", ".git", "__pycache__", "*.tar.gz", "*.out"))
            (work / rel).write_text(source.replace(old, new), encoding="utf-8")
            try:
                result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                                        cwd=work, capture_output=True, text=True, timeout=600)
                caught = result.returncode != 0
            except subprocess.TimeoutExpired:
                caught = True                      # a mutant that hangs the tests is noticed
        if caught:
            killed += 1
        else:
            survived.append(label)
    print(f"mutants: {len(MUTANTS)}  killed: {killed}  survived: {len(survived)}  could not apply: {len(broken)}")
    for label in survived:
        print(f"  SURVIVED  {label}")
    for label in broken:
        print(f"  NOT APPLIED (text not found exactly once)  {label}")
    return 0 if not survived and not broken else 1


if __name__ == "__main__":
    sys.exit(main())
