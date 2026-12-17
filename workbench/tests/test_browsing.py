"""Display-only summaries must never run/replace acceptance checks."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from inspecta_scp.api import Application
from inspecta_scp.controller import Controller
from inspecta_scp.browsing import evidence_index,page_args
from inspecta_scp.config import PolicyError

class BrowsingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.c=Controller(self.root/'state');self.app=Application(self.root/'state',[],[])
    def tearDown(self):self.c.close();self.temp.cleanup()
    def seed(self,n=12):
        task=self.c.store.record('development_task',{'target_file':'Example.sysml'})
        result=self.c.store.record('development_result',{'task_id':task['id']})
        scope=self.c.store.record('scoped_rulebook',{'result_id':result['id'],'title':'Test scope'})
        return [self.c.store.record('evidence_review',{'scope_id':scope['id'],'nonce':i})['id'] for i in range(n)]
    def test_paginated_index_does_not_recheck_or_claim_acceptance(self):
        ids=self.seed()
        with patch('inspecta_scp.evidence_review.EvidenceReview.inspect',side_effect=AssertionError('No proof inspection from index')):
            a=self.app.call('GET','/api/learning/evidence-index',query={'limit':['10']})
            b=self.app.call('GET','/api/learning/evidence-index',query={'offset':['10'],'limit':['10']})
        self.assertEqual(a['total'],12);self.assertEqual([r['id'] for r in a['items']+b['items']],list(reversed(ids)))
        self.assertTrue(all(r['status']=='RECORDED_NOT_RECHECKED' for r in a['items']))
    def test_workspace_omits_expensive_validation_not_fabricates_passes(self):
        with patch('inspecta_scp.evidence_review.EvidenceReview.catalog',side_effect=AssertionError('full evidence')),patch('inspecta_scp.controller.Controller.status',side_effect=AssertionError('run freshness')):
            x=self.app.call('GET','/api/learning',query={'view':['workspace']})
        self.assertFalse(x['details_loaded']);self.assertIsNone(x['scoped_rulebooks']);self.assertEqual(x['evidence_reviews']['reviews'],[])
    def test_detail_requires_valid_record_and_explicit_selection(self):
        with self.assertRaises(PolicyError):self.app.call('GET','/api/learning/evidence-detail',query={'id':['../outside']})
        with self.assertRaises(PolicyError):self.app.call('GET','/api/learning/evidence-detail',query={'id':['f'*64]})
    def test_page_bounds(self):
        for query in [{'offset':['-1']},{'limit':['26']},{'limit':['0']},{'offset':['bad']}]:
            with self.assertRaises(PolicyError):page_args(query)
    def test_index_still_verifies_stored_record_integrity(self):
        key=self.seed(1)[0];(self.root/'state/objects'/f'{key}.json').write_text('{}')
        with self.assertRaises(PolicyError):evidence_index(self.c.store,{})
    def test_overview_pagination_keeps_legacy_default(self):
        self.assertEqual(self.app.call('GET','/api/overview')['limit'],50)
        value=self.app.call('GET','/api/overview',query={'limit':['20'],'offset':['0']})
        self.assertEqual(value['limit'],20);self.assertEqual(value['total_runs'],0)
    def test_new_historical_annotation_is_not_selected_over_current_review(self):
        ids=self.seed(3)
        old=self.c.store.read_record('evidence_review',ids[0])
        annotation=self.c.store.record('evidence_review',{'scope_id':old['scope_id'],'supersedes':ids[0],'historical_successor':ids[-1],'nonce':'historical annotation created later'})
        result=evidence_index(self.c.store,{})
        self.assertEqual(result['items'][0]['id'],annotation['id'])
        self.assertEqual(result['current_examples'][0]['id'],ids[-1])
