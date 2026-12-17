"""Print the README source table from a Git revision. Requires Pygments 2.19.2."""
import argparse
import subprocess
import tarfile
from collections import Counter
from io import BytesIO
from pathlib import Path

from pygments.lexers import get_lexer_by_name
from pygments.token import Comment

LANG = {".py": "python", ".js": "javascript", ".css": "css", ".ts": "typescript", ".tsx": "tsx",
        ".sc": "scala", ".html": "html", ".sh": "bash"}
GROUPS = {
    "Core Python package": "inspecta_scp/",
    "Reporting library": "inspecta_scp/reporting/",
    "Web interface": "frontend/",
    "Architecture adapter and environment setup": "adapters/ + tools-env.sh",
    "Study examples": "examples/",
    "Tests and validation scripts": "tests/",
    "Bundled helpers": "inspecta_scp/vendor/",
}


def category(path):
    part = path.parts[1]
    if part == "inspecta_scp":
        return {"reporting": "Reporting library", "vendor": "Bundled helpers"}.get(
            path.parts[2], "Core Python package")
    return {"frontend": "Web interface", "examples": "Study examples",
            "tests": "Tests and validation scripts", "adapters": "Architecture adapter and environment setup",
            "tools-env.sh": "Architecture adapter and environment setup"}[part]


def code_lines(text, language):
    """Count lines with non-whitespace outside comments. Include docstrings."""
    lexer = get_lexer_by_name(language, stripnl=False, ensurenl=False)
    lines = set()
    line = 1
    for kind, token in lexer.get_tokens(text):
        if kind not in Comment:
            for offset, fragment in enumerate(token.split("\n")):
                if fragment.strip():
                    lines.add(line + offset)
        line += token.count("\n")
    return len(lines)


def census(revision):
    data = subprocess.check_output(
        ["git", "archive", "--format=tar", "--end-of-options", revision, "workbench"],
        cwd=Path(__file__).resolve().parents[1])
    counts = {key: Counter() for key in GROUPS}
    with tarfile.open(fileobj=BytesIO(data)) as archive:
        for entry in archive:
            path = Path(entry.name)
            if not entry.isfile() or path.suffix not in LANG:
                continue
            text = archive.extractfile(entry).read().decode("utf-8-sig")
            counts[category(path)].update(files=1, lines=code_lines(text, LANG[path.suffix]))
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", nargs="?", default="HEAD")
    rows = census(parser.parse_args().revision)
    print("| Workbench component | Files | Source lines |")
    print("| --- | ---: | ---: |")
    for label, values in rows.items():
        print(f"| {label} | {values['files']} | {values['lines']:,} |")
    total = sum(rows.values(), Counter())
    print(f"| **Total** | **{total['files']}** | **{total['lines']:,}** |")
