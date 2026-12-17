"""Synthetic controller evidence and ephemeral crypto only; no engineering tools."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, NoEncryption
from securesystemslib.signer import CryptoSigner
from securesystemslib.exceptions import VerificationError
from inspecta_scp.approvals import Approvals
from inspecta_scp.config import PolicyError, digest
from inspecta_scp.controller import Controller
from inspecta_scp.evidence_review import EvidenceReview, FORMAL
from inspecta_scp.knowledge import Knowledge
from inspecta_scp.qualification import Qualification
from inspecta_scp.qualification_verify import assess, assess_pair, verify_qualification, verify_qualification_files
from inspecta_scp.sources import Sources
from inspecta_scp.learning_plan import LearningPlan


class QualificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.c = Controller(self.root / 'state')
        self.q = Qualification(self.c)
        self.review = EvidenceReview(self.c)
        raw = json.loads((Path(__file__).parent / 'fixtures/synthetic-rule.json').read_text())
        raw['validation_gate_ids'] = ['parse_type', 'architecture_capture', FORMAL]
        self.rule = self.c.store.record('candidate_rule', {'record': raw, 'status': 'SYNTHETIC_TEST_ONLY'})
        self.generated = self.make_run('generated', partial=True)
        self.reference = self.make_run('reference')
        self.task = self.c.store.record('development_task', {'target_file': 'Synthetic.sysml',
            'candidate_ids': [self.rule['id']], 'requirements': 'Synthetic reviewed contract obligation.'})
        self.task_approval = Approvals(self.c.store).request('approve_development_task', {'task_id': self.task['id'], 'task_digest': digest(self.task)})
        self.decide(self.task_approval)
        comparison = self.c.store.record('development_golden_comparison', {'lexical': None, 'scope': 'Synthetic fixture'})
        self.result = self.c.store.record('development_result', {'task_id': self.task['id'],
            'generated_run_id': self.generated['id'], 'reference_run_id': self.reference['id'],
            'comparison_id': comparison['id'], 'status': 'SYNTHETIC_NOT_ENGINEERING_EVIDENCE'})
        initial = self.review.propose(self.result['id'])
        self.r = self.review.set_semantic_policy(initial['id'], .1, 'Synthetic reviewer')
        self.key = Ed25519PrivateKey.generate()
        self.key_path = self.root / 'private.pem'
        self.key_path.write_bytes(self.key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
        self.key_path.chmod(0o600)
        signer = CryptoSigner(self.key)
        self.trust = {'keys': {signer.public_key.keyid: signer.public_key.to_dict()}, 'threshold': 1}
        self.trust_path = self.root / 'trust.json'
        self.trust_path.write_text(json.dumps(self.trust))
        self.policy_path = self.root / 'policy.json'
        self.bundle = self.root / 'bundle'

    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()

    def make_run(self, name, partial=False, target='Synthetic.sysml'):
        project = self.root / name
        project.mkdir()
        (project / target).write_text('package Synthetic {} // Synthetic test fixture ' + name + '\n')
        run = self.c.create({'project': str(project), 'input_files': [target],
            'model_file': target, 'task_operation': 'verify-only', 'sireum': None,
            'required_gates': ['parse_type', 'architecture_capture', FORMAL]})
        manifest = json.loads((self.c.store.root / 'runs' / run['id'] / 'input-workspace-manifest.json').read_text())
        evidence = {'config_sha256': run['config_hash'], 'input_manifest_sha256': digest(manifest),
                    'scope': 'Synthetic bound observation, no tool executed'}
        air = {'models': {'instance': {'type': 'Aadl', 'components': [{'identifier': {'name': ['Root']},
                'category': {'value': 'System'}, 'properties': [], 'features': [], 'connections': [], 'subComponents': []}],
                'contract': {'type': 'GclGuarantee', 'exp': {'op': '<', 'value': 90}}}}}
        snap = self.c.store.record('architecture_snapshot', {'run_id': run['id'], 'config_hash': run['config_hash'],
            'tool_identity': {'synthetic': True}, 'normalization': 'synthetic-v1', 'normalized': self.c.store.object(air)})
        formal = {**evidence, 'mapped_obligations': [
            {'id': 'a', 'requirement': 'REQ-A', 'contract': 'A', 'status': 'PASS'},
            {'id': 'b', 'requirement': 'REQ-B', 'contract': 'B', 'status': 'FAIL' if partial else 'PASS'}]}
        self.c.store.change(run['id'], {'READY'}, 'CHECKING')
        self.c.store.finish(run['id'], {'task_status': 'CHECKED', 'engineering_accepted': False, 'gates': [
            {'gate': 'parse_type', 'status': 'PASS', 'evidence': self.c.store.object(evidence)},
            {'gate': 'architecture_capture', 'status': 'PASS', 'snapshot_id': snap['id'], 'evidence': self.c.store.object(evidence)},
            {'gate': FORMAL, 'status': 'FAIL' if partial else 'PASS', 'evidence': self.c.store.object(formal)}]})
        return self.c.status(run['id'])

    def decide(self, a, decision='APPROVED'):
        return Approvals(self.c.store).decide(a['id'], a['subject_digest'], decision, 'Synthetic human', controller=self.c)

    def accept(self):
        exclusion = self.review.exclude(self.r['id'], FORMAL + ':b', 'GOLDEN_COVERAGE',
            'Synthetic reference omission; preserve the failed observation', 'Recheck on reference revision')
        self.exclusion_approval = exclusion['approval']
        self.decide(exclusion['approval'])
        self.acceptance = self.review.accept(self.r['id'])
        self.decide(self.acceptance)
        self.qualification = self.q.prepare(self.r['id'])
        self.assertTrue(self.qualification['qualified'], self.qualification['blockers'])
        return self.qualification

    def sign(self, accepted=True):
        q = self.accept() if accepted else self.q.prepare(self.r['id'])
        policy = self.q.policy(q['id'])
        self.policy_path.write_text(json.dumps(policy))
        self.q.create(q['id'], self.key_path, policy, self.bundle)
        return q, policy

    def test_preparing_does_not_accept_or_erase_failure(self):
        q = self.q.prepare(self.r['id'])
        self.assertFalse(q['qualified'])
        self.assertEqual(q['attestation_status'], 'NOT_CREATED')
        self.assertIn('Exact human qualification approval required', q['blockers'])
        self.assertEqual(q['assessment']['checks'][FORMAL]['status'], 'FAIL')

    def test_scoped_crypto_verifies_independently_and_keeps_separate_statuses(self):
        q, policy = self.sign()
        checked = verify_qualification_files(self.bundle, self.policy_path, self.trust_path)
        self.assertTrue(checked['qualified'])
        self.assertEqual(checked['coverage']['excluded'], 1)
        self.assertEqual(checked['checks'][FORMAL]['status'], 'FAIL')
        self.assertEqual(checked['transfer'], 'NOT_ESTABLISHED')
        self.assertFalse(self.q.inspect(q['id'])['publication_eligible'])
        self.q.verify_and_record(q['id'], self.bundle, self.policy_path, self.trust_path)
        self.assertTrue(self.q.inspect(q['id'])['publication_eligible'])
        # The actual standalone process has no controller state argument.
        result = subprocess.run([sys.executable, '-m', 'inspecta_scp.qualification_verify', '--bundle', str(self.bundle),
            '--policy', str(self.policy_path), '--trust', str(self.trust_path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)['qualified'])

    def test_incomplete_can_be_signed_but_never_claimed_qualified(self):
        q, policy = self.sign(False)
        self.assertEqual(policy['scope'], 'qualification_record')
        checked = verify_qualification(self.bundle, policy, self.trust)
        self.assertEqual(checked['status'], 'INCOMPLETE')
        self.assertFalse(checked['qualified'])
        changed = {**policy, 'scope': 'scoped_qualification'}
        with self.assertRaises(PolicyError):
            verify_qualification(self.bundle, changed, self.trust)

    def test_tamper_extra_file_wrong_trust_and_policy_rejected(self):
        q, policy = self.sign()
        with self.assertRaises(PolicyError):
            verify_qualification(self.bundle, {**policy, 'candidate_ids': []}, self.trust)
        with self.assertRaises(VerificationError):
            other = CryptoSigner.generate_ed25519()
            verify_qualification(self.bundle, policy, {'keys': {other.public_key.keyid: other.public_key.to_dict()}, 'threshold': 1})
        for threshold in [0, -1, 2, True]:
            with self.assertRaises(PolicyError):
                verify_qualification(self.bundle, policy, {**self.trust, 'threshold': threshold})
        extra = self.bundle / 'unlisted'
        extra.write_text('tamper')
        with self.assertRaises(PolicyError):
            verify_qualification(self.bundle, policy, self.trust)
        extra.unlink()
        (self.bundle / 'qualification.json').write_text('{}')
        with self.assertRaises(PolicyError):
            verify_qualification(self.bundle, policy, self.trust)

    def test_bundle_cannot_choose_its_own_policy(self):
        _, policy = self.sign()
        path = self.bundle / 'policy.json'
        path.write_text(json.dumps(policy))
        with self.assertRaisesRegex(PolicyError, 'outside'):
            verify_qualification_files(self.bundle, path, self.trust_path)

    def test_revocation_invalidates_current_qualification_and_publication(self):
        q, policy = self.sign()
        self.q.verify_and_record(q['id'], self.bundle, self.policy_path, self.trust_path)
        self.decide(self.exclusion_approval, 'REVOKED')
        checked = self.q.inspect(q['id'])
        self.assertFalse(checked['current'])
        self.assertFalse(checked['publication_eligible'])
        with self.assertRaises(PolicyError):
            self.q.policy(q['id'])
        # Historical offline verification is explicitly relative to its old
        # externally supplied approval policy, not an online revocation oracle.
        self.assertTrue(verify_qualification(self.bundle, policy, self.trust)['qualified'])

    def test_changed_source_invalidates_bundle_and_receipt(self):
        q, policy = self.sign()
        self.q.verify_and_record(q['id'], self.bundle, self.policy_path, self.trust_path)
        (self.root / 'generated' / 'Synthetic.sysml').write_text('changed')
        with self.assertRaises(PolicyError):
            verify_qualification(self.bundle, policy, self.trust)
        self.assertFalse(self.q.inspect(q['id'])['publication_eligible'])

    def test_independent_adapter_rejects_missing_proof_and_changed_witness(self):
        q = self.accept()
        snapshot = copy.deepcopy(q['snapshot'])
        generated = next(r for r in snapshot['runs'] if r['id'] == self.generated['id'])
        formal = next(g for g in generated['result']['gates'] if g['gate'] == FORMAL)
        formal.pop('evidence')
        with self.assertRaisesRegex(PolicyError, 'Approved check evidence'):
            assess(snapshot)
        snapshot = copy.deepcopy(q['snapshot'])
        entry = next(e for e in snapshot['records'] if e['kind'] == 'development_graph_assessment')
        entry['value']['graph']['mapping'] = {}
        with self.assertRaisesRegex(PolicyError, 'immutable'):
            assess(snapshot)

    def test_approval_fingerprint_and_task_revocation_cannot_be_bypassed(self):
        q = self.accept()
        snapshot = copy.deepcopy(q['snapshot'])
        snapshot['review_observation']['fingerprint'] = 'f' * 64
        with self.assertRaisesRegex(PolicyError, 'another review snapshot'):
            assess(snapshot)
        self.decide(self.task_approval, 'REVOKED')
        renewed = self.q.prepare(self.r['id'])
        self.assertFalse(renewed['qualified'])
        self.assertIn('Exact current development-task approval required', renewed['blockers'])

    def test_arbitrary_accepted_model_does_not_establish_rule_application(self):
        q = self.accept()
        result = assess_pair('transfer', [q['snapshot'], q['snapshot']])
        self.assertFalse(result['eligible'])
        self.assertTrue(any('actual application provenance' in reason for reason in result['blockers']))

    def test_missing_semantic_policy_does_not_qualify_parser_only_approval(self):
        old = self.review.propose(self.result['id'], require_semantic=False)
        exclusion = self.review.exclude(old['id'], FORMAL + ':b', 'GOLDEN_COVERAGE', 'Synthetic gap', 'Recheck')
        self.decide(exclusion['approval'])
        self.decide(self.review.accept(old['id']))
        q = self.q.prepare(old['id'])
        self.assertFalse(q['qualified'])
        self.assertIn('Configured post-architecture similarity evidence required', q['blockers'])

    def test_scoped_release_requires_external_receipt_and_exact_scope_approval(self):
        q, _ = self.sign()
        library = Knowledge(self.c.store)
        draft = library.draft_release([self.rule['id']])
        with self.assertRaises(PolicyError):
            library.request_scoped_publication(draft['id'], [q['id']])
        self.q.verify_and_record(q['id'], self.bundle, self.policy_path, self.trust_path)
        proposal = library.request_scoped_publication(draft['id'], [q['id']])
        self.decide(proposal['approval'])
        published = library.publish_scoped(draft['id'], [q['id']], proposal['approval']['id'])
        self.assertEqual(published['status'], 'FROZEN_SCOPED_RELEASE')
        self.assertFalse(published['unrestricted_user_release'])
        with self.assertRaises(PolicyError):
            library.release(published['id'])
        # Ordinary publication remains unable to infer independent transfer.
        ordinary = library.request_publication(draft['id'])
        self.decide(ordinary)
        with self.assertRaisesRegex(PolicyError, 'transfer'):
            library.publish(draft['id'], ordinary['id'])
        self.decide(self.acceptance, 'REVOKED')
        with self.assertRaises(PolicyError):
            library.publish_scoped(draft['id'], [q['id']], proposal['approval']['id'])

    def provenance_pair(self, kind='transfer'):
        """Synthetic *recorded* worker receipts, never a live model call."""
        sources = Sources(self.c.store)
        training_dir = self.root / 'training'
        training_dir.mkdir()
        (training_dir / 'Training.sysml').write_text('package Training {} // distinct training input\n')
        training_root = sources.register_root(training_dir, 'learning')
        training = sources.register(training_root['id'], 'Training.sysml')
        training_item = {'source_id': training['id'], 'start': 1, 'end': 1, 'label': 'Synthetic training'}
        other = self.make_run('additional', target='Additional.sysml' if kind == 'transfer' else 'Synthetic.sysml')
        other_ref = self.make_run('additional-reference', target='Additional.sysml') if kind == 'transfer' else self.reference
        configurations = [(self.generated, self.reference, 'Synthetic.sysml'),
                          (other, other_ref, 'Additional.sysml' if kind == 'transfer' else 'Synthetic.sysml')]
        qualifications, origin = [], None
        for index, (generated, reference, target) in enumerate(configurations):
            ref_root = sources.register_root(reference['config']['project'], 'development')
            ref_source = sources.register(ref_root['id'], target)
            planned = LearningPlan(self.c.store).propose([], [training_item],
                [{'source_id': ref_source['id'], 'start': 1, 'end': 1, 'label': target}])
            if planned['approval']['status'] == 'PENDING':
                self.decide(planned['approval'])
            plan = self.c.store.read_record('learning_plan', planned['id'])
            if origin is None:
                origin = plan
                self.c.store.record('learning_extraction', {'candidate_id': self.rule['id'], 'plan_id': origin['id'],
                    'status': 'DRAFT_PENDING_DEVELOPMENT_VALIDATION', 'scope': 'Synthetic provenance fixture only'})
            task = self.c.store.record('development_task', {'target_file': target,
                'candidate_ids': [self.rule['id']], 'requirements': 'Synthetic reviewed obligation.',
                'plan_id': plan['id'], 'validation_plan_id': plan['id'],
                'candidate_origin_plans': {self.rule['id']: origin['id']}, 'golden_sha256': ref_source['sha256']})
            approval = Approvals(self.c.store).request('approve_development_task', {'task_id': task['id'], 'task_digest': digest(task)})
            if approval['status'] == 'PENDING':
                self.decide(approval)
            context = self.c.store.record('development_generation_context', {'attempt_id': str(index), 'task_id': task['id'],
                'english_requirements': task['requirements'], 'target_file': target, 'golden_reference_visible': False,
                'rules': [{'id': self.rule['id'], 'record': {k: self.rule['record'][k] for k in ['id', 'revision', 'principle']}}], 'shared_context': []})
            applications = [self.rule['record']['id'] + ': supplied rule applied in this synthetic fixture']
            content = (Path(generated['config']['project']) / target).read_text()
            call = self.c.store.record('model_call', {'fixture': 'Synthetic receipt; no model was run', 'exit_code': 0,
                'codex_sha256': 'a' * 64, 'sandbox_sha256': 'b' * 64, 'prompt_sha256': 'c' * 64, 'schema_sha256': 'd' * 64,
                'campaign_usage_unknown': False, 'isolation': 'allowlisted mounts; selected inputs via stdin; no evaluator mount; tool network disabled; credential path denied to tools',
                'result': {'status': 'RESPONSE_RECEIVED', 'response': {'content': content, 'rule_applications': applications}}})
            self.c.store.record('development_attempt_receipt', {'context_id': context['id'], 'task_id': task['id'], 'model_call_id': call['id']})
            self.c.store.event(generated['id'], 'generation_provenance', {'task_id': task['id'], 'context_id': context['id'], 'model_call_id': call['id']})
            comparison = self.c.store.record('development_golden_comparison', {'lexical': None})
            result = self.c.store.record('development_result', {'task_id': task['id'], 'generated_run_id': generated['id'],
                'reference_run_id': reference['id'], 'comparison_id': comparison['id'], 'context_id': context['id'],
                'model_call_id': call['id'], 'generation_annotations': applications})
            initial = self.review.propose(result['id'])
            reviewed = self.review.set_semantic_policy(initial['id'], .1, 'Synthetic reviewer')
            if index == 0:
                exclusion = self.review.exclude(reviewed['id'], FORMAL + ':b', 'GOLDEN_COVERAGE', 'Synthetic omission', 'Recheck')
                self.decide(exclusion['approval'])
            self.decide(self.review.accept(reviewed['id']))
            q = self.q.prepare(reviewed['id'])
            self.assertTrue(q['qualified'], q['blockers'])
            policy_path, bundle = self.root / ('pair-policy-' + str(index) + '.json'), self.root / ('pair-bundle-' + str(index))
            policy = self.q.policy(q['id'])
            policy_path.write_text(json.dumps(policy))
            self.q.create(q['id'], self.key_path, policy, bundle)
            self.q.verify_and_record(q['id'], bundle, policy_path, self.trust_path)
            qualifications.append(q)
        return qualifications

    def test_named_transfer_requires_actual_provenance_and_explicit_approval(self):
        q = self.provenance_pair()
        paired = self.q.prepare_comparison('transfer', [item['id'] for item in q])
        self.assertTrue(paired['eligible'], paired['blockers'])
        self.assertEqual(paired['status'], 'IN_PROGRESS')
        self.decide(paired['approval'])
        accepted = self.q.inspect_comparison(paired['id'])
        self.assertEqual(accepted['status'], 'ACCEPTED_AND_TRANSFERRED_FOR_NAMED_EXAMPLES')
        self.assertEqual(accepted['causal_rule_use'], 'NOT_ESTABLISHED')
        self.assertFalse(accepted['universal_transfer'])
        applications = self.q.applications([item['id'] for item in q])
        self.assertEqual(applications['transfer_status'], accepted['status'])
        self.assertEqual(self.q.inspect(q[0]['id'])['transfer_status'], accepted['status'])
        self.assertTrue(all(item['transfer_status'] == accepted['status'] for item in self.q.catalog()['qualifications']))
        self.decide(paired['approval'], 'REVOKED')
        self.assertEqual(self.q.inspect_comparison(paired['id'])['status'], 'IN_PROGRESS')
        self.assertEqual(self.q.inspect(q[0]['id'])['transfer_status'], 'NOT_ESTABLISHED')

    def test_regression_cannot_be_relabelled_as_transfer(self):
        q = self.provenance_pair('regression')
        ids = [item['id'] for item in q]
        regression = self.q.prepare_comparison('regression', ids)
        self.assertTrue(regression['eligible'], regression['blockers'])
        self.decide(regression['approval'])
        self.assertEqual(self.q.inspect_comparison(regression['id'])['status'], 'ACCEPTED_REGRESSION_FOR_NAMED_EXAMPLE')
        self.assertEqual(self.q.inspect(q[0]['id'])['regression_status'], 'ACCEPTED_REGRESSION_FOR_NAMED_EXAMPLE')
        transfer = self.q.prepare_comparison('transfer', ids)
        self.assertFalse(transfer['eligible'])
        with self.assertRaises(PolicyError):
            self.decide(transfer['approval'])

    def test_repeated_qualification_cannot_fake_transfer(self):
        q, _ = self.sign()
        with self.assertRaises(PolicyError):
            self.q.prepare_comparison('transfer', [q['id'], q['id']])


if __name__ == '__main__':
    unittest.main()
