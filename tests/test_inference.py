import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from analysis.cluster_inference import paired,rate

class InferenceTests(unittest.TestCase):
    def test_zero_events_still_have_upper_uncertainty(self):
        self.assertAlmostEqual(rate(0,200)['ci95'][1],1-.025**(1/200),places=12)

    def test_missing_pairs_are_not_filled_with_zero(self):
        a={('model','a'):('family',False),('model','b'):('family',True)}
        b={('model','a'):('family',True)}
        result=paired(a,b)
        self.assertEqual(result['paired_n'],1)
        self.assertEqual(result['right_only'],1)

    def test_same_family_observations_share_one_sign(self):
        a={('m1','a'):('same',False),('m2','a'):('same',False)}
        b={k:(family,True) for k,(family,_) in a.items()}
        result=paired(a,b)
        self.assertEqual(result['families'],1)
        self.assertEqual(result['family_permutation_p'],1.0)

    def test_family_mismatch_rejected(self):
        with self.assertRaises(ValueError):paired({1:('a',False)},{1:('b',True)})

if __name__=='__main__':unittest.main()
