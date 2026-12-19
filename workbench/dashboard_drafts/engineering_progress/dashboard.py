"""Reusable offline study pages with local evidence and expandable tables."""
from html import escape
from pathlib import Path
from urllib.parse import quote
import hashlib
import os
from evidence import Actions


def h(value):
    return escape(format(value, ',') if isinstance(value, int) else str(value))


class Page:
    def __init__(self, root, folder, name, title, summary, tabs):
        self.root, self.folder, self.name = root, folder, name
        self.files = {}
        self.actions = Actions(root)
        self.sections = []
        nav = ''.join(f'<a href="{key}.html" aria-current="{ "page" if key == name else "false"}">{h(label)}</a>'
                      for key, label in tabs.items())
        back = {'index':'Isolette','sng':'SNG','producer':'Producer'}[name]
        self.head = f'''<header><div class="wrap"><div class="brand">INSPECTA / SCP · ENGINEERING REVIEW</div>
        <h1>Continuation and engineering impact</h1></div></header><main class="wrap">
        <div class="switches"><nav aria-label="Study">{nav}</nav><a class="study" href="../{back}-learning.html">Return to comparison</a></div>
        <h2>{h(title)}</h2><p class="lead">{h(summary)}</p>'''

    def link(self, label, path, pin=None, pair=None):
        file = (self.root / path).resolve(strict=True)
        relative = str(file.relative_to(self.root))
        digest = hashlib.sha256(file.read_bytes()).hexdigest()
        if pin and digest != pin:
            raise ValueError(relative)
        self.files[relative] = digest
        href = quote(os.path.relpath(file, self.folder))
        return (f'<div class="artifact"><b><a target="_blank" rel="noopener" title="SHA-256 {digest}" href="{href}">{h(label)} ↗</a></b>'
                f'<small title="{h(relative)}">{h(file.name if file.name not in label else file.parent.name)}</small>'
                + self.actions.controls(relative,pair) + '</div>')

    def section(self, title, body):
        self.sections.append((title, body))

    def table(self, title, headers, rows, note, links):
        cells = ''.join(f'<th scope="col">{h(x)}</th>' for x in headers)
        body = []
        for row, records in zip(rows, links, strict=True):
            if len(row) != len(headers):
                raise ValueError(title)
            values = ''.join(f'<td>{h(x)}</td>' for x in row[1:])
            if not records:
                raise ValueError(f'Missing row evidence in {title}')
            key = f'row-{len(self.sections)}-{len(body)}'
            body.append(f'''<tbody><tr><th scope="row"><button class="disclose" aria-expanded="false"
                aria-controls="{key}">{h(row[0])}</button></th>{values}</tr>
                <tr class="detail" hidden id="{key}"><td colspan="{len(headers)}">{records}</td></tr></tbody>''')
        content = f'''<div class="scroll" tabindex="0"><table aria-label="{h(title)}">
        <thead><tr>{cells}</tr></thead>{''.join(body)}</table></div>
        <p>{h(note)}</p>'''
        self.section(title, content)

    def save(self, css):
        menu = ''.join(f'<a href="#part{i}">{h(t)}</a>' for i,(t,_) in enumerate(self.sections))
        parts = ''.join(f'<section class="account" id="part{i}"><h3>{h(t)}</h3>{body}</section>'
                        for i,(t,body) in enumerate(self.sections))
        html = f'''<!doctype html><html lang="en"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <title>Engineering progress · {h(self.name)}</title><style>{css}</style>
        <body>{self.head}<nav class="menu">{menu}</nav><div class="results">{parts}</div>
        <footer>Source links open local records. Hover over a link to see its SHA-256 fingerprint.</footer>
        </main>{self.actions.finish(self.folder.parent)}<script>
        for(const button of document.querySelectorAll('.disclose')){{
          button.onclick = () => {{
            const row = document.getElementById(button.getAttribute('aria-controls'));
            row.hidden = !row.hidden;
            button.setAttribute('aria-expanded', String(!row.hidden));
          }};
        }}
        </script></body></html>'''
        (self.folder / (self.name+'.html')).write_text(html)

