"""Prepare an offline tour fixture using the public dashboard and SNG comparison controls."""
import argparse
from html import escape
import json
from pathlib import Path
import shutil


def prepare(destination):
    """Copy public summaries to a new directory. Keep desktop actions inert."""
    package = Path(__file__).resolve().parent
    fixtures = package / "fixtures"
    out = Path(destination)
    shutil.copytree(package.parent / "docs/dashboard", out)
    (out / "accounting").mkdir()
    shutil.copyfile(fixtures / "SNG.csv", out / "accounting/SNG.csv")
    # The public report omits desktop links. Recreate only the visible comparison.
    rust = out / "SNG.html"
    html = rust.read_text(encoding="utf-8")
    anchor = html.index("Critical input at Filter</button>")
    pos = html.index("<nav></nav>", anchor)
    controls = []
    for label, line in [("Original Filter", 48), ("K+ Filter", 169)]:
        compare = '<a class="compare" aria-disabled="true">Compare ↗</a>' if controls else ""
        controls.append(f"""<div class="artifact"><b>{label}</b>
<small>msg_filter_msg_filter_app.rs · L{line}</small>{compare}</div>""")
    html = html[:pos] + "<nav>" + "".join(controls) + html[pos + len("<nav>"):]
    rust.write_text(html, encoding="utf-8")
    page = out / "SNG-learning.html"
    html = page.read_text(encoding="utf-8")
    controls, previews = [], []
    for index, item in enumerate(json.loads((fixtures / "clamp.json").read_text())):
        label = escape(item["label"])
        start = int(item["line"])
        key = f"{label}/SNG_Software.sysml"
        compare = '<a class="compare" aria-disabled="true">Compare ↗</a>' if index else ""
        controls.append(f"""<div class="artifact"><b>{label}</b>
<small>SNG_Software.sysml · L{start}</small>
<button class="preview" data-path="{key}" data-line="{start}" data-editor="CodeIVE">Preview</button>
<a title="CodeIVE" aria-disabled="true">Open in IDE ↗</a>{compare}</div>""")
        lines = "".join(f'<span data-line="{i}">{escape(s)}</span>'
                        for i, s in enumerate(item["lines"], start))
        previews.append(f'<template data-path="{key}"><pre class="source">{lines}</pre></template>')
    anchor = html.index('Restricted payload above 100</button>')
    pos = html.index("<nav></nav>", anchor)
    html = html[:pos] + "<nav>" + "".join(controls) + html[pos + len("<nav>"):]
    dialog = """<dialog aria-labelledby="fileTitle"><div class="dialogHead"><b id="fileTitle"></b>
<span id="sourceOpen"></span><button id="dismiss">Close</button></div><div id="fileBody"></div></dialog>"""
    html = html.replace('<p class="lead">', '<span class="workspace">Open workspace</span>'
                        '<p>Demo fixture · Preview works locally. Editor controls are illustrative.</p>'
                        '<p class="lead">', 1)
    html = html.replace("</main>", "</main>" + dialog + "".join(previews), 1)
    page.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", help="New output folder")
    prepare(parser.parse_args().destination)
