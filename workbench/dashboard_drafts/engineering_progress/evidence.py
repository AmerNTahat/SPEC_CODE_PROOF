"""Use the existing desktop evidence protocol for continuation pages."""
from html import escape
import json
from pathlib import Path
import secrets
from inspecta_scp.reporting import opener, web


class Actions:
    def __init__(self, root):
        self.root = root
        self.token = secrets.token_hex(16)
        self.items = {}
        self.previews = {}
        self.previous = {}

    def uri(self, kind, *paths):
        key = secrets.token_hex(16)
        files = [dict(path=p, sha256=opener.fingerprint(self.root/p)) for p in paths]
        self.items[key] = dict(kind=kind, files=files, line=1)
        return f'scp-evidence://open/{self.token}/{key}'

    def controls(self, path, pair=None):
        source = self.root/path
        ext = source.suffix.lower()
        if ext not in opener.CODE | opener.DOCUMENTS:
            return ''
        if path not in self.previews:
            with source.open(encoding='utf-8',errors='replace') as stream:
                data = stream.read(64001)
            note = '<p>First 64,000 characters. Open the full file in the IDE.</p>' if len(data)>64000 else ''
            self.previews[path] = note+'<pre>'+escape(data[:64000])+'</pre>'
        uri = self.uri('source',path)
        editor = 'Sireum IVE' if ext in opener.SCALA else 'CodeIVE'
        buttons = (f'<button class="preview" data-path="{escape(path)}" data-line="1" data-uri="{uri}" data-editor="{editor}">Preview</button>'
                   f'<a href="{uri}">Open in IDE ↗</a>')
        if pair:
            previous = self.previous.get(pair)
            if previous and Path(previous).suffix==ext and opener.fingerprint(self.root/previous)!=opener.fingerprint(source):
                buttons += f'<a class="compare" href="{self.uri("diff",previous,path)}" title="{escape(previous)}">Compare ↗</a>'
            self.previous[pair] = path
        return buttons

    def finish(self,folder):
        save_registry(folder,self.token,dict(root=str(self.root),actions=self.items))
        script = web._asset('report.js')
        dialog = script[script.index('(() => {\n  const dialog'):script.index("if (location.hash === '#impact')")]
        return web._dialog(self.previews)+'<script>'+dialog+'</script>'


def save_registry(folder,token,registry):
    directory = folder/'editor-actions'
    directory.mkdir(exist_ok=True)
    (directory/(token+'.json')).write_text(json.dumps(registry))

