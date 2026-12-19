"""Reproduce the FormaliSE physical code-line census from a repository root.

Requires Pygments (originally 2.3.1). Only the three application groups enter
the results. GUMBO and Verus are overlapping subsets of their parent counts,
including wrapper lines. Verus includes all Rust inside verus! blocks and
does not measure proof-only lines. Never add either subset to its parent.
"""
from __future__ import annotations

import csv
import hashlib
from pathlib import Path
import runpy
import warnings

from pygments.lexers import get_lexer_by_name
from pygments.token import Comment, String


_REPORT = Path("reports/review/source-line-counts-2026-11-08")
_METHOD_SHA = "aa7b1b15d9d794cd3def2a31fded6b8235bc82e03e4fbbfa725674f9999188f3"
_GROUPS = {
    "SysML v2 + GUMBO": ("sysml_gumbo", "gumbo"),
    "Rust + Verus": ("rust_verus", "verus"),
    "Slang / Scala": ("scala", None),
}


def _verus_lines(tokens):
    """Match balanced macro braces outside comments and literals, once per line."""
    lines = set()
    depth = 0
    start = bang = None
    for line, kind, value in tokens:
        if kind in Comment or not value.strip():
            continue
        if depth:
            if kind not in String:
                depth += (value == "{") - (value == "}")
                if not depth:
                    lines.update(range(start, line + 1))
                    start = bang = None
        elif value == "verus" and kind not in String:
            start, bang = line, False
        elif start and not bang and value == "!":
            bang = True
        elif bang and value == "{":
            depth = 1
        else:
            start = bang = None
    if depth:
        raise ValueError("unclosed verus! block")
    return lines


def _count(data, row, method):
    text = data.decode("utf-8-sig")
    language = row["lexer_language"]
    if language == "scala":
        return method["count_text"](text, language)["code_lines"], 0

    # Mirror count_text's code flags, retaining line numbers for intersection.
    if language == "sysml":
        text, spans = method["expose_gumbo"](text)
        if len(spans) != int(row["gumbo_blocks"]):
            raise ValueError("GUMBO block count differs")
        subset = {n for span in spans
                  for n in range(span["start_line"], span["end_line"] + 1)}
        language = "c"
    elif language != "rust":
        raise ValueError(f"unexpected lexer {language}")

    code = set()
    tokens = []
    line = 1
    for _, kind, value in get_lexer_by_name(language).get_tokens_unprocessed(text):
        tokens.append((line, kind, value))
        for part in value.splitlines(keepends=True):
            if part.strip() and (kind not in Comment or kind in Comment.Preproc):
                code.add(line)
            line += part.count("\n")
    if language == "rust":
        subset = _verus_lines(tokens)
    return len(code), len(code & subset)


def _rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def census(root: Path) -> dict[str, dict[str, int | None]]:
    """Return verified counts. Absent groups and warned gaps have value None."""
    report = root / _REPORT
    script = report / "count_source_lines.py"
    if hashlib.sha256(script.read_bytes()).hexdigest() != _METHOD_SHA:
        raise ValueError(f"Unverified census method at {script}")
    method = runpy.run_path(str(script))
    expected = {(r["case_id"], r["group"]): r
                for r in _rows(report / "language-groups.csv") if r["group"] in _GROUPS}
    files = {}
    for row in _rows(report / "per-file-counts.csv"):
        if row["count_group"] in _GROUPS:
            key = row["case_id"], row["count_group"]
            files.setdefault(key, []).append(row)

    result = {}
    for case, group in sorted(expected.keys() | files.keys()):
        counts = result.setdefault(case, dict.fromkeys(
            ("sysml_gumbo", "gumbo", "rust_verus", "verus", "scala")))
        parent, subset = _GROUPS[group]
        rows = files.get((case, group), [])
        summary = expected.get((case, group))
        total = overlap = 0
        valid = True
        for row in rows:
            path = root / row["path"]
            try:
                data = path.read_bytes()
                if hashlib.sha256(data).hexdigest() != row["sha256"]:
                    raise ValueError("SHA-256 differs")
                code, embedded = _count(data, row, method)
                if code != int(row["code_lines"]):
                    raise ValueError(f"counted {code} lines, expected {row['code_lines']}")
                total += code
                overlap += embedded
            except (OSError, ValueError) as exc:
                warnings.warn(f"{case} {path}: {exc}", RuntimeWarning)
                valid = False
        if not valid:
            continue
        if (not summary or len(rows) != int(summary["files"])
                or len({r["path"] for r in rows}) != len(rows)
                or total != int(summary["code_lines"])):
            warnings.warn(f"{case} {group}: census totals differ", RuntimeWarning)
            continue
        counts[parent] = total
        if subset:
            counts[subset] = overlap
    return result


def model_lines(root, paths):
    """Reapply the same rules to the selected terminal model of either arm."""
    script = root / _REPORT / 'count_source_lines.py'
    if hashlib.sha256(script.read_bytes()).hexdigest() != _METHOD_SHA:
        raise ValueError('Census method changed')
    method = runpy.run_path(str(script))
    total = subset = blocks = 0
    files = set()
    for path in paths:
        path = path.resolve(strict=True)
        if path in files or not path.is_relative_to(root) or path.suffix != '.sysml':
            raise ValueError(path)
        files.add(path)
        data = path.read_bytes()
        _, spans = method['expose_gumbo'](data.decode('utf-8-sig'))
        lines, embedded = _count(data, dict(lexer_language='sysml', gumbo_blocks=len(spans)), method)
        total += lines
        subset += embedded
        blocks += len(spans)
    if not files:
        raise ValueError('No model evidence')
    return [len(files),total,subset,blocks]
