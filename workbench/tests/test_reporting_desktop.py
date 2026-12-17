import json
from pathlib import Path
import tempfile
import unittest

from inspecta_scp.reporting import desktop, opener


class DesktopTest(unittest.TestCase):
    def test_actions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / 'Review.code-workspace'
            workspace.write_text('{}')
            links = []
            for name in ('gold/a.rs', 'new/a.rs', 'app.scala', 'notes.md', 'proof.json'):
                path = root / name
                path.parent.mkdir(exist_ok=True)
                path.write_text('{"a":"<script>bad()</script>"}' if name.endswith('json')
                                else '# Title\n<script>bad()</script>')
                links.append(dict(label=name, href=name, line=1 if name.endswith('json') else 2))
            row = dict(label='Case', golden='old', candidate='new', detail='test',
                       status='extended', links=links)
            data = dict(title='Review', subtitle='Test', summary='Scope',
                        sections=[dict(title='A', description='Details', rows=[row])])
            output = root / 'out.html'
            token, registry = desktop.build(data, output, root=root, workspace=workspace)
            self.assertNotIn('<script>bad()', output.read_text())
            (root / (token + '.json')).write_text(json.dumps(registry))
            urls = [f'scp-evidence://open/{token}/{key}' for key in registry['actions']]
            commands = [opener.command(url, root) for url in urls]
            self.assertEqual(commands[0][-1], str(workspace))
            self.assertTrue(commands[1][-1].endswith('a.rs:2:1'))
            self.assertIn('--diff', commands[3])
            self.assertEqual(commands[4][:3], [str(opener.IVE), '--line', '2'])
            with self.assertRaises(ValueError):
                opener.command(urls[1] + '?other', root)
            (root / 'gold/a.rs').write_text('changed')
            with self.assertRaises(ValueError):
                opener.command(urls[3], root)
            with self.assertRaises(ValueError):
                desktop.build(data, root / 'invalid.html', root=root, workspace=workspace)
