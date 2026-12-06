"""Scientific contracts plus optional checks on the actual local research build."""

import unittest

import numpy as np
import pandas as pd

from src.research.china import parse, parse_airports
from src.research.common import AUDIT, TABLES, ROOT, fingerprint, load
from src.research.estimate import bootstrap, rate
from src.research.model import build_panel


class TestResearchContracts(unittest.TestCase):
    def test_calendar_gaps_are_not_adjacent(self):
        mat=np.arange(12)[:,None]
        estimate=lambda x:x[...,0]/len(mat)
        self.assertEqual(bootstrap(mat,estimate,block=3,periods=np.arange(12)*2)[2],0)
        interval,_,n=bootstrap(mat,estimate,block=3,periods=np.arange(12))
        self.assertGreater(n,0)
        self.assertLess(interval[0],interval[1])

    def test_missing_denominator(self):
        self.assertTrue(np.isnan(rate(1,0)))
        self.assertEqual(rate(3,12),25)

    def test_never_use_target_month_to_issue(self):
        cube=pd.DataFrame({'month':['2024-01','2024-03','2024-01','2024-03'],
                           'airport_id':[1,1,2,2],'carrier':3,'daypart':1,
                           'flights':[51,1000,49,1000],'minutes':[4,8000.,2,6000.], 'valid':[50,900,47,901]})
        a=build_panel(cube).query("month=='2024-03'")
        b=build_panel(cube[cube.month!='2024-03']).query("month=='2024-03'")
        self.assertEqual(a.airport_id.tolist(),[1])
        self.assertEqual(b.airport_id.tolist(),[1])
        self.assertEqual(a.lag_records.tolist(),b.lag_records.tolist())
        self.assertTrue(b.minutes.isna().all())

    def test_unrelated_china_page_not_parseable(self):
        with self.assertRaises(ValueError):
            parse('<p>Only national totals; no observed rates.</p>')

    def test_official_airport_unexpected_heading(self):
        with self.assertRaises(ValueError):
            parse_airports([['Wrong table']]*5)

    @unittest.skipUnless((TABLES/'month-metrics.csv').is_file(),'local data not available')
    def test_real_state_closure(self):
        m=pd.read_csv(TABLES/'month-metrics.csv')
        states=['arrivals','cancellations','diversions','arrival_missing','status_conflict','bad_status']
        self.assertTrue(m[states].sum(axis=1).eq(m.records).all())
        self.assertTrue((m.late180<=m.late60).all() and (m.late60<=m.late15).all() and (m.late15<=m.arrivals).all())
        self.assertEqual(m.records.sum(),load(AUDIT/'scan.json')['reporting_records'])

    @unittest.skipUnless((AUDIT/'replay-rebuild.json').is_file(),'local replay not available')
    def test_real_replay_pairing(self):
        audit=load(AUDIT/'replay-rebuild.json')
        self.assertTrue(audit['matches_frozen'])
        c=pd.read_csv(TABLES/'replay-capacity-rebuilt.csv')
        self.assertEqual(c.groupby(['month','cap_pct','efficiency']).inserted.nunique().max(),1)
        self.assertTrue((c.inserted<=c.requested).all() and (c.proxy<=c.inserted).all())

    @unittest.skipUnless((AUDIT/'publication.json').is_file(),'local proofs not available')
    def test_proof_hashes(self):
        manifest=AUDIT/'edition-publication.json'
        ver=load(manifest if manifest.is_file() else AUDIT/'publication.json')
        self.assertEqual(len(ver['pdfs']),5)
        public_manifest = ROOT / 'docs/audit/public-reports.json'
        public_hashes = load(public_manifest)['sha256'] if public_manifest.is_file() else {}
        for r in ver['pdfs']:
            self.assertIn(fingerprint(ROOT/r['path']), {r['sha256'], public_hashes.get(r['path'])})


if __name__=='__main__':
    unittest.main()
