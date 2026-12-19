"""Build six linked study views. Write into a new directory under the project."""
import argparse
import json
import os
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from inspecta_scp.reporting import desktop, export, opener
from sng_report import ROOT, STUDY


def generate(out, rates=None):
    import experiment_accounting as accounting
    import isolette, producer, sng_views
    cases = {
        'SNG': ('SNG', sng_views.build(), STUDY / 'continuation2/runtime20/report/requirements-coverage/REPORT.md'),
        'Isolette': ('Isolette', isolette.build(), Path('experiments eval/isolette_report_2026-11-06/report.odt')),
        'Producer': ('Producer–Consumer', producer.build(), Path('experiments eval/producer_consumer_report_2026-11-06/REPORT.md')),
    }
    out = out.resolve()
    if ROOT not in out.parents:
        raise ValueError('Select a fresh directory within this checkout')
    out.mkdir(parents=True)
    tables = accounting.build(rates)
    accounting.save(out/"accounting",tables)
    registrations = []
    for stem, (label, views, study) in cases.items():
        folders = {}
        for doc in views:
            for section in doc['sections']:
                for row in section['rows']:
                    for link in row.get('links', []):
                        path = ROOT / link['href']
                        if path.suffix in opener.CODE:
                            folders.setdefault(path.parent, f'{len(folders)+1:02} · {link["label"]}')
        workspace = out / (stem + '.code-workspace')
        workspace.write_text(json.dumps(dict(
            folders=[dict(name=name, path=os.path.relpath(path, out)) for path, name in folders.items()],
            settings={'files.readonlyInclude': {'**/*': True}, 'files.exclude': {'**/target': True}}),
            ensure_ascii=False, indent=2))
        for i, doc in enumerate(views):
            accounting.attach(doc,stem,tables[stem],out)
            suffix = '-learning.html' if i else '.html'
            target = out / (stem + suffix)
            nav = dict(current=target.name, cases=[(data[0], key+suffix) for key,data in cases.items()],
                       modes=[('K vs K+', stem+'-learning.html'), ('Original Resources vs K+', stem+'.html')])
            source = STUDY / 'report/final/REPORT.md' if stem=='SNG' and i else study
            registration = desktop.build(doc, target, root=ROOT, workspace=workspace, navigation=nav, study=source)
            registrations.append(registration)
            target.with_suffix('.json').write_text(json.dumps(doc, ensure_ascii=False, indent=2))
            export(doc, target.with_suffix('.odt'), root=ROOT)
            print(target.name, len(registration[1]['actions']), 'editor actions')
    (out/'index.html').write_text('<!doctype html><title>Studies</title><meta http-equiv="refresh" content="0;url=SNG-learning.html"><a href="SNG-learning.html">Study dashboard</a>')
    with ZipFile(out/'Reporting_library.zip','x',ZIP_DEFLATED) as bundle:
        for pattern in ['.agents/skills/experiment-accounting/**/*','inspecta_scp/reporting/*','examples/*.py','examples/astra-standard-*.json','tests/test_reporting*.py']:
            for path in (ROOT/'workbench').glob(pattern):
                if path.is_file():
                    bundle.write(path, path.relative_to(ROOT))
    return registrations


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--install', action='store_true', help='Enable editor URLs for this user')
    parser.add_argument('--rates', type=Path, help='Dated price card for a single model and tier')
    args = parser.parse_args()
    for token, registry in generate(args.output,json.loads(args.rates.read_text()) if args.rates else None):
        if args.install:
            desktop.install(token, registry)
