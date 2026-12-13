"""Guard the underlying numerical encodings of the denser plates."""
import unittest

import numpy as np

from src.research.dense_plates import build_dense, model_pairs
from src.research.edition_charts import Atlas, read


class DensePlates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = build_dense(Atlas())

    def test_scored_months_keep_percentage_units(self):
        p = model_pairs(read('model-month'))
        cumulative = np.array(self.a['D15'].data[-1]['y'])
        self.assertAlmostEqual(cumulative[-1], 0)
        self.assertAlmostEqual(cumulative[0], (p.gradient-p.volume).iloc[0]-(p.gradient-p.volume).mean())
        # One output slope per *interval*, not per interpolated nominal quota.
        first = self.a['D16'].data[0]
        for mo, l, r, slope in first['meta']['rows']:
            src=read('model-month').query("domain=='temporal' and rule=='gradient' and month==@mo").set_index('fraction')
            self.assertAlmostEqual(slope,(src.loc[r/100,'coverage']-src.loc[l/100,'coverage'])/(r-l),places=4)

    def test_archive_amounts_are_not_flight_counts(self):
        t = self.a['D01'].data[0]
        self.assertTrue(all(lo<=q1<=q3<=hi for lo,q1,q3,hi in zip(t['low'],t['open'],t['close'],t['high'])))
        self.assertEqual(len(self.a['D02'].data[0]['x']),348)

    def test_rootogram_same_denominator_and_replay_vectors(self):
        trace = self.a['D21'].data[0]
        self.assertAlmostEqual(sum(trace['base'][i]**2 for i in range(len(trace['base']))),sum(y*y for y in trace['y']),places=5)
        self.assertEqual(len(self.a['D22'].layout['annotations']),6)
        self.assertTrue(all(t['type']=='scatter' for t in self.a['D22'].data))


if __name__ == '__main__':
    unittest.main()
