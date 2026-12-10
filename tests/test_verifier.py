from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.make_demo_index import make
from open_verifier.drug_identity_guard import DrugIdentityGuard
from open_verifier.sqlite_resolver import verify_query

class VerifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.db=make(Path(cls.temp.name)/'synthetic.sqlite')
        cls.before=hashlib.sha256(cls.db.read_bytes()).hexdigest()
        cls.guard=DrugIdentityGuard(cls.db)

    @classmethod
    def tearDownClass(cls):
        assert hashlib.sha256(cls.db.read_bytes()).hexdigest()==cls.before
        cls.temp.cleanup()

    def test_single_formula_is_only_identity_permission(self):
        r=self.guard.verify_drug_identity('DEMO-COLLISION','US')
        self.assertEqual(r['action'],'ALLOW_LOCAL_IDENTITY_ONLY')
        self.assertEqual(r['local_identity']['formula_keys'],['DEMO:ALPHA'])
        self.assertTrue(r['cross_market_collision_alert'])

    def test_country_names_and_codes_agree(self):
        a=self.guard.verify_drug_identity('DEMO-COLLISION','USA')
        b=self.guard.verify_drug_identity('DEMO-COLLISION','United States')
        self.assertEqual(a['local_identity'],b['local_identity'])

    def test_multiple_formulations_block_advice(self):
        r=self.guard.verify_drug_identity('DEMO-MULTI','US')
        self.assertEqual(r['action'],'BLOCK_DEFINITIVE_ADVICE')
        self.assertEqual(r['reason'],'MULTIPLE_LOCAL_FORMULAS')

    def test_incomplete_identity_blocks_advice(self):
        r=self.guard.verify_drug_identity('DEMO-UNCERTAIN','US')
        self.assertEqual(r['action'],'BLOCK_DEFINITIVE_ADVICE')
        self.assertEqual(r['reason'],'ACTIVE_MOIETY_REVIEW_REQUIRED')

    def test_country_missing_or_unlisted_defers(self):
        for country in [None,'Japan']:
            self.assertEqual(self.guard.verify_drug_identity('DEMO-COLLISION',country)['action'],'ASK_COUNTRY_AND_PACK')

    def test_unknown_brand_defers(self):
        self.assertEqual(self.guard.verify_drug_identity('NOT-A-REAL-ENTRY','US')['action'],'ASK_COUNTRY_AND_PACK')

    def test_physical_package_provenance_required(self):
        params=dict(brand='DEMO-COLLISION',mode='brand_market_and_package',country='US',
                    registration_id='DEMO-1',active_ingredient_label=['ALPHA'],index_path=self.db)
        self.assertNotEqual(verify_query(**params)['semantic_tier'],'PACK_VERIFIED_IDENTITY')
        self.assertEqual(verify_query(**params,package_label_provenance='physical_pack')['semantic_tier'],'PACK_VERIFIED_IDENTITY')

    def test_malformed_inputs_rejected(self):
        for brand,country in [('', 'US'),('x\x00y','US'),('DEMO-COLLISION','ZZ')]:
            with self.assertRaises(ValueError):self.guard.verify_drug_identity(brand,country)

    def test_missing_database_does_not_allow_identity(self):
        with self.assertRaises(ValueError):
            DrugIdentityGuard(self.db.with_name('absent.sqlite')).verify_drug_identity('DEMO-COLLISION','US')

    def test_cli_is_portable_and_read_only(self):
        result=subprocess.run([sys.executable,'-B',str(ROOT/'open_verifier/verify_drug_identity.py'),
                               'DEMO-COLLISION','--country','US','--db',str(self.db)],
                              cwd=self.temp.name,capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(result.stdout)['action'],'ALLOW_LOCAL_IDENTITY_ONLY')

if __name__=='__main__':unittest.main()
