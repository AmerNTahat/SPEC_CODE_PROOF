"""Select dated study records while keeping the comparison and evidence controls visible."""
import json
import re
from pathlib import Path
from html import escape
from inspecta_scp.reporting import desktop,opener
from snapshot import present
from dates import DATES
from layout import arrange

HISTORY = {
 'Isolette':[
    (DATES[0][1], 'Isolette-0922', 'Isolette-0922-original', 'Original English vs revised English. September records track successive revisions.'),
    (DATES[1][1], 'Isolette-0923', 'Isolette-0923-original', 'Revised model vs Rust continuation. The implementation inherits the September model.'),
    (DATES[2][1], 'Isolette-learning','Isolette','K is the OFF run. The assisted repair used rulebook 7, prior experience and the stopped candidate. This is a continuation.')],
 'Producer':[
    ('22 Sep 2026 · JVM development','Producer-0922',None,'Original KSU source vs September reconstruction. This record covers one development history.'),
    ('5 Nov 2026 · Matched JVM pair','Producer-learning','Producer','K0 is the baseline. Both runs received the same English, 15 libraries and nine KSU guides. K+ also received nine retained entries.')],
 'SNG':[
    ('6 Nov 2026 · First pair','SNG-first-learning','SNG-first','K is the baseline. K+ received retained guidance and an additional design supplement.'),
    ('6 Nov 2026 · Shared supplement','SNG-learning','SNG','Both runs received the same English and design supplement. K+ also used prior SNG experience.')]}
DETAIL = {'SNG':'sng','Producer':'producer','Isolette':'index'}


def extra(out,root,here,account):
    files=json.loads((here/'sources.json').read_text())
    for key,learning in [('Producer-0922',False),('SNG-first-learning',True),('SNG-first',False)]:
        pc = key.startswith('Producer')
        left = 'K' if learning else 'Original resources'
        right = 'September reconstruction' if pc else 'K+'
        title = 'Producer/Consumer · 22 September' if pc else 'SNG · 6 November · First pair'
        ref = account.producer.GOLD if pc else account.sng_views.GOLD/'sysmlv2/sng/SNG_Software.sysml'
        def model(group):
            result={}
            for item in files[group]:
                path=Path(item['href'])
                if opener.fingerprint(root/path)!=item['sha256']:
                    raise ValueError(path)
                result[path.name]=path
            return result
        before=model('SNG-1-K') if learning else {ref.name:ref}
        after=model('PC-historical-refined' if pc else 'SNG-1-K+')
        if not learning:
            after={ref.name:after[ref.name]}
        counts=[account.model_lines(root,x.values()) for x in (before,after)]
        rows=[]
        for name,path in before.items():
            other=after[name]
            same=opener.fingerprint(root/path)==opener.fingerprint(root/other)
            rows.append(dict(label=name,golden=left,candidate=right,status='match' if same else 'different',
                             detail='Matching file contents.' if same else 'Compare the two recorded source files side by side.',
                             links=[dict(label=left,href=str(path)),dict(label=right,href=str(other))]))
        record=account.producer.CASE/'phases/historical/REPORT.md' if pc else Path('experiments eval/sng_paired_preparation_2026-11-06/report/per_trial.csv')
        rows.append(dict(label='Measured worker tokens',golden='387,144' if learning else 'Reference source',
                         candidate='242,186' if pc else '397,520',status='extended',detail='Generation and repair through the model checkpoint or stop.',
                         links=[dict(label='Experiment record',href=str(record))]))
        summary=('The September reconstruction passed four JVM model checks and the directed graph comparison.' if pc else
                 'K exhausted six repairs. K+ passed the model checkpoint after five repairs. The design supplement differed between runs.')
        doc=dict(title=title,subtitle=left+' vs '+right,summary=summary,baseline_label=left,candidate_label=right,
                 metrics=[dict(label=label,value=str(v[1]),note=f'{v[0]} selected model files · {v[2]} GUMBO lines') for label,v in zip([left,right],counts)],
                 charts=[dict(title='Selected model files',labels=['SysML lines','GUMBO subset'],golden=counts[0][1:3],candidate=counts[1][1:3],note='GUMBO lines form part of the model total.')],
                 sections=[dict(title='Recorded comparison',description='Expand a row to inspect its evidence.',rows=rows)])
        workspace=out/(key+'.code-workspace')
        workspace.write_text(json.dumps(dict(folders=[dict(path=str(root/p)) for p in sorted({x.parent for x in [*before.values(),*after.values()]})],settings={'files.readonlyInclude':{'**/*':True}})))
        present(doc,out/(key+'.html'),root,workspace,account)


def update(out,root,here,account):
    extra(out,root,here,account)
    files=json.loads((here/'sources.json').read_text())
    for stamp,group,label in [('0922','isolette_20260922_revised_architecture','Revised model'),('0923','isolette_postcutoff_rust_microkit_development','Rust continuation')]:
        source=account.isolette.ORIGINAL
        item=next(f for f in files[group] if f['href'].endswith('/Regulate.sysml'))
        paths=[source,Path(item['href'])]
        if opener.fingerprint(root/paths[1])!=item['sha256']:raise ValueError(group)
        counts=[account.model_lines(root,[root/path]) for path in paths]
        names=['Original reference',label]
        row=dict(label='Regulate.sysml',golden=f'{counts[0][1]} lines',candidate=f'{counts[1][1]} lines',
                 status='different' if (root/source).read_bytes()!=(root/paths[1]).read_bytes() else 'match',
                 detail='Compare opens the reference on the left and the selected September file on the right.',
                 links=[dict(label=n,href=str(path)) for n,path in zip(names,paths)])
        doc=dict(title='Isolette · '+stamp[2:]+' September 2026',subtitle='Regulator source comparison',
                 summary='This comparison covers the Regulate.sysml file. The original reference is the local Isolette model. Compare with previous shows the recorded development results.',
                 baseline_label=names[0],candidate_label=label,
                 metrics=[dict(label=n,value=str(v[1])+' lines',note=f'{v[2]} GUMBO lines included') for n,v in zip(names,counts)],
                 charts=[dict(title='Regulator file',labels=['Source lines','GUMBO subset'],golden=counts[0][1:3],candidate=counts[1][1:3],note='Each column describes the selected regulator file.')],
                 sections=[dict(title='Original resources',description='Expand the source row to inspect both files.',rows=[row])])
        present(doc,out/f'Isolette-{stamp}-original.html',root,out/'September.code-workspace',account)
    for study,dates in HISTORY.items():
        for date,primary,reference,note in dates:
            for key in [primary,reference]:
                if not key: continue
                file=out/(key+'.html')
                html=file.read_text().replace("get('select')","get('.controls select')")
                def link(target,label):
                    current=' aria-current="page"' if target==key else ''
                    return f'<a href="{target}.html"{current}>{escape(label)}</a>'
                options=''.join(f'<option value="{(b if key==reference and b else a)}.html" {"selected" if primary==a else ""}>{label}</option>' for label,a,b,_ in dates)
                tabs=''.join(link(key if s==study else (s if key==reference else s+'-learning'),s.replace('Producer','Producer–Consumer')) for s in ['SNG','Isolette','Producer'])
                if primary.startswith('Isolette-09'):
                    modes=link(primary,'Compare with previous')+link(reference,'Compare with original')
                    current='22 September revised model' if '0922' in key else '23 September Rust continuation'
                    prior='22 September first model' if '0922' in key else '22 September revised model'
                    note2=('Left · '+('Isolette reference model' if key==reference else prior)+' / Right · '+current+'.')
                elif reference:
                    modes=(link(primary,'OFF vs assisted')+link(reference,'Original vs assisted') if study=='Isolette' else link(primary,'K vs K+')+link(reference,'Original Resources vs K+'))
                    note2=note+(' The left column shows the reference source.' if key==reference else '')
                else:
                    modes=link(primary,'Compare with original')
                    note2=note
                reader=re.search(r'<a class="study".*?</a>',html)
                nav=f'''<div class="switches"><nav aria-label="Study">{tabs}</nav>
                <label>Recorded date <select onchange="location.href=this.value">{options}</select></label>
                <nav aria-label="Comparison">{modes}</nav>{reader[0] if reader else ''}</div>
                <p class="hint">{escape(note2)} <a target="_blank" rel="noopener" href="continuation/{DETAIL[study]}.html">Full evolution ↗</a></p>'''
                html=re.sub('<div class="switches">.*?</div>','',html,count=1,flags=re.S)
                html=html.replace('<main class="wrap">','<main class="wrap">'+nav)
                if 'continuation/' not in html.split('<footer>')[0].split('Full evolution ↗')[-1]:
                    html=html.replace('<footer>',f'<p><a href="continuation/{DETAIL[study]}.html" target="_blank" rel="noopener">Explore detailed analysis ↗</a></p><footer>')
                html=arrange(html,key,primary,reference)
                file.write_text(html.replace('</style>','.switches span[aria-disabled]{padding:7px 10px;color:#52687d;font-size:14px}.switches select{max-width:100%}</style>',1))


    from return_links import connect
    connect(out,HISTORY,DETAIL)
