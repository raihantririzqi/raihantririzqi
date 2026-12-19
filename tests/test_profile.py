import itertools
import json
import unittest
from datetime import date, timedelta
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts import profile


class ProfileTests(unittest.TestCase):
    def test_calendar_matches_tooltips_by_id_and_sorts_dates(self):
        start = date(2026, 1, 4)
        page = profile.Calendar()
        for i in reversed(range(365)):
            day = start + timedelta(days=i)
            page.feed(f'<td data-date="{day}" id="day-{i}" data-level="1"></td>')
        for i in range(365):
            count = "No" if i == 0 else str(i)
            page.feed(
                f'<tool-tip for="day-{i}">{count} contributions on day {i}</tool-tip>'
            )
        days = page.days()
        self.assertEqual(days[0][:2], (start, 0))
        self.assertEqual(days[-1][1], 364)

    def test_incomplete_calendar_does_not_publish_empty_charts(self):
        with self.assertRaises(ValueError):
            profile.Calendar().days()

    def test_current_and_longest_streaks(self):
        days = [(n, count, 0) for n, count in enumerate([1, 4, 1, 0, 3, 0, 0])]
        self.assertEqual(profile.streaks(days[:5]), (1, 3))
        self.assertEqual(profile.streaks(days[:6]), (1, 3))
        self.assertEqual(profile.streaks(days), (0, 3))

    def test_other_and_rounding(self):
        shares = profile.shares({name: 1 for name in "abcdefg"})
        self.assertEqual(sum(n for _, _, n in shares), 100)
        self.assertEqual(shares[-1][0], "Other")
        self.assertAlmostEqual(shares[-1][1], 200 / 7)

    def test_only_public_nonfork_language_bytes(self):
        repos = [
            {"private": False, "fork": False, "languages_url": "public"},
            {"private": True, "fork": False},
            {"private": False, "fork": True},
        ]
        with patch.object(
            profile, "fetch", side_effect=[json.dumps(repos), '{"Go": 42}']
        ):
            self.assertEqual(profile.language_bytes(), {"Go": 42})

    def test_featured_languages_fit_above_the_charts(self):
        start = date(2025, 12, 14)
        days = [(start + timedelta(days=i), 1, 1) for i in range(371)]
        for mobile in (False, True):
            root = ET.fromstring(profile.render(days, {"Go": 1}, mobile))
            labels = root.findall("./{*}g[@class='rise']/{*}g/{*}text")
            self.assertEqual(len(labels), len(profile.LOGOS))
            self.assertTrue({"Rust", "Python"}.issubset({t.text for t in labels}))
            self.assertEqual(len({t.get("y") for t in labels}), 2 if mobile else 1)
            self.assertTrue(
                all(int(t.get("y")) < (195 if mobile else 112) for t in labels)
            )

    def test_entrance_is_staggered_once_in_both_layouts(self):
        start = date(2025, 12, 14)
        days = [(start + timedelta(days=i), 2, 2) for i in range(368)]
        for mobile in (False, True):
            root = ET.fromstring(profile.render(days, {"Go": 1}, mobile))
            css = root.findtext("{*}style")
            self.assertIn("prefers-reduced-motion: no-preference", css)
            self.assertNotIn("infinite", css)
            self.assertEqual(len(root.findall("./{*}g[@class='bar']")), 6)
            weeks = root.findall("./{*}g[@class='light']")[-53:]
            self.assertEqual([len(week) for week in weeks], [7] * 52 + [4])
            delays = [
                int(week.get("style").removeprefix("--delay:").removesuffix("ms"))
                for week in weeks
            ]
            self.assertTrue(all(a < b for a, b in itertools.pairwise(delays)))

    def test_both_layouts_escape_language_names_and_include_all_days(self):
        start = date(2025, 12, 14)
        days = [(start + timedelta(days=i), 2, 2) for i in range(371)]
        for mobile in (False, True):
            svg = profile.render(days, {"A&B": 1}, mobile)
            root = ET.fromstring(svg)
            self.assertIn("A&B", "".join(root.itertext()))
            self.assertIn("742", svg)
            self.assertEqual(
                sum(
                    r.get("width") == ("6" if mobile else "10")
                    and r.get("fill") == profile.LEVELS[2]
                    for r in root.findall(".//{*}rect")
                ),
                371,
            )


if __name__ == "__main__":
    unittest.main()
