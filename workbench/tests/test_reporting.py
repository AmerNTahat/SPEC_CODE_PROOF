"""Synthetic offline comparison tests. No model calls or project evidence needed."""
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from inspecta_scp.reporting import export


class ReportTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ev = self.root / 'test #1.txt'
        self.ev.write_text('content stays local')
        self.link = dict(label='Test & proof', href=self.ev.name)
        self.row = dict(label='P1', golden='A', candidate='B', detail='one < two',
                        status='extended', links=[self.link])
        self.chart = dict(title='Tests', labels=['Boundary'], golden=[0], candidate=[2], note='Functions')
        self.data = dict(title='Review <script>bad()</script>', subtitle='Case', summary='Summary',
                         baseline_label='K0', candidate_label='Trial',
                         sections=[dict(title='Checks', description='Scope', rows=[self.row])],
                         charts=[self.chart])
        self.path = self.root / 'export' / 'example.html'

    def test_views(self):
        web = export(self.data, self.path, root=self.root).read_text()
        odt = export(self.data, self.path.with_suffix('.odt'), root=self.root)
        with ZipFile(odt) as archive:
            self.assertEqual(archive.namelist()[0], 'mimetype')
            self.assertEqual(archive.getinfo('mimetype').compress_type, 0)
            for name in archive.namelist()[1:]:
                ElementTree.fromstring(archive.read(name))
            writer = archive.read('content.xml').decode()
        for view in (web, writer):
            for text in ('K0', 'Trial', 'one &lt; two', 'Test &amp; proof', '../test%20%231.txt'):
                self.assertIn(text, view)
            self.assertNotIn('<script>bad()', view)
            self.assertNotIn('content stays local', view)
        self.assertEqual(self.link['href'], self.ev.name)
        with self.assertRaises(FileExistsError):
            export(self.data, self.path, root=self.root)

    def test_evidence_boundary(self):
        (self.root / 'outside').symlink_to(Path(__file__).resolve())
        for ref in ('../path', '/etc/passwd', 'outside', 'javascript:alert(1)', 'missing', '.'):
            with self.subTest(ref=ref), self.assertRaises((ValueError, FileNotFoundError)):
                self.link['href'] = ref
                export(self.data, self.path, root=self.root)
        self.assertFalse(self.path.exists())

    def test_invalid_data(self):
        for counts in ([], [-1], [True], [2, 3], ['2']):
            self.chart['candidate'] = counts
            with self.assertRaises(ValueError):
                export(self.data, self.path, root=self.root)
        self.chart['candidate'] = [0]
        self.row['status'] = 'unreviewed'
        with self.assertRaises(ValueError):
            export(self.data, self.path, root=self.root)

    def test_minimal(self):
        del self.data['charts'], self.row['links']
        self.assertIn('Review', export(self.data, self.path, root=self.root).read_text())
