"""Local HTML readers for report evidence. Never execute embedded HTML or macros."""
import csv
import hashlib
from html import escape as esc
import json
import os
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from . import opener, web


def table(rows):
    parts = []
    for n, row in enumerate(rows):
        tag = 'td' if n else 'th'
        parts.append('<tr>' + ''.join(f'<{tag}>{cell}</{tag}>' for cell in row) + '</tr>')
    return '<div class="scroll"><table>' + ''.join(parts) + '</table></div>'


def tree(value):
    if not isinstance(value, (list, dict)):
        return esc(value if isinstance(value, str) else json.dumps(value))
    if not value:
        return json.dumps(value)
    items = value.items() if isinstance(value, dict) else enumerate(value, 1)
    rows = [('Field', 'Recorded value')]
    for name, v in items:
        content = tree(v)
        if isinstance(v, (dict, list)):
            content = f'<details><summary>{len(v)} entries</summary>{content}</details>'
        rows.append((esc(str(name)), content))
    return table(rows)


def odt(path):
    """Read paragraphs and tables in document order from a study archive."""
    with ZipFile(path) as src:
        body = ET.fromstring(src.read('content.xml')).find('.//{*}text')
    parts = []
    for element in body:
        name = element.tag.split('}')[-1]
        if name == 'table':
            rows = []
            for row in element.findall('.//{*}table-row'):
                rows.append([esc(' '.join(cell.itertext())) for cell in row.findall('{*}table-cell')])
            parts.append(table(rows))
        elif name in ('p', 'h'):
            tag = 'h2' if name == 'h' or 'heading' in str(element.attrib).lower() else 'p'
            parts.append(f'<{tag}>' + esc(''.join(element.itertext())) + f'</{tag}>')
    return ''.join(parts)


class Readers:
    def __init__(self, root, output, action):
        self.root, self.output, self.action = root, output, action
        self.pages = {}
        self.directory = output.parent / (output.stem + '-evidence')
        self.directory.mkdir(parents=True, exist_ok=False)

    def link(self, source, href):
        url = urlsplit(href)
        if url.scheme in ('https', 'http'):
            return href
        if url.scheme or url.netloc or not url.path:
            return None
        path = (source.parent / unquote(url.path)).resolve()
        if self.root not in path.parents or not path.is_file():
            return None
        suffix = path.suffix.lower()
        if suffix in opener.CODE:
            match = re.fullmatch(r'L(\d+)', url.fragment)
            return self.action('source', [path], max(1, int(match[1])) if match else 1)
        if suffix == '.pdf':
            return quote(os.path.relpath(path, self.directory))
        if suffix in opener.DOCUMENTS | {'.odt', '.tex'}:
            return self.page(path)[0]
        return None

    def markdown(self, path, text):
        from markdown_it import MarkdownIt
        md = MarkdownIt('commonmark', {'html': False}).enable('table').disable('image')
        tokens = md.parse(text)
        for block in tokens:
            if block.type == 'inline':
                for token in block.children:
                    if token.type == 'link_open':
                        url = self.link(path, token.attrGet('href'))
                        if url:
                            token.attrSet('href', url)
                        else:
                            token.attrs = {'title': 'Source unavailable in this archive'}
        body = md.renderer.render(tokens, md.options, {})
        return body.replace('<table>', '<div class="scroll"><table>').replace('</table>', '</table></div>')

    def page(self, path):
        if path in self.pages:
            return self.pages[path]
        short = str(path.relative_to(self.root))
        name = hashlib.sha256(short.encode()).hexdigest()[:20] + '.html'
        self.pages[path] = (name, '')
        suffix = path.suffix.lower()
        source = ''
        if suffix == ".tex":
            content = "<pre>" + esc(path.read_text()) + "</pre>"
        elif suffix == ".odt":
            content = odt(path)
        else:
            uri = self.action('source', [path])
            source = f'<a href="{uri}">Open in IDE ↗</a>'
            text = path.read_text(encoding='utf-8', errors='replace')
            if suffix == '.md':
                content = self.markdown(path, text)
            elif suffix == '.json':
                content = tree(json.loads(text))
            elif suffix == '.txt' and path.with_suffix('.odt').is_file() and path.with_suffix('.odt').resolve().is_relative_to(self.root):
                content = odt(path.with_suffix('.odt'))
            elif suffix == '.csv':
                content = table([[esc(cell) for cell in row] for row in csv.reader(text.splitlines())])
            else:
                content = '<pre>' + esc(text) + '</pre>'
        page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(path.name)} · Study evidence</title><style>{web._asset('report.css')}</style>
<body class="reader"><header><div class="wrap"><div class="brand">INSPECTA / SCP · STUDY EVIDENCE</div>
<h1>{esc(path.name)}</h1>{esc(short)}</div></header><main class="wrap">
<nav class="readerbar"><a href="../{quote(self.output.name)}">← Dashboard</a>{source}
<button onclick="document.querySelectorAll('details').forEach(d=>d.open=true)">Expand fields</button>
<button onclick="document.querySelectorAll('details').forEach(d=>d.open=false)">Collapse fields</button></nav>
<article>{content}</article></main></body></html>"""
        (self.directory / name).write_text(page, encoding='utf-8')
        self.pages[path] = name, content
        return name, content
