import tempfile
import unittest
from pathlib import Path
from inspecta_scp.reporting import desktop


class ReaderTest(unittest.TestCase):
    def test_navigation_and_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws = root/'test.code-workspace'
            ws.write_text('{}')
            (root/'a.md').write_text('|Test|Pass|\n|---|---|\n|A|1/1|\n\n[result](e.json) [outside](../private.md)\n\n<script>bad()</script>')
            (root/'b.md').write_text('[return](a.md)')
            (root/'e.json').write_text('{"approved":true}')
            row = dict(label='A', golden='A', candidate='B', detail='Reason', status='extended',
                       links=[dict(href='a.md',label='First'),dict(href='b.md',label='Second',compare=True)])
            data = dict(title='A',subtitle='B', summary='C',sections=[dict(title='Test',description='Scope',rows=[row])])
            out = root/'view.html'
            nav = dict(current=out.name,cases=[('Study',out.name)],modes=[('Mode',out.name)])
            _, registry = desktop.build(data,out,root=root,workspace=ws,navigation=nav,study='a.md')
            self.assertIn('Read study',out.read_text())
            self.assertTrue(any(a['kind']=='diff' for a in registry['actions'].values()))
            pages = list((root/'view-evidence').glob('*.html'))
            self.assertEqual(len(pages),3)
            html = ''.join(p.read_text() for p in pages)
            self.assertIn('<th>Test</th>',html)
            self.assertIn('<td>approved</td>',html)
            self.assertNotIn('<script>bad()',html)
            self.assertNotIn('private.md',html)
