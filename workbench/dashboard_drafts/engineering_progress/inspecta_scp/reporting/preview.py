"""Render a safe subset of Markdown and expand JSON trees without fetching links."""
from html import escape
import json
import re


def _tree(value, level=0):
    if isinstance(value, (dict, list)):
        opened = " open" if level < 1 else ""
        items = value.items() if isinstance(value, dict) else enumerate(value)
        return "".join(f'<details{opened}><summary>{escape(str(k))}</summary>{_tree(v, level+1)}</details>'
                       if isinstance(v, (dict, list)) else
                       f'<div><b>{escape(str(k))}</b> &nbsp; {_tree(v, level+1)}</div>'
                       for k, v in items) or ("{}" if isinstance(value, dict) else "[]")
    return escape(value if isinstance(value, str) else json.dumps(value))


def _inline(line):
    line = escape(re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', line))
    line = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', line)
    return re.sub(r'`([^`]+)`', r'<code>\1</code>', line)


def render(path):
    if path.stat().st_size > 240_000:
        return "<p>Open the source in the editor to read this large file.</p>"
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return _tree(json.loads(text))
    if path.suffix.lower() != ".md":
        return "<pre>" + escape(text) + "</pre>"
    parts = []
    table = fenced = False
    for raw in text.splitlines():
        line = raw.strip()
        if table and not line.startswith("|"):
            table = False
            parts.append("</table></div>")
        if line.startswith("```"):
            parts.append("</pre>" if fenced else "<pre>")
            fenced = not fenced
        elif fenced:
            parts.append(escape(raw) + "\n")
        elif line.startswith("|"):
            if re.fullmatch(r'[\s|:\-]+', line):
                continue
            tag = "td" if table else "th"
            if not table:
                parts.append('<div class="scroll"><table>')
                table = True
            cells = "".join(f"<{tag}>{_inline(s.strip())}</{tag}>" for s in line.strip("|").split("|"))
            parts.append("<tr>" + cells + "</tr>")
        elif line:
            tag = "h3" if line.startswith("#") else "p"
            parts.append(f"<{tag}>{_inline(line.lstrip('# '))}</{tag}>")
    if table:
        parts.append("</table></div>")
    if fenced:
        parts.append("</pre>")
    return "".join(parts)
