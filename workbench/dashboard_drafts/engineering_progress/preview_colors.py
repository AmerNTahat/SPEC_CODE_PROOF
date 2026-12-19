"""Color SysML tokens in the draft dashboard's embedded preview templates."""
from html import escape, unescape
from pathlib import Path
import re

TEMPLATE = re.compile(r'<template data-path="[^"]+\.(?:sysml|sysmlv2)">.*?</template>', re.S | re.I)
LINE = re.compile(r'(<span data-line="\d+">)(.*?)(</span>)', re.S)
TOKEN = re.compile(r"""(?P<comment>//[^\n]*|/\*[\s\S]*?(?:\*/|\Z))|(?P<string>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(?P<word>\b[A-Za-z_]\w*\b)|(?P<colon>:(?!:))""")
DECL = set('package part port attribute connection interface action item enum requirement constraint def flow occurrence allocation state use case'.split())
KEYS = DECL | set('private public import in out inout ref end first then bind to from connect via perform satisfy subject assert assume require return redefines specializes abstract constant alias for of if else and or not true false'.split())
CSS = '.source .sm-comment{color:#41664b}.source .sm-key{color:#6034a2}.source .sm-name{color:#07558e}.source .sm-string{color:#934216}'


def color(match):
    template = match[0]
    if 'class="sm-' in template:
        return template
    lines = [unescape(m[2]) for m in LINE.finditer(template)]
    if not lines:
        plain = re.search(r'<pre>(.*?)</pre>',template,re.S)
        if not plain:
            return template
        text = unescape(plain[1])
    else:
        text = '\n'.join(lines)
    rendered = ['']
    def append(value, kind=''):
        for n, piece in enumerate(value.split('\n')):
            if n:
                rendered.append('')
            if piece:
                safe = escape(piece, quote=False)
                rendered[-1] += f'<bdi class="sm-{kind}">{safe}</bdi>' if kind else safe
    pos = 0
    naming = False
    for token in TOKEN.finditer(text):
        append(text[pos:token.start()])
        word = token[0]
        kind = token.lastgroup
        if kind == 'word':
            kind = 'key' if word in KEYS else 'name' if naming else ''
            naming = word in DECL
        elif kind == 'colon':
            naming = True
            kind = ''
        append(word, kind)
        pos = token.end()
    append(text[pos:])
    if not lines:
        body = '\n'.join(rendered)
        assert unescape(re.sub(r'</?bdi[^>]*>', '', body)) == text
        return template[:plain.start()]+'<pre class="source">'+body+'</pre>'+template[plain.end():]
    output = iter(rendered)
    result = LINE.sub(lambda m: m[1]+next(output)+m[3], template)
    assert [unescape(re.sub(r'</?bdi[^>]*>', '', m[2])) for m in LINE.finditer(result)] == lines
    return result


def apply_colors(folder):
    for directory in (folder,folder/'continuation'):
        for page in directory.glob('*.html'):
            original = page.read_text()
            updated, count = TEMPLATE.subn(color, original)
            if count and updated != original:
                page.write_text(updated.replace('</style>',CSS+'</style>',1))
                print(page.name,count)


if __name__=='__main__':
    apply_colors(Path(__file__).resolve().parent/'extended-review')
