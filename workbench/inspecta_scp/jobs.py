"""Durable, explicit continuations. A decision alone never dispatches work.

Workers run independently of the HTTP/browser lifetime. Unknown/interrupted work
is never automatically replayed. Existing controllers retain their own approval,
deadline, source, sandbox and attempt checks.
"""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import uuid

from .approvals import Approvals
from .config import PolicyError, canonical, digest
from .storage import safe_child, sha_file


def process_identity(pid):
    try:
        data = Path('/proc/' + str(pid) + '/stat').read_text().rsplit(')', 1)[1].split()
        return data[19] if data[0] != 'Z' else None
    except (OSError, IndexError):
        return None


class Jobs:
    def __init__(self, controller):
        self.controller = controller
        self.store = controller.store
        self.approvals = Approvals(self.store)
        self.store.db.execute('''
          CREATE TABLE IF NOT EXISTS work_jobs (
            id TEXT PRIMARY KEY, operation_key TEXT UNIQUE NOT NULL,
            spec TEXT NOT NULL, approval_id TEXT, state TEXT NOT NULL,
            created REAL NOT NULL, updated REAL NOT NULL, label TEXT NOT NULL,
            worker_pid INTEGER, worker_identity TEXT, heartbeat REAL,
            result TEXT, reason TEXT)''')
        self.store.db.execute('''CREATE TABLE IF NOT EXISTS work_job_requests (
            request_key TEXT PRIMARY KEY, request_digest TEXT NOT NULL,
            job_id TEXT NOT NULL)
        ''')

    def get(self, job_id):
        row = self.store.db.execute('SELECT * FROM work_jobs WHERE id=?', (job_id,)).fetchone()
        if row is None:
            raise PolicyError('Unknown continuation job')
        value = dict(row)
        value['spec'] = json.loads(value['spec'])
        value['result'] = json.loads(value['result']) if value['result'] else None
        value['status'] = value['state']
        value['elapsed_seconds'] = max(0, (time.time() if value['state'] == 'RUNNING' else value['updated']) - value['created'])
        value['automatic_retry'] = False
        return value

    def catalog(self, limit=20):
        if type(limit) is not int or not 1 <= limit <= 50:
            raise PolicyError('Job page limit must be 1–50')
        rows = self.store.db.execute('SELECT id FROM work_jobs ORDER BY created DESC LIMIT ?', (limit,)).fetchall()
        return {'items': [self.get(r[0]) for r in rows], 'continuation_policy': 'MANUAL',
                'notice': 'Completed means the job finished; inspect its validation outcome separately. Interrupted work needs reconciliation, never automatic replay.'}

    def execution_key(self, run_id):
        # READY entry is stable throughout one execution and its HTTP retries.
        # An explicit Resume creates a new READY entry, without renewing limits.
        ready = [e['id'] for e in self.store.events(run_id) if e['kind'] == 'state' and e['payload'].get('to') == 'READY']
        if not ready:
            raise PolicyError('Run has no prepared execution generation')
        return 'execute:' + run_id + ':' + str(ready[-1])

    def _run_binding(self, run_id, repair=False):
        run = self.controller.status(run_id)
        allowed = {'READY', 'PAUSED', 'CHECKED', 'FAILED', 'BLOCKED'} if repair else {'READY'}
        if run['state'] not in allowed:
            raise PolicyError('Run is ' + run['state'] + '; ' + ('pause active work first' if repair else 'explicitly resume a paused run before requesting checks'))
        if run['remaining_seconds'] <= 0:
            raise PolicyError('Run deadline exhausted; continuation cannot renew it')
        if run.get('source_changed') or not run.get('policy_current', True):
            raise PolicyError('Run source or policy changed; prepare fresh evidence')
        if run['usage_unknown'] or run['reserved_tokens']:
            raise PolicyError('Reconcile unknown usage or in-flight reservations first')
        self.controller._validate_policies(run['config'])
        if run['config']['resolved_operation'] != 'verify-only':
            raise PolicyError('This continuation supports deterministic verification only')
        manifest = safe_child(self.store.root, 'runs/' + run_id + '/input-workspace-manifest.json')
        return {'run_id': run_id, 'config_hash': run['config_hash'], 'deadline': run['deadline'],
                'manifest_sha256': sha_file(manifest), 'execution_generation': self.execution_key(run_id)}

    def describe(self, action):
        if not isinstance(action, dict):
            raise PolicyError('A typed next action is required')
        kind = action.get('kind')
        if kind == 'verify_run' and set(action) == {'kind', 'run_id'}:
            binding = self._run_binding(action['run_id'])
            label = 'Run configured verification checks'
        elif kind == 'validate_patch' and set(action) == {'kind', 'candidate_id'}:
            candidate = self.store.read_record('repair_candidate', action['candidate_id'])
            binding = {**self._run_binding(candidate['run_id'], repair=True), 'candidate_digest': digest(candidate)}
            label = 'Check exact repair in an isolated candidate'
        elif kind == 'refresh_evidence' and set(action) == {'kind', 'review_id'}:
            from .evidence_review import EvidenceReview
            review = EvidenceReview(self.controller).inspect(action['review_id'])
            binding = {'review_id': action['review_id'], 'evidence_fingerprint': review['evidence_fingerprint']}
            label = 'Refresh scope assessment (no proof or model run)'
        elif kind == 'development_repair' and set(action) == {'kind', 'review_id', 'target', 'campaign_id'}:
            from .evidence_review import EvidenceReview
            from .campaign import Campaign
            from .validation_repair import ValidationRepair
            review = EvidenceReview(self.controller).inspect(action['review_id'])
            if not any(t['target'] == action['target'] for row in review['rows'] for t in row['obligations']):
                raise PolicyError('Unknown review target')
            previous = self.store.read_record('development_result', review['scope']['result_id'])
            if previous['status'] != 'NOT_VALIDATED':
                raise PolicyError('This result needs a task-specific revised proposal; only a failed, metered generation can enter diagnostic repair. Interrupted model work requires reconciliation.')
            run = self.controller.status(previous['generated_run_id'])
            if not run.get('evidence_current_for_source') or not run.get('policy_current'):
                raise PolicyError('Repair diagnostics are stale')
            task = self.store.read_record('development_task', previous['task_id'])
            requests = [r for r in self.store.records('approval') if r['action'] == 'approve_development_task' and r['subject'].get('task_id') == task['id']]
            if len(requests) != 1 or requests[0]['subject'].get('task_digest') != digest(task):
                raise PolicyError('Exact development task review required')
            self.approvals.require(requests[0]['id'], 'approve_development_task', requests[0]['subject'])
            attempts = ValidationRepair(self.controller).state(task['id'])
            if attempts['human_guidance_required']:
                raise PolicyError('Repair checkpoint reached; record human guidance before requesting another attempt')
            if attempts['run_limit_reached']:
                raise PolicyError('Run repair allowance exhausted; a new request cannot reset it')
            campaign = Campaign(self.store).status(action['campaign_id'])
            if campaign['control_state'] != 'ACTIVE' or campaign['usage_unknown'] or campaign['reserved_tokens']:
                raise PolicyError('Campaign paused, uncertain or in flight; reconcile before requesting model work')
            required = 100000 + ((campaign.get('failure_policy') or {}).get('debit_per_failure', 0))
            if campaign['remaining_seconds'] < 150 or campaign['remaining_tokens'] < required or (campaign['continuation_remaining_tokens'] is not None and campaign['continuation_remaining_tokens'] < required):
                raise PolicyError('Campaign time or token limit exhausted; a continuation cannot extend it')
            binding = {'run_id': run['id'], 'config_hash': run['config_hash'], 'review_fingerprint': review['fingerprint'],
                'task_digest': digest(task), 'task_approval_id': requests[0]['id'], 'repair_state_digest': digest(attempts),
                'campaign_id': action['campaign_id'], 'campaign_ledger': {k: campaign[k] for k in (
                    'deadline', 'token_ceiling', 'authorized_wall_seconds', 'used_tokens', 'estimated_debit_tokens',
                    'remaining_tokens', 'continuation_remaining_tokens')}}
            label = 'Run one whole-task AI repair and configured checks in a new candidate'
        else:
            raise PolicyError('Unsupported continuation; use the reviewed task-specific workflow. No arbitrary command or model session may be dispatched.')
        return {'action': action, 'bindings': binding, 'label': label, 'paid_model_calls': int(kind == 'development_repair'),
                'budget_reset': False, 'automatic_retry': False}

    def prepare(self, action):
        spec = self.describe(action)
        return self.approvals.request('execute_continuation', {'continuation': spec})

    def prepare_retry(self, job_id, reason):
        old = self.get(job_id)
        if old['state'] not in {'BLOCKED', 'CANCELLED', 'INTERRUPTED'} and not (old['state'] == 'COMPLETED' and (old['result'] or {}).get('validation_state') == 'PAUSED'):
            raise PolicyError('Only a stopped or blocked job can have a reviewed retry')
        if not isinstance(reason, str) or not reason.strip():
            raise PolicyError('Explain what was reconciled or corrected before retrying')
        if old['state'] == 'INTERRUPTED' and old['worker_identity'] and process_identity(old['worker_pid']) == old['worker_identity']:
            raise PolicyError('Original worker is still alive; do not duplicate it')
        spec = self.describe(old['spec']['action'])
        return self.approvals.request('execute_continuation', {'continuation': spec,
            'retry_of': job_id, 'reason': reason.strip()})

    def continuation(self, approval_id):
        request = self.approvals.get(approval_id)
        if request['status'] not in {'PENDING', 'DEFERRED', 'APPROVED'}:
            return {'available': False, 'reason': 'Decision is ' + request['status'] + '; prepare a new revision'}
        action = None
        if request['action'] == 'execute_continuation':
            action = request['subject']['continuation']['action']
        elif request['action'] == 'accept_evidence_scope':
            action = {'kind': 'refresh_evidence', 'review_id': request['subject']['review_id']}
        elif request['action'] == 'approve_evidence_exclusion':
            exclusion = self.store.read_record('evidence_exclusion', request['subject']['exclusion_id'])
            action = {'kind': 'refresh_evidence', 'review_id': exclusion['review_id']}
        if action is None:
            return {'available': False, 'reason': 'Save this decision, then prepare the next task in its workflow. This approval has no bound executable continuation.'}
        try:
            spec = self.describe(action)
            if request['action'] == 'execute_continuation' and spec != request['subject']['continuation']:
                raise PolicyError('Continuation inputs changed; prepare a new request')
            preview = None
            if action['kind'] == 'validate_patch':
                from .repairs import Repairs
                preview = Repairs(self.controller).diff(action['candidate_id'])
            elif action['kind'] == 'verify_run':
                config = self.controller.status(action['run_id'])['config']
                preview = {'project': config['project'], 'input_files': config['input_files'],
                    'required_gates': config['required_gates'], 'budget': config['budget']}
            elif action['kind'] == 'development_repair':
                from .evidence_review import EvidenceReview
                review = EvidenceReview(self.controller).inspect(action['review_id'])
                task = self.store.read_record('development_task', review['scope']['task_id'])
                preview = {'target_file': task['target_file'], 'requirements': task['requirements'],
                    'candidate_ids': task['candidate_ids'], 'scope': 'One isolated whole-task generation followed by configured checks; generated changes require a fresh results review.'}
            return {'available': True, 'reason': None, **spec, 'preview': preview}
        except (PolicyError, OSError) as exc:
            return {'available': False, 'reason': str(exc), 'action': action}

    def _put(self, spec, approval_id, request_key):
        if not isinstance(request_key, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{8,160}', request_key):
            raise PolicyError('Supply a stable idempotency key (8–160 safe characters)')
        operation_key = digest({'spec': spec, 'approval_id': approval_id})
        prior = self.store.db.execute('SELECT * FROM work_job_requests WHERE request_key=?', (request_key,)).fetchone()
        if prior:
            if prior['request_digest'] != operation_key:
                raise PolicyError('Idempotency key was used for a different action')
            return self.get(prior['job_id'])
        job = self.store.db.execute('SELECT id FROM work_jobs WHERE operation_key=?', (operation_key,)).fetchone()
        job_id = job[0] if job else uuid.uuid4().hex
        if job is None:
            now = time.time()
            self.store.db.execute('INSERT INTO work_jobs(id,operation_key,spec,approval_id,state,created,updated,label) VALUES(?,?,?,?,?,?,?,?)',
                (job_id, operation_key, canonical(spec), approval_id, 'QUEUED', now, now, spec['label']))
            self.store.event('job:' + job_id, 'queued', {'approval_id': approval_id, 'spec': spec})
        self.store.db.execute('INSERT INTO work_job_requests VALUES(?,?,?)', (request_key, operation_key, job_id))
        return self.get(job_id)

    def enqueue(self, action, request_key):
        # Direct dispatch is limited to the existing explicit Execute command.
        # Repairs require a review of the exact candidate first.
        if not isinstance(action, dict) or action.get('kind') != 'verify_run':
            raise PolicyError('Prepare and approve this continuation before dispatch')
        self.store.db.execute('BEGIN IMMEDIATE')
        try:
            prior = self.store.db.execute('SELECT job_id FROM work_job_requests WHERE request_key=?', (request_key,)).fetchone()
            if prior:
                job = self.get(prior[0])
                if job['spec']['action'] != action or job['approval_id']:
                    raise PolicyError('Idempotency key was used for a different action')
            else:
                job = self._put(self.describe(action), None, request_key)
            self.store.db.execute('COMMIT')
            return job
        except BaseException:
            self.store.db.execute('ROLLBACK')
            raise

    def approve_and_enqueue(self, approval_id, expected_digest, reviewer, action, request_key):
        self.store.db.execute('BEGIN IMMEDIATE')
        try:
            request = self.approvals.get(approval_id)
            if request['subject_digest'] != expected_digest:
                raise PolicyError('Approval subject changed')
            prior = self.store.db.execute('SELECT job_id FROM work_job_requests WHERE request_key=?', (request_key,)).fetchone()
            if prior:
                job = self.get(prior[0])
                if job['approval_id'] != approval_id or job['spec']['action'] != action:
                    raise PolicyError('Idempotency key was used for a different action')
                if request['status'] != 'APPROVED':
                    raise PolicyError('Approval is no longer current')
            else:
                proposal = self.continuation(approval_id)
                if not proposal['available'] or proposal['action'] != action:
                    raise PolicyError(proposal.get('reason') or 'Next action does not match this decision')
                if request['status'] != 'APPROVED':
                    request = self.approvals.decide(approval_id, expected_digest, 'APPROVED', reviewer, controller=self.controller)
                # Rebind after approval; the new decision may change the scoped result.
                job = self._put(self.describe(action), approval_id, request_key)
            self.store.db.execute('COMMIT')
            return {'approval': request, 'job': job}
        except BaseException:
            self.store.db.execute('ROLLBACK')
            raise

    def cancel(self, job_id):
        changed = self.store.db.execute("UPDATE work_jobs SET state='CANCELLED',updated=?,reason=? WHERE id=? AND state='QUEUED'",
            (time.time(), 'Cancelled before execution', job_id)).rowcount
        if not changed:
            raise PolicyError('Only queued jobs can be cancelled here; use run pause/stop for active checks')
        self.store.event('job:' + job_id, 'cancelled', {})
        return self.get(job_id)

    def recover(self):
        recovered = []
        rows = self.store.db.execute("SELECT id,worker_pid,worker_identity FROM work_jobs WHERE state='RUNNING'").fetchall()
        for row in rows:
            if process_identity(row['worker_pid']) != row['worker_identity'] or not row['worker_identity']:
                reason = 'Worker exited before recording completion. Reconcile run state and any usage; this job will not replay automatically.'
                changed = self.store.db.execute("UPDATE work_jobs SET state='INTERRUPTED',reason=?,updated=? WHERE id=? AND state='RUNNING' AND worker_pid=?",
                    (reason, time.time(), row['id'], row['worker_pid'])).rowcount
                if changed:
                    recovered.append(row['id'])
                    self.store.event('job:' + row['id'], 'interrupted', {'reason': reason})
        return {'interrupted_jobs': recovered, 'restarted_jobs': []}

    def run(self, job_id):
        locks = safe_child(self.store.root, 'job-locks')
        locks.mkdir(exist_ok=True)
        job = self.get(job_id)
        resource = job['spec']['bindings'].get('run_id', job['spec']['bindings'].get('review_id', job_id))
        with safe_child(locks, digest(resource) + '.lock').open('a') as lock:
            changed = self.store.db.execute("UPDATE work_jobs SET state='RUNNING',worker_pid=?,worker_identity=?,heartbeat=?,updated=? WHERE id=? AND state='QUEUED'",
                (os.getpid(), process_identity(os.getpid()), time.time(), time.time(), job_id)).rowcount
            if not changed:
                return self.get(job_id)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self.store.db.execute("UPDATE work_jobs SET state='BLOCKED',reason=?,updated=? WHERE id=? AND state='RUNNING' AND worker_pid=?",
                    ('Another worker owns this run; review after it completes', time.time(), job_id, os.getpid()))
                return self.get(job_id)
            stop = threading.Event()
            def heartbeat():
                from .controller import Controller
                c = Controller(self.store.root)
                try:
                    while not stop.wait(10):
                        c.store.db.execute("UPDATE work_jobs SET heartbeat=? WHERE id=? AND state='RUNNING' AND worker_pid=?", (time.time(), job_id, os.getpid()))
                finally:
                    c.close()
            beat = threading.Thread(target=heartbeat, daemon=True)
            beat.start()
            state, reason, result = 'COMPLETED', None, None
            try:
                job = self.get(job_id)
                if job['approval_id']:
                    request = self.approvals.get(job['approval_id'])
                    self.approvals.require(request['id'], request['action'], request['subject'])
                    if request['action'] in {'approve_evidence_exclusion', 'accept_evidence_scope'}:
                        from .evidence_review import EvidenceReview
                        EvidenceReview(self.controller).validate(request['action'], request['subject'])
                if self.describe(job['spec']['action']) != job['spec']:
                    raise PolicyError('Inputs or limits changed since the queued request; review a new continuation')
                action = job['spec']['action']
                if action['kind'] == 'verify_run':
                    outcome = self.controller.execute(action['run_id'])
                    result = {'run_id': outcome['id'], 'validation_state': outcome['state'], 'engineering_accepted': (outcome.get('result') or {}).get('engineering_accepted', False)}
                elif action['kind'] == 'validate_patch':
                    from .repairs import Repairs
                    outcome = Repairs(self.controller).validate(action['candidate_id'])
                    result = {'candidate_id': action['candidate_id'], 'validation_id': outcome['id'], 'validation_state': outcome['status'], 'source_files_modified': 0}
                elif action['kind'] == 'development_repair':
                    from .evidence_review import EvidenceReview
                    outcome = EvidenceReview(self.controller).repair(action['review_id'], action['target'], action['campaign_id'])
                    result = {'development_result_id': outcome['result']['id'],
                        'validation_state': outcome['result'].get('status'),
                        'review_id': (outcome.get('review') or {}).get('id'),
                        'next_action': outcome['next_action'], 'automatic_acceptance': False}
                else:
                    from .evidence_review import EvidenceReview
                    outcome = EvidenceReview(self.controller).inspect(action['review_id'])
                    result = {'review_id': action['review_id'], 'review_status': outcome['status'], 'fingerprint': outcome['fingerprint'], 'blockers': outcome['blockers'], 'proofs_executed': 0}
            except (PolicyError, OSError, ValueError, KeyError) as exc:
                state, reason = 'BLOCKED', str(exc)
            finally:
                stop.set()
                beat.join(timeout=2)
            self.store.db.execute("UPDATE work_jobs SET state=?,reason=?,result=?,updated=?,heartbeat=? WHERE id=? AND state='RUNNING' AND worker_pid=?",
                (state, reason, canonical(result) if result is not None else None, time.time(), time.time(), job_id, os.getpid()))
            self.store.event('job:' + job_id, state.lower(), {'reason': reason, 'result': result})
            return self.get(job_id)


def launch(state_dir, job_id):
    """The durable row is committed before dispatch. A failed spawn stays queued."""
    env = dict(os.environ)
    env['PYTHONPATH'] = str(Path(__file__).resolve().parents[1])
    process = subprocess.Popen([sys.executable, '-m', 'inspecta_scp.jobs', '--state-dir', str(state_dir), job_id],
        env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True, close_fds=True)
    # Reap the child when the server survives; child work does not depend on this thread.
    threading.Thread(target=process.wait, daemon=True).start()
    return process.pid


if __name__ == '__main__':
    import argparse
    from .controller import Controller
    p = argparse.ArgumentParser()
    p.add_argument('--state-dir', required=True)
    p.add_argument('job_id')
    args = p.parse_args()
    c = Controller(args.state_dir)
    try:
        Jobs(c).run(args.job_id)
    finally:
        c.close()
