#!/usr/bin/env python3
"""Count physical source lines, preserving embedded GUMBO and proof text.

Source files are read only. Input manifests select the build-specific file set.
Pygments identifies comments and strings; GUMBO wrappers are exposed as source
before the SysML comment pass. Each nonblank line with code counts once.
"""
import argparse
import bisect
import hashlib
import json
import re
from pathlib import Path

import pygments
from pygments.lexers import get_lexer_by_name
from pygments.token import Comment, Error, String


ROOT = Path('/home/amertahat/SPEC_CODE_PROOF')
LANGUAGES = {'.sysml': 'sysml', '.gumbo': 'sysml', '.rs': 'rust',
             '.scala': 'scala', '.c': 'c', '.h': 'c', '.hpp': 'cpp', '.cpp': 'cpp'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def expose_gumbo(text):
    """Preserve GUMBO language bodies while leaving ordinary comments intact."""
    tokens = list(get_lexer_by_name('c').get_tokens_unprocessed(text))
    starts = [item[0] for item in tokens]
    chars = list(text)
    spans = []
    for match in re.finditer(r'\blanguage\s+[\"\']GUMBO[\"\']\s*/\*\{', text):
        token_index = bisect.bisect_right(starts, match.start()) - 1
        kind = tokens[token_index][1]
        if kind in Comment or kind in String:
            continue
        opening = match.end() - 3
        closing = text.find('}*/', opening + 3)
        if closing < 0:
            raise ValueError('GUMBO language body has no closing }*/')
        chars[opening:opening + 3] = '{  '
        chars[closing:closing + 3] = '}  '
        spans.append({'start_line': text.count('\n', 0, opening) + 1,
                      'end_line': text.count('\n', 0, closing) + 1})
    return ''.join(chars), spans


def count_text(text, language):
    original_lines = text.splitlines()
    transformed, gumbo = expose_gumbo(text) if language == 'sysml' else (text, [])
    lexer = get_lexer_by_name('c' if language == 'sysml' else language)
    code_flags = [False] * len(original_lines)
    current_line = 0
    consumed = []
    error_tokens = 0
    for position, kind, value in lexer.get_tokens_unprocessed(transformed):
        consumed.append(value)
        error_tokens += int(kind in Error)
        is_code = kind not in Comment or kind in Comment.Preproc
        for part in value.splitlines(keepends=True):
            if is_code and part.strip() and current_line < len(code_flags):
                code_flags[current_line] = True
            current_line += part.count('\n')
    if ''.join(consumed) != transformed:
        raise ValueError('Lexer did not preserve source characters')
    blank = sum(not line.strip() for line in original_lines)
    code = sum(flag and bool(line.strip()) for flag, line in zip(code_flags, original_lines))
    result = {'physical_lines': len(original_lines), 'blank_lines': blank,
              'comment_only_lines': len(original_lines) - blank - code,
              'code_lines': code, 'nonblank_lines': len(original_lines) - blank,
              'gumbo_blocks': len(gumbo), 'gumbo_spans': gumbo,
              'lexer_error_tokens': error_tokens}
    assert result['physical_lines'] == blank + code + result['comment_only_lines']
    return result


def count_file(entry):
    path = ROOT / entry['path']
    data = path.read_bytes()
    digest = sha(data)
    if entry.get('sha256') and entry['sha256'] != digest:
        raise ValueError('Source hash changed: ' + entry['path'])
    language = entry.get('lexer_language') or LANGUAGES[path.suffix.lower()]
    text = data.decode('utf-8-sig')
    result = dict(entry)
    result.update({'sha256': digest, 'bytes': len(data), 'lexer_language': language})
    result.update(count_text(text, language))
    return result


def self_check():
    fixtures = [
        ('sysml', '// source note\npackage P {\n language "GUMBO" /*{\n  // comment\n  compute\n  guarantee g: true; // note\n }*/\n}\n\n', 6, 2, 1, 1),
        ('sysml', '// language "GUMBO" /*{ example }*/\npackage P {}\n', 1, 1, 0, 0),
        ('rust', '/* outer\n /* inner */ outer */\nverus! {\nproof fn f() {\nlet s = r#"// string /* text */"#;\n// note\nassert(true); /* note */\n}\n}\n', 6, 3, 0, 0),
        ('scala', '// #Sireum\nobject A {\n val proof = """\n // text in literal\n /* text in literal */\n """\n // explanation\n}\n', 6, 2, 0, 0),
        ('c', '#include <stdio.h>\n/* note */\nint x; // trailing note\n', 2, 1, 0, 0),
        ('rust', '', 0, 0, 0, 0),
        ('scala', 'val x = "https://example.test/"', 1, 0, 0, 0),
    ]
    for language, text, code, comments, blank, gumbo in fixtures:
        result = count_text(text, language)
        assert (result['code_lines'], result['comment_only_lines'], result['blank_lines'], result['gumbo_blocks']) == (code, comments, blank, gumbo), (language, result)
    return len(fixtures)


def count_manifest(manifest):
    cases = []
    columns = ('physical_lines', 'code_lines', 'blank_lines', 'comment_only_lines', 'nonblank_lines', 'gumbo_blocks')
    for case in manifest['cases']:
        entries = case['files']
        paths = [x['path'] for x in entries]
        assert len(paths) == len(set(paths)), 'Duplicate file path within case'
        counted = [count_file(x) for x in entries]
        groups = {}
        for entry in counted:
            group = entry['count_group']
            total = groups.setdefault(group, {'files': 0, **{key: 0 for key in columns}})
            total['files'] += 1
            for key in columns:
                total[key] += entry[key]
        result = {key: value for key, value in case.items() if key != 'files'}
        result.update({'groups': groups, 'files': counted})
        cases.append(result)
    return {'schema_version': 1, 'method': {
        'primary_count': 'Physical code lines: nonblank lines with source after ordinary comments are removed.',
        'specifications': 'Embedded SysML GUMBO bodies, Rust/Verus specifications and Scala/Slang proof literals count as source. GUMBO wrapper lines count once.',
        'comment_directives': 'Comment-form directives such as // #Sireum and //@ are included in the comment-only totals.',
        'included_sources': 'The manifest selects system models, application/generated code, proofs, tests and bundled runtime support. Shared libraries and C/header support have separate groups.',
        'duplicates': 'One selected snapshot per output; separate module paths count as separate project files, including identical generated glue.',
        'lexer': 'Pygments ' + pygments.__version__,
        'self_check_fixtures': self_check(),
        'script_sha256': sha(Path(__file__).read_bytes())}, 'cases': cases}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--self-check', action='store_true')
    args = parser.parse_args()
    if args.self_check:
        print('Passed {} source-count fixtures.'.format(self_check()))
    if args.manifest:
        result = count_manifest(json.loads(args.manifest.read_text()))
        text = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
        if args.output:
            args.output.write_text(text)
        else:
            print(text)
