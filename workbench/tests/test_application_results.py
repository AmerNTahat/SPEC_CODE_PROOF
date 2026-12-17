import json,tempfile,unittest
from pathlib import Path
from inspecta_scp.application_results import recorded_checks
from inspecta_scp.storage import sha_file

class ApplicationResultsTests(unittest.TestCase):
    def test_receipt_binding_prevents_changed_log_credit(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'reports/build').mkdir(parents=True);(root/'.scp-workbench').mkdir()
            log=root/'reports/build/application-tests.log';log.write_text('Ran 7 tests in 0.1s\n\nOK\n')
            browser=root/'reports/build/browser-smoke.json';browser.write_text(json.dumps({'status':'PASS','checks':['synthetic']}))
            (root/'.scp-workbench/BUILD_RESULT.json').write_text(json.dumps({'evidence':[{'path':str(p.relative_to(root)),'sha256':sha_file(p)} for p in [log,browser]]}))
            r=recorded_checks(root)['checks'];self.assertEqual(r[0]['passed'],7);self.assertEqual(r[1]['passed'],1)
            log.write_text('Ran 700 tests in 0.1s\n\nOK\n');r=recorded_checks(root)['checks'][0];self.assertEqual(r['status'],'STALE_OR_UNBOUND');self.assertIsNone(r['passed'])
    def test_absent_receipt_cannot_grant_credit(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(all(x['passed'] is None for x in recorded_checks(d)['checks']))
    def test_upgrade_receipt_requires_matching_source_and_log(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);reports=root/'UI_upgrades/reports';reports.mkdir(parents=True)
            source=root/'application.py';source.write_text('# synthetic source\n')
            log=reports/'U04_TESTS.log';log.write_text('Ran 2 tests in 0.1s\n\nOK\n')
            browser=reports/'U04_BROWSER_RESULT.json';browser.write_text(json.dumps({'status':'PASS','checks':['synthetic']}))
            def entry(p):return {'path':str(p.relative_to(root)),'sha256':sha_file(p)}
            (reports/'U04_APPLICATION_CHECKS.json').write_text(json.dumps({'source_files':[entry(source)],'evidence':[entry(log),entry(browser)]}))
            self.assertEqual(recorded_checks(root)['checks'][0]['passed'],2)
            source.write_text('# changed after testing\n')
            self.assertTrue(all(r['status']=='STALE_OR_UNBOUND' and r['passed'] is None for r in recorded_checks(root)['checks']))
    def test_file_links_receipt_supersedes_upgrade_without_reusing_old_counts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);reports=root/'UI_upgrades/reports';reports.mkdir(parents=True)
            source=root/'application.py';source.write_text('# fixture\n')
            log=reports/'REVIEW_FILES_REGRESSION.log';log.write_text('Ran 3 tests in 0.1s\n\nOK\n')
            browser=reports/'REVIEW_FILES_FULL_BROWSER.json';browser.write_text(json.dumps({'status':'PASS','checks':['flow']}))
            focused=reports/'REVIEW_FILES_BROWSER.json';focused.write_text(json.dumps({'status':'PASS','checks':['links','text']}))
            def entry(p):return {'path':str(p.relative_to(root)),'sha256':sha_file(p)}
            (reports/'U04_APPLICATION_CHECKS.json').write_text('{}')
            (reports/'REVIEW_FILES_APPLICATION_CHECKS.json').write_text(json.dumps({'source_files':[entry(source)],'evidence':[entry(log),entry(browser),entry(focused)]}))
            self.assertEqual([r['passed'] for r in recorded_checks(root)['checks']],[3,1,2])
            source.write_text('# changed\n')
            self.assertTrue(all(r['status']=='STALE_OR_UNBOUND' for r in recorded_checks(root)['checks']))
