"""Offline HTML. Keep all report content out of script and style contexts."""
from html import escape as esc
from pathlib import Path
from . import STATUS


def _asset(name):
    return Path(__file__).with_name(name).read_text(encoding="utf-8")


def _cost_overview(doc):
    tables = {t["title"]: t for t in doc.get("accounting", [])}
    if not {"Token accounting", "Task completion and productivity"} <= tables.keys():
        return ""
    prices = tables["Token accounting"]["rows"]
    results = tables["Task completion and productivity"]["rows"]
    cards = []
    for row, cost in zip(results, prices, strict=True):
        label, task, count = row[:3]
        done = count.split()[0]
        total = f"${float(cost[6]):,.2f}" if cost[6] != "—" else ("Unmetered" if cost[1]=="Unmetered" else "Unavailable")
        if task == "Running image":
            note = "Cumulative · includes model checkpoint"
        elif done.startswith("0/"):
            note = "No completed task · unit cost undefined"
        elif cost[7] == "—":
            note = "Cost per task unavailable"
        else:
            note = f"${float(cost[7]):,.2f} per completed task"
        cards.append(f'<div><span>{esc(label)} · {esc(task)} · {esc(done)}</span>'
                     f'<strong>{total}</strong><small>{note}</small></div>')
    return ('<aside class="costintro" aria-label="Estimated API costs"><b>Estimated API costs · K vs K+</b>'
            '<div>' + "".join(cards) + '</div></aside>')


def _chart(chart, names):
    if "names" in chart:
        names = [esc(label) for label in chart["names"]]
    maximum = max(1, *chart["golden"], *chart["candidate"])
    rows = []
    for label, left, right in zip(chart["labels"], chart["golden"], chart["candidate"]):
        bars = "".join(f'<div class="series s{i}"><span>{names[i]}</span>'
                       f'<meter min="0" max="{maximum}" value="{v}" aria-label="{esc(label)} {names[i]}"></meter>'
                       f'<strong>{v:,}</strong></div>' for i, v in enumerate((left, right)))
        rows.append(f'<div class="pair"><b>{esc(label)}</b>{bars}</div>')
    return (f'<figure><h2>{esc(chart["title"])}</h2><div class="bars">{"".join(rows)}</div>'
            f'<figcaption>{esc(chart["note"])}</figcaption></figure>')


def _actions(items):
    links = []
    for item in items:
        label = esc(item["label"])
        path = esc(item["path"])
        line = item.get("line", 1)
        editor = item["editor"]
        uri = item["source_uri"]
        compare = (f'<a class="compare" href="{item["diff_uri"]}">Compare ↗</a>'
                   if "diff_uri" in item else "")
        preview = f'<button class="preview" data-path="{path}" data-line="{line}" data-uri="{uri}" data-editor="{editor}">Preview</button>'
        target = f'<a href="{uri}" title="{editor} · {path}">{label} ↗</a>' if item["is_code"] else label
        if "html_uri" in item:
            target = f'<a href="{esc(item["html_uri"])}" target="_blank" rel="noopener">{label} · HTML ↗</a>'
        location = f" · L{line}" if "line" in item else ""
        links.append(f'<div class="artifact"><b>{target}</b><small>{esc(Path(path).name)}{location}</small>'
                     f'{preview}<a href="{uri}" title="{editor}">Open in IDE ↗</a>{compare}</div>')
    return "".join(links)


def _dialog(previews):
    templates = "".join(f'<template data-path="{esc(key)}">{body}</template>'
                        for key, body in previews.items())
    return f"""<dialog aria-labelledby="fileTitle"><div class="dialogHead"><b id="fileTitle"></b>
    <a id="sourceOpen">Open in IDE</a><button id="dismiss">Close</button></div>
    <div id="fileBody"></div></dialog>{templates}"""


def _row(row, index, local):
    status = row["status"]
    links = _actions(row.get("links", [])) if local else "".join(f'<a href="{esc(item["href"])}" target="_blank" rel="noopener noreferrer">'
                    f'{esc(item["label"])} ↗</a>' for item in row.get("links", []))
    english = f'<p class="english">{esc(row["english"])}</p>' if row.get("english") else ""
    return f"""<tbody data-status="{status}"><tr>
<th scope="row"><button class="disclose" aria-expanded="true" aria-controls="{index}">{esc(row['label'])}</button>{english}</th>
<td>{esc(row['golden'])}</td><td>{esc(row['candidate'])}</td>
<td><span class="tag {status}">{STATUS[status]}</span></td></tr>
<tr id="{index}" class="detail"><td colspan="4"><div>{esc(row['detail'])}</div><nav>{links}</nav></td></tr></tbody>"""


def _navigation(nav):
    if not nav:
        return ""
    def tabs(items, active, title):
        links = []
        for label, name in items:
            if Path(name).name != name or ":" in name or not name.endswith(".html"):
                raise ValueError("Expected a sibling HTML page")
            current = ' aria-current="page"' if name == active else ""
            links.append(f'<a href="{esc(name)}"{current}>{esc(label)}</a>')
        return f'<nav aria-label="{title}">' + "".join(links) + "</nav>"
    study = f'<a class="study" target="_blank" rel="noopener" href="{esc(nav["study"])}">Read study · HTML ↗</a>' if nav.get("study") else ""
    return ('<div class="switches">' + tabs(nav["cases"], nav["current"], "Study")
            + tabs(nav["modes"], nav["current"], "Comparison") + study + '</div>')


def render(doc, *, desktop=None, navigation=None):
    from .accounting import render as render_accounting, task_figure
    launcher = dialog = ""
    if desktop:
        workspace_uri, previews = desktop
        dialog = _dialog(previews)
        launcher = (f'<a class="workspace" href="{workspace_uri}">Open workspace ↗</a>'
                    '<p class="hint">Source links open the editor. Preview stays here. Compare opens the first source on the left.</p>')
    names = [esc(doc[k]) for k in ("baseline_label", "candidate_label")]
    metrics = "".join(f'<div><span>{esc(m["label"])}</span><strong>{esc(m["value"])}</strong>'
                      f'<small>{esc(m["note"])}</small></div>' for m in doc.get("metrics", []))
    charts = "".join(_chart(chart, names) for chart in doc.get("charts", []))
    charts = "".join(task_figure(c) for c in doc.get("task_charts", [])) + charts
    sections = []
    for i, section in enumerate(doc["sections"], 1):
        rows = "".join(_row(row, f"r{i}-{n}", bool(desktop)) for n, row in enumerate(section["rows"]))
        sections.append(f"""<section><h2><small>{i:02}</small> {esc(section['title'])}</h2>
<p>{esc(section['description'])}</p><div class="scroll"><table aria-label="{esc(section['title'])}">
<thead><tr><th>{"Original English" if section["rows"][0].get("english") else "Property"}</th><th>{names[0]}</th><th>{names[1]}</th><th>Finding</th></tr></thead>{rows}
</table></div></section>""")
    options = "".join(f'<option value="{k}">{v}</option>' for k, v in STATUS.items())
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(doc['title'])}{" · Evidence workspace" if desktop else ""}</title><style>{_asset('report.css')}</style></head>
<body><header><div class="wrap"><div class="brand">INSPECTA / SCP &nbsp; · &nbsp; ENGINEERING REVIEW</div>
<h1>{esc(doc['title'])}</h1><div>{esc(doc['subtitle'])}</div></div></header>
<main class="wrap">{_navigation(navigation)}{launcher}<p class="lead">{esc(doc['summary'])}</p><div class="metrics">{metrics}</div>
<div class="controls" hidden><input type="search" aria-label="Search report rows" placeholder="Search report rows">
<select aria-label="Filter findings"><option value="">All findings</option>{options}</select>
<button id="expand">Expand all</button><button id="plots" {'hidden' if not charts else ''} aria-expanded="false">Show charts</button>
<output aria-live="polite"></output></div><div id="charts">{charts}</div>
{''.join(sections)}{render_accounting(doc.get("accounting"),len(sections)+1)}<p id="empty" hidden>No matching rows. Clear the search or change the filter.</p>
<footer>INSPECTA / SCP · Local evidence review</footer></main>{dialog}<script>{_asset('report.js')}</script></body></html>"""
