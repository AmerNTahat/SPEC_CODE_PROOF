"""Small standalone ODF 1.3 writer for landscape evidence tables."""
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
from . import STATUS

_NS = {k: "urn:oasis:names:tc:opendocument:xmlns:" + v + ":1.0" for k, v in {
    "office": "office", "text": "text", "table": "table", "style": "style",
    "fo": "xsl-fo-compatible", "manifest": "manifest"}.items()}
_NS["xlink"] = "http://www.w3.org/1999/xlink"
_MIME = "application/vnd.oasis.opendocument.text"


def _tag(key):
    ns, name = key.split(":")
    return "{" + _NS[ns] + "}" + name


def _add(parent, key, text=None, **attrs):
    node = ET.SubElement(parent, _tag(key), {_tag(k.replace("__", ":").replace("_", "-")): str(v)
                                            for k, v in attrs.items()})
    node.text = text
    return node


def _root(kind):
    return ET.Element(_tag("office:document-" + kind), {_tag("office:version"): "1.3"})


def _styles():
    root = _root("styles")
    styles = _add(root, "office:styles")
    for name, size, color in [("Title", 18, "#17365d"), ("Heading", 13, "#17365d"),
                              ("Body", 10, "#142f48"), ("Label", 10, "#08695e")]:
        options = {"style__master_page_name": "Report"} if name == "Title" else {}
        style = _add(styles, "style:style", style__name=name, style__family="paragraph", **options)
        _add(style, "style:paragraph-properties", fo__margin_top="0.08cm", fo__margin_bottom="0.12cm",
             fo__keep_with_next="always" if name in ("Title", "Heading") else "auto")
        _add(style, "style:text-properties", fo__font_family="Liberation Sans",
             fo__font_size=f"{size}pt", fo__color=color, fo__font_weight="normal" if name == "Body" else "bold")
    auto = _add(root, "office:automatic-styles")
    layout = _add(auto, "style:page-layout", style__name="Landscape")
    _add(layout, "style:page-layout-properties", fo__page_width="29.7cm", fo__page_height="21cm",
         style__print_orientation="landscape", fo__margin="1.2cm")
    pages = _add(root, "office:master-styles")
    page = _add(pages, "style:master-page", style__name="Report", style__page_layout_name="Landscape")
    footer = _add(_add(page, "style:footer"), "text:p", "INSPECTA–SCP    /    ")
    _add(footer, "text:page-number", "1", text__select_page="current")
    return root


def _para(parent, text, style="Body"):
    return _add(parent, "text:p", text, text__style_name=style)


def _table(body, name, labels, rows):
    table = _add(body, "table:table", table__name=name)
    for col in range(len(labels)):
        style = f"Col{col}" if len(labels) == 4 else "Equal"
        _add(table, "table:table-column", table__style_name=style)
    head = _add(table, "table:table-header-rows")
    for i, values in enumerate([labels, *rows]):
        row = _add(head if i == 0 else table, "table:table-row", table__style_name="Row")
        for value in values:
            cell = _add(row, "table:table-cell", table__style_name="Head" if i == 0 else "Cell",
                        office__value_type="string")
            if isinstance(value, dict):
                _para(cell, STATUS[value["status"]], "Label")
                if value.get("english"):
                    _para(cell, value["english"])
                _para(cell, value["detail"])
                links = value.get("links", [])
                if links:
                    paragraph = _para(cell, None)
                    for n, link in enumerate(links):
                        anchor = _add(paragraph, "text:a", link["label"],
                                      xlink__href=link["href"], xlink__type="simple")
                        if n + 1 < len(links):
                            anchor.tail = "  ·  "
            else:
                _para(cell, str(value), "Body" if i else "Label")


def render(doc):
    root = _root("content")
    auto = _add(root, "office:automatic-styles")
    for name, width in {"Col0": 15, "Col1": 20, "Col2": 20, "Col3": 45, "Equal": 1}.items():
        column = _add(auto, "style:style", style__name=name, style__family="table-column")
        _add(column, "style:table-column-properties", style__rel_column_width=f"{width}*")
    for name, bg in (("Head", "#e6eef7"), ("Cell", "#ffffff")):
        style = _add(auto, "style:style", style__name=name, style__family="table-cell")
        _add(style, "style:table-cell-properties", fo__background_color=bg, fo__padding="0.13cm",
             fo__border="0.5pt solid #bdcfde", style__vertical_align="top")
    row = _add(auto, "style:style", style__name="Row", style__family="table-row")
    _add(row, "style:table-row-properties", fo__keep_together="always")
    body = _add(_add(root, "office:body"), "office:text")
    _para(body, doc["title"], "Title")
    _para(body, doc["subtitle"], "Label")
    _para(body, doc["summary"])
    if doc.get("metrics"):
        _table(body, "Summary", ["Measure", "Result", "Scope"],
               [(m["label"], m["value"], m["note"]) for m in doc["metrics"]])
    names = [doc["baseline_label"], doc["candidate_label"]]
    for i, chart in enumerate(doc.get("charts", [])):
        _para(body, chart["title"], "Heading")
        _table(body, f"Counts{i}", ["Measure", *chart.get("names",names)],
               zip(chart["labels"], chart["golden"], chart["candidate"]))
        _para(body, chart["note"])
    for i, section in enumerate(doc["sections"]):
        _para(body, section["title"], "Heading")
        _para(body, section["description"])
        _table(body, f"Evidence{i}", ["Property", *names, "Finding and evidence"],
               [(r["label"], r["golden"], r["candidate"], r) for r in section["rows"]])
    for i, item in enumerate(doc.get("accounting", [])):
        _para(body, item["title"], "Heading")
        _table(body, f"Accounting{i}", item["headers"], item["rows"])
        _para(body, item["note"])
    manifest = ET.Element(_tag("manifest:manifest"), {_tag("manifest:version"): "1.3"})
    for path, mime in [("/", _MIME), ("content.xml", "text/xml"), ("styles.xml", "text/xml")]:
        _add(manifest, "manifest:file-entry", manifest__full_path=path, manifest__media_type=mime)
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("mimetype", _MIME, compress_type=ZIP_STORED)
        for path, element in [("content.xml", root), ("styles.xml", _styles()),
                              ("META-INF/manifest.xml", manifest)]:
            archive.writestr(path, ET.tostring(element, encoding="utf-8", xml_declaration=True))
    return output.getvalue()
