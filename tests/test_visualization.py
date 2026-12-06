"""Regression tests for the visualization design system."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.visualization import layouts, palettes, typography  # noqa: E402


class PaletteTests(unittest.TestCase):
    def test_semantic_colours_are_unique_where_they_matter(self):
        roles = ["observed", "baseline", "model", "high_risk", "mid_risk"]
        colours = [palettes.SEMANTIC[role] for role in roles]
        self.assertEqual(len(colours), len(set(colours)))

    def test_categorical_is_colourblind_ordered(self):
        # Deuteranopia must keep the first four categories distinguishable.
        sims = [palettes.simulate(c, "deuteranopia") for c in palettes.CATEGORICAL[:4]]
        distances = [
            sum(abs(int(sims[i][k:k + 2], 16) - int(sims[j][k:k + 2], 16)) for k in (1, 3, 5))
            for i in range(4) for j in range(i + 1, 4)
        ]
        self.assertGreater(min(distances), 25)

    def test_no_rainbow_maps(self):
        self.assertNotIn("#FF0000", palettes.SEQUENTIAL)
        self.assertNotIn("#00FF00", palettes.SEQUENTIAL)


class TypographyTests(unittest.TestCase):
    def test_minimum_printed_size(self):
        report = typography.audit()
        self.assertEqual(report["below_min"], {}, "figure text below 8.5 pt")

    def test_roles_present(self):
        for role in ("body", "caption", "tick", "axis_label", "source"):
            self.assertIn(role, typography.SCALE)


class LayoutTests(unittest.TestCase):
    def test_text_width_matches_a4_margins(self):
        width_mm = layouts.TEXT_WIDTH_MM
        self.assertAlmostEqual(width_mm + 25 + 23, 210, places=1)

    def test_single_column_is_printed_at_text_width(self):
        width_in, _ = layouts.size("single")
        self.assertAlmostEqual(width_in * 25.4, 162, places=1)

    def test_override_height(self):
        _, height = layouts.size("single", 70)
        self.assertAlmostEqual(height * 25.4, 70, places=1)


if __name__ == "__main__":
    unittest.main()
