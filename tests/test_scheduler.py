"""Behavior contract for the scheduler. Run: python3 -m unittest discover -s tests -v"""
import datetime as dt
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0


def make_library(count, minutes=40, topics=None, **extra):
    """count episodes of equal length; topics maps index -> list of topics."""
    topics = topics or {}
    return [s.Episode(id=f"ep{n:03d}", title=f"Episode {n}", file=f"ep{n:03d}.mp4",
                      duration_s=minutes * 60.0, topics=frozenset(topics.get(n, [])), **extra)
            for n in range(count)]


class CooldownTests(unittest.TestCase):
    def test_no_repeat_inside_window_over_a_simulated_year(self):
        library = make_library(120)                    # 80 hours
        rules = s.Rules(cooldown_hours=40, topic_gap=0)
        result = s.simulate(library, rules, days=365, seed=7)
        self.assertGreaterEqual(result["min_repeat_gap_hours"], 40.0)
        self.assertEqual(result["reasons"], {s.REASON_NORMAL: result["picks"]})
        self.assertEqual(result["never_aired"], [])

    def test_window_holds_with_mixed_lengths(self):
        rng = random.Random(3)
        library = [s.Episode(id=f"e{n}", title="t", file="f", duration_s=rng.uniform(600, 5400))
                   for n in range(200)]
        hours = sum(e.duration_s for e in library) / 3600.0
        rules = s.Rules(cooldown_hours=0.5 * hours, topic_gap=0)
        result = s.simulate(library, rules, days=200, seed=11)
        self.assertGreaterEqual(result["min_repeat_gap_hours"], rules.cooldown_hours)

    def test_small_library_never_stalls_and_never_airs_back_to_back(self):
        library = make_library(3)
        rules = s.Rules(cooldown_hours=1000, topic_gap=2)
        result = s.simulate(library, rules, days=30, seed=1)
        self.assertGreater(result["picks"], 1000)
        self.assertEqual(result["back_to_back"], 0)
        self.assertIn(s.REASON_COOLDOWN_EXHAUSTED, result["reasons"])

    def test_exhausted_cooldown_airs_the_longest_rested_episode(self):
        library = make_library(3)
        rules = s.Rules(cooldown_hours=1000)
        last = {"ep000": T0 - 300, "ep001": T0 - 900, "ep002": T0 - 600}
        pick = s.pick_next(library, rules, last, ["ep000"], T0, random.Random(0))
        self.assertEqual(pick.episode.id, "ep001")
        self.assertEqual(pick.reason, s.REASON_COOLDOWN_EXHAUSTED)

    def test_single_episode_library_still_answers(self):
        library = make_library(1)
        pick = s.pick_next(library, s.Rules(), {"ep000": T0 - 60}, ["ep000"], T0, random.Random(0))
        self.assertEqual(pick.episode.id, "ep000")

    def test_zero_cooldown_still_avoids_back_to_back(self):
        library = make_library(2)
        result = s.simulate(library, s.Rules(cooldown_hours=0, topic_gap=0), days=10, seed=5)
        self.assertEqual(result["back_to_back"], 0)

    def test_episode_becomes_eligible_exactly_at_the_window(self):
        library = make_library(1)
        rules = s.Rules(cooldown_hours=2)
        early = s.pick_next(library, rules, {"ep000": T0 - 7199}, [], T0, random.Random(0))
        on_time = s.pick_next(library, rules, {"ep000": T0 - 7200}, [], T0, random.Random(0))
        self.assertEqual(early.reason, s.REASON_COOLDOWN_EXHAUSTED)
        self.assertEqual(on_time.reason, s.REASON_NORMAL)


class TopicTests(unittest.TestCase):
    def test_topic_gap_is_honored_when_possible(self):
        topics = {n: [f"topic{n % 6}"] for n in range(60)}
        library = make_library(60, topics=topics)
        rules = s.Rules(cooldown_hours=10, topic_gap=2)
        result = s.simulate(library, rules, days=120, seed=2)
        by_id = {e.id: e for e in library}
        sequence = result["sequence"]
        for index in range(2, len(sequence)):
            current = by_id[sequence[index]].topics
            for back in (1, 2):
                self.assertFalse(current & by_id[sequence[index - back]].topics,
                                 f"topic repeated within gap at pick {index}")
        self.assertNotIn(s.REASON_TOPIC_RELAXED, result["reasons"])

    def test_topic_gap_relaxes_instead_of_stalling(self):
        library = make_library(10, topics={n: ["space"] for n in range(10)})
        rules = s.Rules(cooldown_hours=1, topic_gap=2)
        result = s.simulate(library, rules, days=5, seed=2)
        self.assertGreater(result["reasons"].get(s.REASON_TOPIC_RELAXED, 0), 0)
        self.assertGreaterEqual(result["min_repeat_gap_hours"], 1.0)

    def test_topics_compare_without_case_or_spaces(self):
        episodes = s.parse_catalog([
            {"id": "a", "file": "a.mp4", "duration_s": 60, "topics": [" SPACE "]},
            {"id": "b", "file": "b.mp4", "duration_s": 60, "topics": ["space"]},
        ])
        self.assertEqual(episodes[0].topics, episodes[1].topics)


class SelectionTests(unittest.TestCase):
    def test_disabled_episodes_never_air(self):
        library = make_library(20)
        library[4] = s.Episode(id="ep004", title="off", file="x", duration_s=2400, enabled=False)
        result = s.simulate(library, s.Rules(cooldown_hours=5), days=60, seed=9)
        self.assertNotIn("ep004", result["sequence"])
        self.assertEqual(result["never_aired"], [])

    def test_all_disabled_is_a_clear_error(self):
        library = [s.Episode(id="a", title="a", file="a", duration_s=60, enabled=False)]
        with self.assertRaises(s.ConfigError):
            s.pick_next(library, s.Rules(), {}, [], T0, random.Random(0))

    def test_same_seed_gives_same_sequence_and_different_seed_does_not(self):
        library = make_library(80)
        rules = s.Rules(cooldown_hours=20)
        first = s.simulate(library, rules, days=30, seed=42)["sequence"]
        again = s.simulate(library, rules, days=30, seed=42)["sequence"]
        other = s.simulate(library, rules, days=30, seed=43)["sequence"]
        self.assertEqual(first, again)
        self.assertNotEqual(first, other)

    def test_order_does_not_settle_into_a_cycle(self):
        library = make_library(30)
        rules = s.Rules(cooldown_hours=10, topic_gap=0)
        sequence = s.simulate(library, rules, days=120, seed=6)["sequence"]
        for period in range(1, 200):
            tail = sequence[-400:]
            self.assertNotEqual(tail[period:], tail[:-period], f"cycle of length {period}")

    def test_heavier_weight_airs_more_often(self):
        library = make_library(10)
        library[0] = s.Episode(id="ep000", title="hit", file="x", duration_s=2400, weight=5.0)
        result = s.simulate(library, s.Rules(cooldown_hours=0, topic_gap=0), days=400, seed=4)
        counts = {i: result["sequence"].count(i) for i in ("ep000", "ep001")}
        self.assertGreater(counts["ep000"], 2 * counts["ep001"])

    def test_fresh_episodes_get_the_boost_only_while_fresh(self):
        today = dt.datetime.fromtimestamp(T0, dt.timezone.utc).date()
        library = make_library(10)
        library[0] = s.Episode(id="ep000", title="new", file="x", duration_s=2400,
                               published=today - dt.timedelta(days=3))
        library[1] = s.Episode(id="ep001", title="old", file="x", duration_s=2400,
                               published=today - dt.timedelta(days=900))
        rules = s.Rules(cooldown_hours=0, topic_gap=0, fresh_days=30, fresh_boost=6.0)
        rng = random.Random(8)
        picks = [s.pick_next(library, rules, {}, [], T0, rng).episode.id for _ in range(6000)]
        self.assertGreater(picks.count("ep000"), 3 * picks.count("ep001"))
        self.assertLess(abs(picks.count("ep001") - picks.count("ep002")), 200)


class HistoryTests(unittest.TestCase):
    def test_restart_keeps_the_cooldown(self):
        library = make_library(6)
        rules = s.Rules(cooldown_hours=3, topic_gap=0)   # 4 h library, 3 h window
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "state" / "history.db"
            now = T0
            aired = []
            for _ in range(40):                           # reopen the file every pick
                history = s.History(db)
                pick, planned = s.schedule_next(library, rules, history, now, random.Random())
                history.close()
                aired.append((pick.episode.id, planned))
                now = planned + pick.episode.duration_s
            last = {}
            for episode_id, started in aired:
                if episode_id in last:
                    self.assertGreaterEqual(started - last[episode_id], 3 * 3600.0)
                last[episode_id] = started
            history = s.History(db)
            self.assertEqual(s.repeats_inside_window(history.rows(), 3), 0)
            self.assertEqual(len(history.rows()), 40)
            history.close()

    def test_a_pick_requested_early_is_planned_after_the_current_episode(self):
        library = make_library(5)
        history = s.History(":memory:")
        _first, start_one = s.schedule_next(library, s.Rules(), history, T0, random.Random(1))
        _second, start_two = s.schedule_next(library, s.Rules(), history, T0 + 5, random.Random(1))
        self.assertEqual(start_one, T0)
        self.assertEqual(start_two, T0 + 2400.0)
        history.close()

    def test_runaway_requests_cannot_plan_far_into_the_future(self):
        library = make_library(50)
        history = s.History(":memory:")
        for _ in range(40):
            _pick, planned = s.schedule_next(library, s.Rules(cooldown_hours=1), history, T0, random.Random())
            self.assertLessEqual(planned, T0 + s.MAX_PLAN_AHEAD_S)
        history.close()

    def test_after_downtime_the_next_pick_starts_now(self):
        library = make_library(5)
        history = s.History(":memory:")
        s.schedule_next(library, s.Rules(), history, T0, random.Random(1))
        _pick, planned = s.schedule_next(library, s.Rules(), history, T0 + 86400, random.Random(1))
        self.assertEqual(planned, T0 + 86400)
        history.close()

    def test_repeats_inside_window_counts_violations(self):
        rows = [(1, "a", 0.0, 60, 1, "normal"), (2, "b", 100.0, 60, 1, "normal"),
                (3, "a", 3000.0, 60, 1, "normal"), (4, "a", 9000.0, 60, 1, "normal")]
        self.assertEqual(s.repeats_inside_window(rows, 1), 1)


class CatalogTests(unittest.TestCase):
    def test_bad_catalogs_are_rejected_with_a_reason(self):
        good = {"id": "a", "file": "a.mp4", "duration_s": 60}
        bad_cases = [
            [],
            "not a list",
            [good, dict(good)],                                   # duplicate id
            [good, dict(good, file="other.mp4")],                 # duplicate id, different file
            [{"file": "a.mp4", "duration_s": 60}],                # no id
            [{"id": "a", "duration_s": 60}],                      # no file
            [dict(good, duration_s=0)],
            [dict(good, duration_s="long")],
            [dict(good, weight=0)],
            [dict(good, weight=-1)],
            [dict(good, published="last tuesday")],
            [dict(good, topics="space")],
        ]
        for case in bad_cases:
            with self.subTest(case=case), self.assertRaises(s.ConfigError):
                s.parse_catalog(case)

    def test_bad_rules_are_rejected(self):
        for bad in ({"cooldown_hours": -1}, {"topic_gap": 1.5}, {"fresh_boost": 0},
                    {"cooldown_hours": "soon"}, {"cooldown_hours": float("nan")}):
            with self.subTest(bad=bad), self.assertRaises(s.ConfigError):
                s.parse_rules(bad)

    def test_defaults_apply_when_fields_are_left_out(self):
        episode = s.parse_catalog([{"id": 7, "file": "a.mp4", "duration_s": "90"}])[0]
        self.assertEqual((episode.id, episode.title, episode.weight, episode.enabled), ("7", "7", 1.0, True))
        self.assertEqual(s.parse_rules(None), s.Rules())

    def test_missing_files_are_skipped_not_fatal(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "ep000.mp4").write_bytes(b"x")
            warnings = []
            kept = s.present_episodes(make_library(3), Path(folder), warnings.append)
            self.assertEqual([e.id for e in kept], ["ep000"])
            self.assertEqual(len(warnings), 2)


class CommandLineTests(unittest.TestCase):
    def test_next_prints_an_annotated_path_and_records_it(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "library").mkdir()
            (root / "library" / "one.mp4").write_bytes(b"x")
            (root / "catalog.yaml").write_text(
                '- id: one\n  title: \'The "Quoted" One\'\n  file: one.mp4\n  duration_s: 120\n'
                '- id: gone\n  file: gone.mp4\n  duration_s: 120\n', encoding="utf-8")
            (root / "config.yaml").write_text(
                "cooldown_hours: 1\npaths:\n  library_root: library\n", encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = s.main(["--config", str(root / "config.yaml"), "next"])
            self.assertEqual(code, 0)
            expected = f"annotate:title=\"The 'Quoted' One\",episode_id=\"one\":{(root / 'library' / 'one.mp4').resolve()}"
            self.assertEqual(out.getvalue().strip(), expected)
            self.assertIn("gone", err.getvalue())
            self.assertTrue((root / "state" / "history.db").is_file())

    def test_broken_config_exits_2_and_prints_nothing_to_stdout(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "config.yaml"
            config.write_text("cooldown_hours: [unclosed\n", encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = s.main(["--config", str(config), "next"])
            self.assertEqual(code, 2)
            self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
