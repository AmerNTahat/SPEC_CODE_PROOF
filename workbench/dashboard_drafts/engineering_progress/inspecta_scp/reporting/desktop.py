"""Opt-in Linux local reports with hash-bound editor actions."""
from html import escape
import json
import os
from pathlib import Path
import secrets
from urllib.parse import unquote

from . import _prepare, opener, preview, web


def build(data, output, *, root, workspace, navigation=None, study=None):
    """Build a local report and return the registry for explicit installation."""
    output = Path(output).resolve()
    root = Path(root).resolve(strict=True)
    workspace = Path(workspace).resolve(strict=True)
    if not workspace.is_relative_to(root) or workspace.suffix != ".code-workspace":
        raise ValueError("Expected a project workspace")
    doc = _prepare(data, root, output.parent)
    token = secrets.token_hex(16)
    actions, previews, ids = {}, {}, {}

    def action(kind, paths, line=1):
        key = kind, tuple(paths), line
        if key not in ids:
            handle = ids[key] = secrets.token_hex(16)
            files = [{"path": str(p.relative_to(root)), "sha256": opener.fingerprint(p)} for p in paths]
            actions[handle] = dict(kind=kind, files=files, line=line)
        return f"scp-evidence://open/{token}/{ids[key]}"

    readers = None
    if navigation:
        from .studies import Readers
        readers = Readers(root, output, action)
        if study:
            study = (root / study).resolve(strict=True)
            if root not in study.parents or study.suffix not in {".md", ".odt"}:
                raise ValueError("Invalid study")
            navigation = dict(navigation, study=readers.directory.name + "/" + readers.page(study)[0])
    workspace_uri = action("workspace", [workspace])
    for section in doc["sections"]:
        for row in section["rows"]:
            previous = None
            for item in row.get("links", []):
                item.pop("diff_uri", None)
                item.pop("html_uri", None)
                path = (output.parent / unquote(item["href"])).resolve(strict=True)
                suffix = path.suffix.lower()
                if suffix not in opener.CODE | opener.DOCUMENTS:
                    raise ValueError(f"No local viewer for {path.name}")
                line = item.get("line", 1)
                if type(line) is not int or line < 1:
                    raise ValueError("Expected a positive line number")
                uri = action("source", [path], line)
                code = suffix in opener.CODE
                item["editor"] = "Sireum IVE" if suffix in opener.SCALA else "CodeIVE"
                item["source_uri"] = uri
                key = path.relative_to(root).as_posix()
                if readers and not code:
                    page, _ = readers.page(path)
                    item["html_uri"] = readers.directory.name + "/" + page
                if key not in previews:
                    if code:
                        lines = path.read_text(encoding="utf-8").splitlines()
                        content = "".join(f'<span data-line="{n}">{escape(s) or " "}</span>'
                                          for n, s in enumerate(lines, 1))
                        previews[key] = f'<pre class="source">{content}</pre>'
                    else:
                        if readers:
                            previews[key] = (f'<iframe title="Study evidence" src="{escape(item["html_uri"])}"></iframe>')
                        else:
                            previews[key] = preview.render(path)
                if code and f'data-line="{line}"' not in previews[key]:
                    raise ValueError(f"Line {line} missing in {path}")
                item["path"] = key
                item["is_code"] = code
                if (previous and previous.suffix.lower() == suffix
                        and ((code and previous.name == path.name) or item.get("compare") is True)
                        and previous != path):
                    item["diff_uri"] = action("diff", [previous, path])
                    previous = None
                else:
                    previous = path
    html = web.render(doc, desktop=(workspace_uri, previews), navigation=navigation)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        stream.write(html)
    return token, {"root": str(root), "actions": actions}


def install(token, registry):
    """Register the dedicated URI scheme only for this user's desktop."""
    import shutil
    import re
    if not re.fullmatch(r"[0-9a-f]{32}", token):
        raise ValueError("Invalid registry ID")
    import subprocess
    if not all(os.access(p, os.X_OK) for p in (opener.CODEIVE, opener.IVE)):
        raise FileNotFoundError("Sireum IVE and CodeIVE are required")
    store = opener.STORE
    store.mkdir(parents=True, exist_ok=True, mode=0o700)
    script = store / "opener.py"
    source = Path(opener.__file__)
    if not script.exists():
        shutil.copyfile(source, script)
    elif script.read_bytes() != source.read_bytes():
        raise FileExistsError("Review the installed opener before upgrading it")
    app = store.parent / "applications" / "inspecta-evidence.desktop"
    entry = f"""[Desktop Entry]
Type=Application
Name=INSPECTA Evidence
NoDisplay=true
Terminal=false
Exec=/usr/bin/python3 -I "{script}" %u
MimeType=x-scheme-handler/scp-evidence;
"""
    app.parent.mkdir(parents=True, exist_ok=True)
    if not app.exists():
        with app.open("x") as stream:
            stream.write(entry)
    elif app.read_text() != entry:
        raise FileExistsError(app)
    with (store / (token + ".json")).open("x") as stream:
        json.dump(registry, stream)
    subprocess.run(["desktop-file-validate", str(app)], check=True)
    subprocess.run(["update-desktop-database", str(app.parent)], check=True)
