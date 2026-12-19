"""Refresh the original six desktop views and link their continuation pages."""
from pathlib import Path
import json
import re
import shutil
import sys
from analysis import HERE, ROOT, build, account, ROLES
from inspecta_scp.reporting.accounting import render
from dates import add_history, selector

BASE = ROOT/'reports/review/studies-pricing-2026-12-16'
STUDIES = {'SNG':'sng','Isolette':'index','Producer':'producer'}


def refresh(out):
    if out.resolve().parent != HERE or out.exists():
        raise ValueError('Choose a fresh directory inside the draft')
    data = account.build()
    roles = account.read(ROLES)
    for i, stem in enumerate(('Isolette','Producer','SNG')):
        tables = data[stem]
        inventory = next(t for t in tables if t['title']=='Source lines by build')
        inventory['note'] = ('Totals include embedded contracts, executable code, proofs, tests and generators. '
                             'GUMBO and Verus are subsets. A dash marks a language outside the selected snapshot.')
        if stem == 'Isolette':
            files = roles['new_current_isolette_inventory']['files']
            _,lines,embedded,_ = account.model_lines(ROOT,[ROOT/f['path'] for f in files])
            row = inventory['rows'][1]
            row[:3] = ['Retained model and Scala inventory · 9 November', str(lines), str(embedded)]
            row[-1] = f"{lines+int(row[-2].replace(',','')):,}"
            inventory['note'] += ' The November inventory associates the model with its configured Scala project.'
        checks = next(t for t in tables if t['title']=='Requirements, verification and tests')
        if i < 2:
            checks['rows'].append(['Target Verus units', ['115 verified','14 verified'][i],
                                    ['September Phase R, eleven components.','Separate Rust resumption, two components.'][i]])
    out.mkdir()
    add_history(out,ROOT,HERE,account)
    account.save(out/'accounting',data)
    build(out/'continuation')
    shutil.copyfile(BASE/'index.html',out/'index.html')
    for stem, key in STUDIES.items():
        for suffix in ('','-learning'):
            name = stem+suffix
            for source in (BASE/(name+'-evidence')).glob('*.html'):
                dest = out/source.parent.name/source.name
                dest.parent.mkdir(exist_ok=True)
                dest.write_text(source.read_text().replace('href="../../../../','href="../../../../../'))
            text = (BASE/(name+'.html')).read_text()
            if stem=='Isolette':
                text=text.replace("get('select')","get('.controls select')").replace('class="switches">','class="switches">'+selector('Isolette-learning.html'))
            start = text.index('<details id="impact"')
            end = text.index('<p id="empty"',start)
            number = int(re.search(r'<small>(\d+)</small>',text[start:end])[1])
            panel = render(data[stem], number)
            panel += f'''<aside class="costintro"><b>Continuation and engineering impact</b>
            <p>Follow the repairs, inspect generated tests and compare the work completed at each stage.</p>
            <a href="continuation/{key}.html" target="_blank" rel="noopener">Explore detailed analysis ↗</a></aside>'''
            (out/(name+'.html')).write_text(text[:start]+panel+text[end:])
    from history import update
    update(out,ROOT,HERE,account)
    from extended import enhance
    enhance(out,ROOT)
    from accounting_compare import add_comparisons
    add_comparisons(out,ROOT)
    from preview_colors import apply_colors
    apply_colors(out)
    from browser_docs import route_documents
    route_documents(out,ROOT)
    print(out/'index.html')


if __name__=='__main__':
    refresh(HERE/(sys.argv[1] if len(sys.argv)>1 else 'dashboard'))

