"""Render a comparison from local, structured evidence without running the Workbench."""
from copy import deepcopy
import os
from pathlib import Path
from urllib.parse import quote
import re

STATUS = {"match": "Match", "extended": "Extended", "open": "Open", "different": "Different",
          "verified": "Verified", "approved": "Approved"}


def _text(value, field):
    if (not isinstance(value, str) or not value.strip()
            or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]', value)):
        raise ValueError(f"Invalid text in {field}")
    return value


def _fields(record, *names):
    if not isinstance(record, dict):
        raise ValueError("Expected an object")
    for name in names:
        _text(record.get(name), name)


def _items(record, field, required=False):
    items = record.get(field, [])
    if not isinstance(items, list) or (required and not items):
        raise ValueError(f"Invalid list in {field}")
    return items


def _prepare(data, root, destination):
    doc = deepcopy(data)
    _fields(doc, "title", "subtitle", "summary")
    doc.setdefault("baseline_label", "Golden")
    doc.setdefault("candidate_label", "K+")
    _fields(doc, "baseline_label", "candidate_label")
    for metric in _items(doc, "metrics"):
        _fields(metric, "label", "value", "note")
    for chart in _items(doc, "charts"):
        _fields(chart, "title", "note")
        labels = _items(chart, "labels", True)
        for label in labels:
            _text(label, "chart label")
        for key in ("golden", "candidate"):
            series = _items(chart, key, True)
            if len(series) != len(labels) or any(type(v) is not int or v < 0 for v in series):
                raise ValueError(f"Expected one nonnegative integer per label in {key}")
    for section in _items(doc, "sections", True):
        _fields(section, "title", "description")
        for row in _items(section, "rows", True):
            _fields(row, "label", "golden", "candidate", "detail", "status")
            if "english" in row:
                _fields(row, "english")
            if row["status"] not in STATUS:
                raise ValueError(f"Unknown status {row['status']}")
            for item in _items(row, "links"):
                _fields(item, "label", "href")
                ref = Path(item["href"])
                if ref.is_absolute() or ".." in ref.parts or ":" in str(ref) or "\\" in str(ref):
                    raise ValueError(f"Expected project-relative path: {ref}")
                file = (root / ref).resolve(strict=True)
                if not file.is_relative_to(root) or not file.is_file():
                    raise ValueError(f"Invalid evidence path: {ref}")
                item["href"] = quote(Path(os.path.relpath(file, destination)).as_posix())
    return doc


def export(data: dict, output: Path, *, root: Path) -> Path:
    """Write a new .html or .odt file. Resolve evidence relative to root."""
    output = Path(output).absolute()
    parent = output.parent.resolve()
    doc = _prepare(data, Path(root).resolve(strict=True), parent)
    if output.suffix == ".html":
        from .web import render
        content = render(doc).encode("utf-8")
    elif output.suffix == ".odt":
        from .writer import render
        content = render(doc)
    else:
        raise ValueError("Use .html or .odt")
    parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        stream.write(content)
    return output
