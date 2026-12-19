"""Open Markdown and HTML evidence in browser tabs from dashboard rows and previews."""
from hashlib import sha256
from html import escape, unescape
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
import os
import re

from markdown_it import MarkdownIt
from inspecta_scp.reporting import web

BUTTON = re.compile(r'(<button class="preview" data-path="([^"]+\.(?:md|html?))" data-line="\d+" )data-uri="[^"]+" data-editor="[^"]+">Preview</button><a [^>]*>Open in IDE ↗</a>',re.I)


def route_documents(folder,root):
    docs = folder/'browser-docs'
    docs.mkdir(exist_ok=True)
    rendered = set()
    def href(path,directory):
        return quote(os.path.relpath(path,directory))
    def render(path):
        if path.suffix.lower()!='.md':
            return path
        name = sha256(str(path.relative_to(root)).encode()).hexdigest()[:24]+'.html'
        dest = docs/name
        if path in rendered:
            return dest
        rendered.add(path)
        md = MarkdownIt('commonmark',{'html':False}).enable('table').disable('image')
        tokens = md.parse(path.read_text(errors='replace'))
        for block in tokens:
            for item in block.children or []:
                if item.type!='link_open':
                    continue
                url = urlsplit(item.attrGet('href'))
                if url.scheme in ('https','http','mailto'):
                    continue
                target = (path.parent/unquote(url.path)).resolve()
                if not url.scheme and not url.netloc and target.is_relative_to(root) and target.is_file():
                    item.attrSet('href',href(render(target),docs)+('#'+url.fragment if url.fragment else ''))
                else:
                    item.attrs = {}
        body = md.renderer.render(tokens,md.options,{})
        title = escape(path.name)
        dest.write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>{web._asset("report.css")} article{{overflow:auto}}</style><body class="reader"><header><div class="wrap"><h1>{title}</h1>{escape(str(path.relative_to(root)))}</div></header><main class="wrap"><article>{body}</article></main></body></html>')
        return dest

    for page in folder.rglob('*.html'):
        if page.parent==docs:
            continue
        text = page.read_text()
        def button(match):
            path = (root/unescape(match[2])).resolve(strict=True)
            assert path.is_relative_to(root)
            url = href(render(path),page.parent)
            return match[1]+f'data-uri="{url}" data-editor="browser">Preview</button><a href="{url}" target="_blank" rel="noopener">Open in browser ↗</a>'
        updated,n = BUTTON.subn(button,text)
        if n:
            updated = updated.replace("source.href = uri;", """source.href = uri;
      source.target = editor === 'browser' ? '_blank' : '_self';
      source.rel = 'noopener';""")
            print(page.name,n)
        if re.search(r'<title>[^<]+\.(md|html?) · Study evidence</title>',text,re.I):
            updated = re.sub(r'<a href="scp-evidence://[^"]+">Open in IDE ↗</a>', '',updated)
        if text!=updated:
            page.write_text(updated)


if __name__=='__main__':
    here = Path(__file__).resolve().parent
    route_documents(here/'extended-review',here.parents[2])
