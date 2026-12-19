"""Build the full study sections for each archived development checkpoint."""
import csv
import json
from pathlib import Path
from inspecta_scp.reporting import desktop, opener
from evidence import save_registry


def present(doc, target, root, workspace, account):
    here = Path(__file__).resolve().parent
    name = target.stem
    iso = name.startswith('Isolette')
    rust = iso and '0923' in name
    producer = name.startswith('Producer')
    reference = name.endswith('original') or producer or name=='SNG-first'
    left = 'Original resources' if reference else doc['baseline_label']
    right = doc['candidate_label']
    doc['baseline_label'] = left
    groups = json.loads((here/'sources.json').read_text())
    study = account.isolette.STUDY
    proof = Path('reports/demo/isolette-rust')
    first = Path('experiments eval/sng_paired_preparation_2026-11-06')
    pair = first/'report'
    historical = account.producer.CASE/'phases/historical/REPORT.md'
    sections, tables = [], []

    def section(title, description):
        sections.append(dict(title=title,description=description,rows=[]))

    def row(label, before, after, detail, *links, status='extended'):
        sections[-1]['rows'].append(dict(label=label,golden=before,candidate=after,
            detail=detail,status=status,links=[dict(label=n,href=str(p)) for n,p in links]))

    def table(title, headers, rows, note):
        tables.append(dict(title=title,headers=headers,rows=rows,note=note))

    def models(key):
        result={}
        for item in groups[key]:
            path=Path(item['href'])
            if opener.fingerprint(root/path)!=item['sha256']:
                raise ValueError(path)
            result[path.name]=path
        return result

    if iso:
        ids=['isolette_20260922_original_english','isolette_20260922_revised_architecture',
             'isolette_postcutoff_rust_microkit_development']
        baseline=models(ids[int(rust)])
        candidate=models(ids[int(rust)+1])
        original=account.isolette.ORIGINAL.parent
        record=study/('phase_r.txt' if rust else 'phase_h2.txt')
        doc['summary']=('The September 23 team extended the revised model with contracts and Rust code. All 11 components passed their proof and test checks, and the Microkit image built successfully.' if rust else
            'On September 22 the team added architecture requirements to the original English. The revised model passed the structural checks and matched the approved comparison graph.')
        doc['subtitle']='Isolette · Rust and Microkit' if rust else 'Isolette · JVM model checks'
    elif producer:
        candidate=models('PC-historical-refined')
        original=account.producer.GOLD.parent
        record=historical
    else:
        baseline=models('SNG-1-K')
        candidate=models('SNG-1-K+')
        original=account.sng_views.GOLD/'sysmlv2/sng'
        record=pair/'REPORT.md'
    if reference:
        baseline={n:original/n for n in candidate}
    if set(baseline)!=set(candidate):
        raise ValueError('Source file sets differ')
    sizes=[account.model_lines(root,v.values()) for v in (baseline,candidate)]
    section('Model comparison',f'{left} on the left · {right} on the right. Expand a file to inspect the two revisions.')
    for filename in sorted(candidate,key=lambda x:(x not in ('Regulate.sysml','SNG_Software.sysml'),x)):
        a,b=baseline[filename],candidate[filename]
        changed=(root/a).read_bytes()!=(root/b).read_bytes()
        counts=[account.model_lines(root,[f]) for f in (a,b)]
        row(filename,*[f'{v[1]:,} lines · {v[2]} GUMBO' for v in counts],
            'The source changed. Compare opens the two files side by side.' if changed else 'The two files have identical contents.',
            (left,a),(right,b),status='different' if changed else 'match')
    section('Inputs and knowledge','The selected run used these requirements and engineering resources.')
    if iso:
        row('English requirements','Reference model' if reference else ('Revised English' if rust else 'FAA A.5.1 extract'),
            'Revised English','The owner approved four architecture clauses derived from the reference, including one thread per process.',
            ('FAA extract',account.isolette.ENGLISH),('Supplied revised context',account.isolette.REVISED))
        if rust:
            row('Engineering decisions','Model revision' if not reference else 'Reference source','Approved input assumptions',
                'The team specified ordered, bounded inputs and gave initialization timeout priority. The reviewed scope excludes the physical operator.',
                ('September development record',record),('System boundary',proof/'SYSTEM_BOUNDARY_ENVIRONMENT.md'))
        else:
            row('Architectural guidance','Reference source' if reference else 'Draft rule context','Reviewed structure',
                'The team used Monitor as an example and reconstructed the Regulator. The graph comparison used an approved port adaptation.',
                ('Initial development',study/'phase_h1.txt'),('Architecture revision',record))
    elif producer:
        row('English requirements','KSU example','Transcribed English','The team transcribed architecture, payload ranges, initialization and timing from the example.',
            ('English input',account.isolette.OFF/'inputs/producer_consumer/generator/english.txt'),('Reconstruction report',historical))
        row('Configuration','ProdCons.sysml','Slang / JVM','The September reconstruction used the KSU periodic Producer/Consumer model.',
            ('KSU model',account.producer.GOLD),('Study record',record))
    else:
        row('English requirements','Reference source' if reference else 'Original English','Original English',
            'Both arms used the same English requirements, ordinary workflow guides and libraries.',
            ('Supplied requirements',first/'context-proposal/common/english/requirements.md'))
        row('Additional guidance','Original model' if reference else 'Ordinary workflow','11 retained entries and design supplement',
            'Only K+ received the approved supplement in the first comparison. The later shared-supplement pair has its own dated view.',
            ('Supplement',first/'DESIGN_SUPPLEMENT_PROPOSAL.md'),('Experiment record',record))
    section('Verification and execution','Each result identifies the stage and the unit checked.')
    base='Reference source' if reference else 'Model stage'
    if rust:
        row('Component proofs',base,'11 of 11 pairs passed','Verus verified 115 target units. The contract review counted 62 named conditional obligations. These counts use different units.',
            ('Verifier and test output',proof/'verification-timeout-and-unavailable.json'),('Rust report',record),status='verified')
        row('Rust tests',base,'52 passed','29 GumboX tests and 23 other Rust tests passed.',
            ('Component checks',proof/'verification-timeout-and-unavailable.json'),status='verified')
        row('Microkit image and QEMU',base,'Build passed','The build took 69.405 seconds. The 20.008-second QEMU command included startup and showed compute activity.',
            ('Runtime record',proof/'isolette-timeout-runtime-cached.json'),status='verified')
        row('Experimental system verification','Separate strengthened model','5 of 7 conditions proved',
            'The initialization guarantees did not establish the input bounds. The end of the cycle lacked the assertion needed for the next cycle. These findings concern the experimental system proof.',
            ('Diagnosis',proof/'SYSTEM_ORDERING_DIAGNOSIS.md'),('Verus log',proof/'system-verification-unique-aliases.log'),status='open')
        stages=[['Component proof and test pairs','11 / 11'],['Target Verus units','115 verified'],['Conditional obligations','62'],['Rust tests','29 GumboX + 23 other'],['Separate system experiment','5 verified · 2 errors']]
        costs=[['Rust continuation','Inherited work','0 new model calls at final check'],['Image build','69.405 s','Command duration'],['QEMU','20.008 s','Includes startup']]
        accounting=[('September Rust report',record),('Build and observation',proof/'isolette-timeout-runtime-cached.json')]
    elif iso:
        row('Model checkpoint','Reference source' if reference else 'Passed on attempt 5','Passed',
            'The tool parsed and type-checked the model, then captured the architecture. The initial phase retained six dependent attempts.',
            ('First phase',study/'phase_h1.txt'),('Revised phase',record),status='verified')
        row('Directed graph','Approved reference' if reference else 'Initial development','Matched',
            'The revised comparison covered 1,162 vertices and 3,164 directed edges under the approved port adaptation.',('Graph result',record),status='verified')
        stages=[['Parse and type check','Passed'],['Architecture capture','Passed'],['Directed graph','1,162 vertices · 3,164 edges']]
        costs=[['Initial phase through first pass','188,658','Five attempts'],['Initial development total','241,477','Includes the first five attempts'],['Revised English','73,865','One metered generation and a separate unmetered timeout']]
        accounting=[('Original development',study/'phase_h1.txt'),('Revision',record)]
    elif producer:
        row('JVM model checkpoint',base,'4 of 4 passed','Parsing and typing, JVM generation, integration and architecture capture passed.',('Phase report',record),status='verified')
        row('Directed graph','KSU model','Matched','The comparison covered 15 vertices and 32 edges.',('Graph result',record),status='verified')
        stages=[['JVM model checks','4 / 4'],['Graph','15 vertices · 32 edges']]
        costs=[['Generation and repair','242,186','Nine calls'],['English preparation','15,169','Separate work'],['Combined historical usage','257,355','Includes both rows']]
        accounting=[('Historical report',record)]
    else:
        checks=pair/'per_configuration.csv'
        row('Microkit model checks',base if reference else 'Repair limit','4 passed',
            'The selected K+ candidate passed parsing and typing, Microkit generation, integration and architecture capture.',
            ('Configuration results',checks),status='verified')
        row('JVM generation',base if reference else 'Stopped before JVM','Passed',
            'K+ reached JVM generation on attempt 5. K stopped after six repairs.',
            ('Trial results',pair/'per_trial.csv'),status='verified')
        row('Connection implications',base if reference else '0','2 verified','These checks cover model connections at the first checkpoint.',('Trial record',pair/'per_trial.csv'))
        stages=[['K','Repair limit'],['K+','4 Microkit checks and JVM generation passed'],['K+ connection implications','2 verified']]
        with (root/pair/'per_trial.csv').open() as stream:
            costs=[[r['arm'],format(int(r['measured_tokens']),','),r['calls']+' calls'] for r in csv.DictReader(stream)]
        accounting=[('Trial costs',pair/'per_trial.csv'),('Individual calls',pair/'per_call.csv')]
    section('Accounting evidence','Expand each row for its source records and measurement scope.')
    for label,value,scope in costs:
        row(label,'Recorded interval' if rust else 'Worker usage',value,scope,*accounting)
    source_rows=[[label,*map(lambda n:format(n,','),v)] for label,v in zip((left,right),sizes)]
    table('Model source by revision',['Revision','Files','SysML lines','GUMBO lines','GUMBO blocks'],source_rows,'SysML totals include the embedded GUMBO regions.')
    if rust:
        inventory=account.read('reports/review/pldi2027-v48-assessment-2026-11-09/refined-source-role-table.json')['cases'][0]
        groups=inventory['compact_primary_groups']
        labels=account.read('reports/review/pldi2027-v48-assessment-2026-11-09/refined-source-role-table.json')['row_labels']
        table('Rust and Microkit source',['Role','Files','Lines'],[[labels[k],v['files'],format(v['code_lines'],',')] for k,v in groups.items()],
              '177 files contain 12,363 source lines. Rust accounts for 11,427 lines, including 2,485 lines in Verus regions.')
    table('Checks and outcomes',['Measure','Result'],stages,'Results cover the selected engineering stage.')
    table('Cost and completion',['Stage','Time or usage' if rust else 'Measured tokens','Scope'],costs,
          'The final Rust checkpoint reused earlier work.' if rust else 'Measured tokens include worker input and output.')
    doc.update(sections=sections,accounting=tables)
    doc['charts']=[dict(title='Model source by revision',labels=['SysML lines','GUMBO subset','GUMBO blocks'],
                        golden=sizes[0][1:],candidate=sizes[1][1:],note='Counts cover all selected model files.')]
    if reference and iso:
        doc['metrics']=[dict(label=k,value=f'{v[1]:,} lines',note=f'{v[0]} files · {v[2]} GUMBO lines') for k,v in zip((left,right),sizes)]
    from html import escape
    from inspecta_scp.reporting import web,preview
    reader=target.parent/'studies'/(target.stem+'.html')
    reader.parent.mkdir(exist_ok=True)
    body=preview.render(root/record)
    reader.write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <title>{escape(doc['title'])}</title><style>{web._asset('report.css')}</style>
        <main class="wrap reader"><a href="../{target.name}">Return to comparison</a>
        <h2>{escape(doc['title'])}</h2><article>{body}</article></main></html>''')
    nav=dict(current=target.name,cases=[],modes=[],study='studies/'+reader.name)
    token,registry=desktop.build(doc,target,root=root,workspace=workspace,navigation=nav)
    save_registry(target.parent,token,registry)

