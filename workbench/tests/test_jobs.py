"""Continuation tests use synthetic models; no model calls or proof passes inferred."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from inspecta_scp.approvals import Approvals
from inspecta_scp.controller import Controller
from inspecta_scp.config import PolicyError
from inspecta_scp.jobs import Jobs
from inspecta_scp.repairs import Repairs


class JobTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.project=self.root/'project';self.project.mkdir();(self.project/'Model.sysml').write_text('package Synthetic {}')
        self.c=Controller(self.root/'state');self.jobs=Jobs(self.c)
        self.run=self.c.create({'project':str(self.project),'input_files':['Model.sysml'],'model_file':'Model.sysml','sireum':None,'sireum_sha256':None,'task_operation':'verify-only','repair_allowed_files':['Model.sysml'],'required_gates':['parse_type']})
        self.action={'kind':'verify_run','run_id':self.run['id']}
    def tearDown(self):self.c.close();self.tmp.cleanup()
    def approval(self):return self.jobs.prepare(self.action)
    def test_approval_only_no_work_and_defer_can_be_decided(self):
        req=self.approval();a=Approvals(self.c.store)
        a.decide(req['id'],req['subject_digest'],'DEFERRED','Reviewer')
        a.decide(req['id'],req['subject_digest'],'APPROVED','Reviewer')
        self.assertEqual(self.jobs.catalog()['items'],[])
        self.assertEqual(self.c.status(self.run['id'])['state'],'READY')
    def test_atomic_duplicate_requests_and_worker_claim(self):
        req=self.approval()
        one=self.jobs.approve_and_enqueue(req['id'],req['subject_digest'],'Reviewer',self.action,'request-123')
        two=self.jobs.approve_and_enqueue(req['id'],req['subject_digest'],'Reviewer',self.action,'request-123')
        three=self.jobs.approve_and_enqueue(req['id'],req['subject_digest'],'Reviewer',self.action,'request-456')
        self.assertEqual(one['job']['id'],two['job']['id']);self.assertEqual(two['job']['id'],three['job']['id'])
        result=self.jobs.run(one['job']['id'])
        self.assertEqual(result['state'],'COMPLETED');self.assertEqual(result['result']['validation_state'],'BLOCKED')
        self.assertFalse(result['result']['engineering_accepted'])
        events=self.c.store.events(self.run['id']);self.jobs.run(one['job']['id']);self.assertEqual(self.c.store.events(self.run['id']),events)
        again=self.jobs.approve_and_enqueue(req['id'],req['subject_digest'],'Reviewer',self.action,'request-123')
        self.assertEqual(again['job']['state'],'COMPLETED')
    def test_invalid_enqueue_rolls_back_approval(self):
        req=self.approval()
        with self.assertRaises(PolicyError):self.jobs.approve_and_enqueue(req['id'],req['subject_digest'],'Reviewer',self.action,'bad')
        self.assertEqual(Approvals(self.c.store).get(req['id'])['status'],'PENDING')
        self.assertEqual(self.jobs.catalog()['items'],[])
    def test_revocation_before_worker_blocks_execution(self):
        req=self.approval();job=self.jobs.approve_and_enqueue(req['id'],req['subject_digest'],'Reviewer',self.action,'revoked-123')['job']
        Approvals(self.c.store).decide(req['id'],req['subject_digest'],'REVOKED','Reviewer')
        self.assertEqual(self.jobs.run(job['id'])['state'],'BLOCKED');self.assertEqual(self.c.status(self.run['id'])['state'],'READY')
    def test_changed_source_and_expired_deadline_stop_queued_work(self):
        job=self.jobs.enqueue(self.action,'source-123');(self.project/'Model.sysml').write_text('user edit')
        self.assertEqual(self.jobs.run(job['id'])['state'],'BLOCKED')
        self.assertEqual((self.project/'Model.sysml').read_text(),'user edit')
    def test_unknown_usage_blocks_without_reset(self):
        self.c.store.db.execute('UPDATE runs SET usage_unknown=1 WHERE id=?',(self.run['id'],))
        with self.assertRaisesRegex(PolicyError,'unknown usage'):self.jobs.enqueue(self.action,'unknown-usage')
        self.assertEqual(self.c.store.get(self.run['id'])['usage_unknown'],1)
    def test_worker_crash_never_replayed(self):
        job=self.jobs.enqueue(self.action,'crash-123')
        self.c.store.db.execute("UPDATE work_jobs SET state='RUNNING',worker_pid=99999999,worker_identity='missing' WHERE id=?",(job['id'],))
        self.assertEqual(self.jobs.recover()['interrupted_jobs'],[job['id']])
        self.assertEqual(self.jobs.run(job['id'])['state'],'INTERRUPTED')
        self.assertEqual(self.c.status(self.run['id'])['state'],'READY')
    def test_idempotency_key_cannot_change_action(self):
        self.jobs.enqueue(self.action,'same-key-123')
        with self.assertRaises(PolicyError):self.jobs.enqueue({'kind':'verify_run','run_id':'0'*32},'same-key-123')
    def test_exact_repair_queue_preserves_original(self):
        import hashlib
        candidate=Repairs(self.c).stage(self.run['id'],'synthetic-diagnostic',{'Model.sysml':{'expected_sha256':hashlib.sha256(b'package Synthetic {}').hexdigest(),'text':'package Proposed {}'}})
        action={'kind':'validate_patch','candidate_id':candidate['id']};req=self.jobs.prepare(action)
        job=self.jobs.approve_and_enqueue(req['id'],req['subject_digest'],'Reviewer',action,'repair-123')['job']
        checked=self.jobs.run(job['id']);self.assertEqual(checked['state'],'COMPLETED');self.assertEqual(checked['result']['validation_state'],'BLOCKED')
        self.assertEqual((self.project/'Model.sysml').read_text(),'package Synthetic {}');self.assertEqual(self.c.status(self.run['id'])['deadline'],self.run['deadline'])
    def test_durable_cli_worker_and_same_state_status(self):
        job=self.jobs.enqueue(self.action,'process-123')
        env={**os.environ,'PYTHONPATH':str(Path(__file__).resolve().parents[1])}
        p=subprocess.run([sys.executable,'-m','inspecta_scp.jobs','--state-dir',str(self.c.store.root),job['id']],env=env,capture_output=True,text=True,timeout=30)
        self.assertEqual(p.returncode,0,p.stderr)
        result=json.loads(subprocess.check_output([sys.executable,'-m','inspecta_scp.cli','--state-dir',str(self.c.store.root),'--json','jobs','show',job['id']],env=env,text=True))
        self.assertEqual(result['state'],'COMPLETED');self.assertEqual(result['result']['validation_state'],'BLOCKED')
    def test_cancelled_job_cannot_start(self):
        job=self.jobs.enqueue(self.action,'cancel-123');self.jobs.cancel(job['id'])
        self.assertEqual(self.jobs.run(job['id'])['state'],'CANCELLED')
        self.assertEqual(self.c.status(self.run['id'])['state'],'READY')

    def test_retry_is_a_new_review_and_preserves_cancelled_job(self):
        job=self.jobs.enqueue(self.action,'cancel-for-retry');self.jobs.cancel(job['id'])
        request=self.jobs.prepare_retry(job['id'],'Cancellation reviewed; original inputs and limits still apply')
        self.assertEqual(request['status'],'PENDING')
        receipt=self.jobs.approve_and_enqueue(request['id'],request['subject_digest'],'Reviewer',self.action,'reviewed-retry')
        self.assertNotEqual(receipt['job']['id'],job['id'])
        self.assertEqual(self.jobs.get(job['id'])['state'],'CANCELLED')
        self.assertEqual(self.jobs.run(receipt['job']['id'])['state'],'COMPLETED')

    def test_two_dispatch_processes_execute_once(self):
        job=self.jobs.enqueue(self.action,'parallel-dispatch')
        env={**os.environ,'PYTHONPATH':str(Path(__file__).resolve().parents[1])}
        command=[sys.executable,'-m','inspecta_scp.jobs','--state-dir',str(self.c.store.root),job['id']]
        workers=[subprocess.Popen(command,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(2)]
        for worker in workers:
            _,err=worker.communicate(timeout=30);self.assertEqual(worker.returncode,0,err)
        self.assertEqual(self.jobs.get(job['id'])['state'],'COMPLETED')
        self.assertEqual(len([e for e in self.c.store.events(self.run['id']) if e['kind']=='state' and e['payload'].get('to')=='CHECKING']),1)

    def test_pause_resume_gets_one_new_execution_generation_without_new_budget(self):
        from inspecta_scp.api import Application
        app=Application(self.c.store.root,[],[])
        route='/api/runs/'+self.run['id']+'/execute'
        with patch('inspecta_scp.jobs.launch'):
            first=app.call('POST',route,{})['job']
        def pause_during_check(run_id):
            self.c.store.change(run_id,{'READY'},'CHECKING')
            self.c.control(run_id,'pause')
            self.c.store.finish(run_id,{'task_status':'CHECKED','gates':[]})
            return self.c.status(run_id)
        with patch.object(self.c,'execute',side_effect=pause_during_check):
            stopped=self.jobs.run(first['id'])
        self.assertEqual(stopped['result']['validation_state'],'PAUSED')
        with patch('inspecta_scp.jobs.launch'):
            self.assertEqual(app.call('POST',route,{})['job_id'],first['id'])
        resumed=self.c.control(self.run['id'],'resume')
        self.assertEqual(resumed['deadline'],self.run['deadline'])
        with patch('inspecta_scp.jobs.launch'):
            second=app.call('POST',route,{})['job']
            duplicate=app.call('POST',route,{})['job']
        self.assertNotEqual(second['id'],first['id']);self.assertEqual(second['id'],duplicate['id'])
        self.assertEqual(self.jobs.run(second['id'])['state'],'COMPLETED')
        self.assertEqual(len([e for e in self.c.store.events(self.run['id']) if e['kind']=='state' and e['payload'].get('to')=='CHECKING']),2)
        self.assertEqual(self.c.status(self.run['id'])['used_tokens'],0)

    def model_repair_fixture(self):
        # Artificial review/task metadata only. Real generation is never invoked.
        from inspecta_scp.config import digest
        from inspecta_scp.campaign import Campaign
        task=self.c.store.record('development_task',{'baseline_run_id':self.run['id'],'predecessor_task_id':None,'target_file':'Model.sysml','requirements':'Synthetic offline test','candidate_ids':[]})
        request=Approvals(self.c.store).request('approve_development_task',{'task_id':task['id'],'task_digest':digest(task)})
        Approvals(self.c.store).decide(request['id'],request['subject_digest'],'APPROVED','Synthetic fixture')
        previous=self.c.store.record('development_result',{'task_id':task['id'],'status':'NOT_VALIDATED','generated_run_id':self.run['id']})
        campaign=Campaign(self.c.store).authorize(2000000,300,'Synthetic offline test authorization; paid adapter is mocked')
        review={'fingerprint':'synthetic-review','rows':[{'obligations':[{'target':'parse_type'}]}], 'scope':{'result_id':previous['id'],'task_id':task['id']}}
        action={'kind':'development_repair','review_id':'synthetic-review','target':'parse_type','campaign_id':campaign['id']}
        return review,action

    def test_paid_action_only_after_explicit_approval_and_no_automatic_replay(self):
        review,action=self.model_repair_fixture()
        outcome={'result':{'id':'synthetic-result','status':'BLOCKED'},'review':None,'next_action':'Inspect synthetic result'}
        with patch('inspecta_scp.evidence_review.EvidenceReview.inspect',return_value=review), patch('inspecta_scp.evidence_review.EvidenceReview.repair',return_value=outcome) as adapter:
            request=self.jobs.prepare(action);self.assertEqual(adapter.call_count,0)
            with self.assertRaises(PolicyError):self.jobs.enqueue(action,'no-paid-dispatch')
            receipt=self.jobs.approve_and_enqueue(request['id'],request['subject_digest'],'Reviewer',action,'one-paid-proposal')
            self.assertEqual(adapter.call_count,0)
            result=self.jobs.run(receipt['job']['id']);self.jobs.run(receipt['job']['id'])
            self.assertEqual(adapter.call_count,1);self.assertEqual(result['result']['validation_state'],'BLOCKED')
            self.assertFalse(result['result']['automatic_acceptance'])

    def test_unknown_campaign_usage_blocks_queued_model_before_adapter(self):
        review,action=self.model_repair_fixture()
        with patch('inspecta_scp.evidence_review.EvidenceReview.inspect',return_value=review), patch('inspecta_scp.evidence_review.EvidenceReview.repair') as adapter:
            request=self.jobs.prepare(action)
            receipt=self.jobs.approve_and_enqueue(request['id'],request['subject_digest'],'Reviewer',action,'uncertain-proposal')
            self.c.store.db.execute('UPDATE campaigns SET usage_unknown=1 WHERE id=?',(action['campaign_id'],))
            result=self.jobs.run(receipt['job']['id'])
            self.assertEqual(result['state'],'BLOCKED');self.assertEqual(adapter.call_count,0)

    def test_model_reservation_headroom_is_checked_before_request(self):
        review,action=self.model_repair_fixture()
        self.c.store.db.execute('UPDATE campaigns SET used_tokens=1950000 WHERE id=?',(action['campaign_id'],))
        with patch('inspecta_scp.evidence_review.EvidenceReview.inspect',return_value=review), self.assertRaisesRegex(PolicyError,'limit exhausted'):
            self.jobs.prepare(action)
        self.assertEqual(self.jobs.catalog()['items'],[])

if __name__=='__main__':unittest.main()
