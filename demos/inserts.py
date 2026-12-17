"""Bind the narrated CodeIVE and cost inserts to reviewed local evidence."""
import base64
import csv
from hashlib import sha256
from pathlib import Path


def verified(path, expected):
    content = path.read_bytes()
    if sha256(content).hexdigest() != expected:
        raise ValueError(f"Review the changed demo evidence at {path}")
    return content


def enrich(data, cue, dashboard, script):
    """Supply capture data without embedding images in the editable script."""
    if cue["view"] == "capture":
        if len(cue["panes"]) not in (1, 2):
            raise ValueError("Choose one editor capture or two panes")
        panes = []
        for pane in cue["panes"]:
            asset = data["captures"][pane["asset"]]
            path = Path(script).parent / "assets" / asset["name"]
            if path.name != asset["name"] or path.suffix != ".png":
                raise ValueError("Expected a local PNG capture")
            image = base64.b64encode(verified(path, asset["sha256"])).decode()
            panes.append(dict(pane, image=image))
        return dict(cue, panes=panes)
    if cue["view"] == "editor":
        ref = data["editor_capture"]
        path = Path(script).parent / "assets" / ref["name"]
        if path.name != ref["name"] or path.suffix != ".png":
            raise ValueError("Expected a local PNG capture")
        blob = verified(path, ref["sha256"])
        return dict(cue, image=base64.b64encode(blob).decode())
    if cue["view"] == "budget":
        content = verified(Path(dashboard) / "accounting/SNG.csv", data["accounting_sha256"])
        rows = list(csv.reader(content.decode("utf-8-sig").splitlines()))
        result = []
        for label in ("K", "K+"):
            usage, = [r for r in rows if len(r) == 8 and r[0] == label and r[1] == "gpt-6-astra"]
            task, = [r for r in rows if len(r) == 8 and r[:2] == [label, "Model"]]
            if usage[5] != task[6]:
                raise ValueError("Token totals differ across accounting records")
            result.append([label, task[2].split()[0], usage[5], f"${float(usage[6]):.2f}",
                           "∞  ·  outside budget" if task[2].startswith("0/") else f"${float(usage[7]):.2f}"])
        return dict(cue, costs=result)
    return cue
