"""Integrity checks for the traces used to draw continuous editorial charts."""

import unittest

import numpy as np
import pandas as pd

from src.research.editorial_charts import join, temporal


class EditorialCurveTests(unittest.TestCase):
    def test_interpolation_retains_knots_without_overshoot(self):
        x = [0, 1, 3, 5]
        y = [8, 3, 3, 6]
        xx, yy = join(x, y)
        np.testing.assert_array_equal(xx[::6], x)
        np.testing.assert_allclose(yy[::6], y)
        self.assertEqual((xx.min(), xx.max()), (0, 5))
        for start, end, lower, upper in [(0, 1, 3, 8), (1, 3, 3, 3), (3, 5, 3, 6)]:
            segment = yy[(xx >= start) & (xx <= end)]
            self.assertTrue(np.all(segment >= lower) and np.all(segment <= upper))

    def test_monthly_curves_break_at_skipped_and_null_months(self):
        raw = dict(name='原始值', type='scatter', mode='lines',
                   x=['2024-01', '2024-02', '2024-04', '2024-05', '2024-06', '2024-07', '2024-08'],
                   y=[1, 3, 4, 6, None, 2, 1])
        curve, observations = temporal(raw, monthly=True)
        self.assertTrue(curve['meta']['displayOnly'])
        self.assertEqual(curve['legendgroup'], observations['legendgroup'])
        self.assertEqual(curve['x'].count(None), 3)
        dates = [pd.Timestamp(x) for x in curve['x'] if x is not None]
        self.assertFalse(any(d.month in (3, 6) for d in dates))
        self.assertEqual(observations['x'], raw['x'])
        self.assertEqual(observations['y'], raw['y'])


if __name__ == '__main__':
    unittest.main()
