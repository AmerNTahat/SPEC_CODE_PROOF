"""Synthetic review navigation tests; no engineering or model execution."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from inspecta_scp.api import Application
from inspecta_scp.config import PolicyError
from inspecta_scp.controller import Controller
from inspecta_scp.evidence_review import EvidenceReview
from inspecta_scp.review_files import ReviewFiles, LIMIT, _read


class ReviewFileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        project = self.root / 'project'
        project.mkdir()
        (project / 'Model.sysml').write_text('package Synthetic {}')
        self.c = Controller(self.root / '.scp-workbench/app')
        self.store = self.c.store
        self.run = self.c.create({'project': str(project), 'input_files': ['Model.sysml'],
                                  'model_file': 'Model.sysml', 'task_operation': 'verify-only'})
        rule = json.loads((Path(__file__).parent / 'fixtures/synthetic-rule.json').read_text())
        rule.update(dependencies=[], validation_gate_ids=['parse_type', 'configured_formal_verification'])
        self.rule = self.store.record('candidate_rule', {'record': rule})
        self.task = self.store.record('development_task', {'target_file': 'Model.sysml',
            'requirements': 'The synthetic example shall preserve its declared contract.',
            'candidate_ids': [self.rule['id']]})
        self.result = self.store.record('development_result', {'task_id': self.task['id'],
            'generated_run_id': self.run['id'], 'reference_run_id': self.run['id']})
        self.review = EvidenceReview(self.c).propose(self.result['id'], require_semantic=False)
        self.files = ReviewFiles(self.c)
        self.gate = 'parse_type'

    def tearDown(self):
        self.c.close()
        self.temp.cleanup()

    def catalog(self, gate=None):
        return self.files.catalog(self.review['id'], gate or self.gate)

    def view(self, item, gate=None):
        return self.files.view(self.review['id'], gate or self.gate, item['id'])

    def first(self, kind):
        return next(f for f in self.catalog()['files'] if f['kind'] == kind)

    def test_snapshot_english_rules_and_no_fabricated_report(self):
        index = self.catalog()
        self.assertIn('No executed model-gate report', index['unavailable'][0])
        self.assertEqual(self.view(self.first('source'))['text'], 'package Synthetic {}')
        english = next(f for f in index['files'] if f['label'].startswith('English'))
        self.assertEqual(self.view(english)['text'], self.task['requirements'])
        self.assertTrue(any(f['label'].startswith('Supplied rule') for f in index['files']))
        self.assertTrue(any(f['label'].startswith('Golden reference') for f in index['files']))
        self.assertTrue(all('_resolver' not in f for f in index['files']))

    def test_opening_does_not_change_approval_fingerprints_or_database(self):
        def db(): return '\n'.join(self.store.db.iterdump())
        before = EvidenceReview(self.c).inspect(self.review['id'])
        original = db()
        for f in self.catalog()['files']:
            self.view(f)
        after = EvidenceReview(self.c).inspect(self.review['id'])
        self.assertEqual(before['fingerprint'], after['fingerprint'])
        self.assertEqual(before['evidence_fingerprint'], after['evidence_fingerprint'])
        self.assertEqual(original, db())

    def test_api_is_read_only_and_accepts_only_link_identity(self):
        app = Application(self.store.root, [], [])
        query = {'id': [self.review['id']], 'gate': [self.gate]}
        self.assertEqual(app.call('GET', '/api/learning/review-files', query=query), self.catalog())
        item = self.first('source')
        self.assertEqual(app.call('GET', '/api/learning/review-file', query={**query, 'file': [item['id']]}), self.view(item))
        for value in ['/etc/passwd', '../../outside', 'f' * 64]:
            with self.assertRaises(PolicyError):
                self.files.view(self.review['id'], self.gate, value)
        with self.assertRaises(PolicyError):
            app.call('POST', '/api/learning/review-files', body={})

    def test_other_review_or_gate_and_unknown_objects_rejected(self):
        item = self.first('source')
        other = EvidenceReview(self.c).propose(self.result['id'], require_semantic=False)
        with self.assertRaises(PolicyError):
            self.files.view(other['id'], self.gate, item['id'])
        with self.assertRaises(PolicyError): self.view(item, 'hamr_codegen')
        with self.assertRaises(PolicyError): self.catalog('invented-check')
        secret = self.store.object({'unrelated': 'private'})
        with self.assertRaises(PolicyError):
            self.files.view(self.review['id'], self.gate, secret['sha256'])

    def test_snapshot_tampering_missing_and_symlink_rejected(self):
        item = self.first('source')
        path = Path(item['path'])
        path.write_text('changed')
        with self.assertRaises(PolicyError): self.view(item)
        path.unlink()
        with self.assertRaises(OSError): self.view(item)
        outside = self.root / 'outside.txt'
        outside.write_text('package Synthetic {}')
        path.symlink_to(outside)
        with self.assertRaises(PolicyError): self.view(item)

    def test_changed_original_still_shows_exact_checked_snapshot(self):
        (self.root / 'project/Model.sysml').write_text('new source')
        viewed = self.view(self.first('source'))
        self.assertEqual(viewed['text'], 'package Synthetic {}')
        self.assertFalse(viewed['original_source_current'])
        self.assertIn('working source differs', viewed['integrity'])

    def test_executed_report_tampering_rejected(self):
        ref = self.store.object({'stdout': 'synthetic failed check', 'exit_code': 1})
        self.store.change(self.run['id'], {'READY'}, 'CHECKING')
        self.store.finish(self.run['id'], {'gates': [{'gate': self.gate, 'status': 'FAIL', 'evidence': ref}],
                                         'task_status': 'FAILED', 'engineering_accepted': False})
        item = self.first('evidence')
        self.assertEqual(json.loads(self.view(item)['text'])['exit_code'], 1)
        (self.store.root / ref['path']).write_text('{}')
        with self.assertRaises(PolicyError): self.view(item)

    def engineering(self):
        workspace = self.root / '.scp-workbench/rust'
        workspace.mkdir()
        source = workspace / 'component.rs'
        source.write_text('fn example() {}')
        report = self.root / 'reports/demo/proof.json'
        report.parent.mkdir(parents=True)
        report.write_text(json.dumps({'source_run_id': self.run['id'], 'workspace': str(workspace),
            'source_rs_sha256': {'component.rs': hashlib.sha256(source.read_bytes()).hexdigest()}}))
        job = self.store.record('engineering_execution_job', {'model_run_id': self.run['id'],
            'report_path': str(report), 'workspace': str(workspace)})
        value = self.store.read_record('evidence_review', self.review['id'])
        value.pop('id')
        self.review = self.store.record('evidence_review', {**value, 'engineering_job_id': job['id']})
        return report, source

    def test_engineering_report_and_checked_source_bindings(self):
        report, source = self.engineering()
        item = self.first('engineering')
        self.assertEqual(json.loads(self.view(item)['text'])['source_run_id'], self.run['id'])
        rust = next(f for f in self.catalog()['files'] if f['label'].startswith('Rust source'))
        self.assertEqual(self.view(rust)['text'], 'fn example() {}')
        source.write_text('changed')
        with self.assertRaisesRegex(PolicyError, 'changed'): self.view(rust)
        report.write_text(report.read_text() + '\n')
        with self.assertRaisesRegex(PolicyError, 'changed'): self.view(item)

    def test_wrong_lineage_and_report_path_not_exposed(self):
        report, _ = self.engineering()
        value = json.loads(report.read_text())
        value['source_run_id'] = 'another-model'
        report.write_text(json.dumps(value))
        index = self.catalog()
        self.assertFalse(any(f['kind'] == 'engineering' for f in index['files']))
        self.assertTrue(any('lineage' in x for x in index['unavailable']))

    def test_guidance_is_exact_review_scoped_and_safe(self):
        path = self.root / 'reports/demo/REVIEW.md'
        path.parent.mkdir(parents=True)
        path.write_text('<script>not executable</script>\nHistorical guidance only.')
        manifest = self.root / 'guidance.json'
        manifest.write_text(json.dumps({self.review['id']: {self.gate: [
            {'path': 'reports/demo/REVIEW.md', 'label': 'Review note', 'scope': 'Historical guidance'},
            {'path': 'reports/demo/MISSING.md', 'label': 'Missing note', 'scope': 'Historical guidance'}]}}))
        # The installed source tree owns the real guidance root; patch only that
        # module's __file__ for this isolated synthetic repository.
        with patch('inspecta_scp.review_files.GUIDANCE', manifest), patch('inspecta_scp.review_files.__file__', str(self.root/'workbench/inspecta_scp/review_files.py')):
            item = self.first('guidance')
            self.assertEqual(self.view(item)['text'], path.read_text())
            self.assertTrue(any('Missing note' in s for s in self.catalog()['unavailable']))
            manifest.write_text(json.dumps({self.review['id']: {self.gate: [
                {'path': '../secret', 'label': 'Bad link', 'scope': 'bad'}]}}))
            self.assertFalse(any(f['kind'] == 'guidance' for f in self.catalog()['files']))

    def test_viewer_rejects_oversized_content(self):
        report, _ = self.engineering()
        report.write_bytes(b' ' * (LIMIT + 1))
        self.assertTrue(any('4 MiB' in s for s in self.catalog()['unavailable']))

    def test_nonregular_and_symlinked_files_cannot_be_opened(self):
        fifo = self.root / 'pipe'
        os.mkfifo(fifo)
        with self.assertRaisesRegex(PolicyError, 'regular'): _read(fifo)
        link = self.root / 'link'
        link.symlink_to(self.root / 'project', target_is_directory=True)
        with self.assertRaises(OSError): _read(link / 'Model.sysml')
        link.unlink()
        link.symlink_to(self.root / 'project/Model.sysml')
        with self.assertRaises(OSError): _read(link)

    def test_large_implementation_does_not_hide_primary_model_or_golden(self):
        report, _ = self.engineering()
        data = json.loads(report.read_text())
        data['source_rs_sha256'] = {f'file{i}.rs': '0' * 64 for i in range(400)}
        report.write_text(json.dumps(data))
        index = self.catalog()
        self.assertEqual(len(index['files']), 250)
        self.assertTrue(any(f['label'].startswith('Model input · Model') for f in index['files']))
        self.assertTrue(any(f['label'].startswith('Golden reference') for f in index['files']))
        self.assertTrue(any('250' in s for s in index['unavailable']))


if __name__ == '__main__': unittest.main()
