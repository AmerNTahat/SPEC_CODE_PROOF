"""Build three linked study views from archived workbench records."""
import csv
import json
from pathlib import Path
import sys
from dashboard import Page, h
from charts import timeline, compare, composition

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(HERE/'examples')]
import experiment_accounting as account

ROLES = 'reports/review/pldi2027-v48-assessment-2026-11-09/refined-source-role-table.json'
AUDIT = 'reports/review/pldi2027-next-revision-2026-11-08/case-accounting-and-review-audit.json'
RUST = Path('reports/demo/isolette-rust')
TABS = {'index':'Isolette', 'producer':'Producer/Consumer', 'sng':'SNG'}
TITLES = ['Isolette', 'Producer/Consumer', 'Simple Network Guard']
SUMMARY = [
    'The September work extended the model to Rust and Microkit. In November, an assisted repair reused the candidate that reached the repair limit. It passed the structural checks and failed the graph comparison.',
    'K+ passed all five JVM model checks. A provider interruption stopped K0 during repair. The Rust and Microkit results come from a separate September resumption.',
    'With the same design supplement, K stopped after six repairs. K+ passed five checks and continued from a 187-line model to a 202-line model, component proofs, tests and a running Microkit image.']
PHASES = [
    [('Original English',0),('Revised English',1),('OFF pilot',2),('Corrected OFF',3),('Assisted repair',4),('Rust / Microkit',5)],
    [('Refined JVM','PC-historical-refined'),('Corrected OFF','PC-OFF-corrected'),('Assisted repair','PC-assisted'),
     ('JVM · K0','PC-pair-K'),('JVM · K+','PC-pair-K+'),('Follow-up · K0','PC-followup-K'),('Rust resumption','PC-Rust-resumption')],
    [('First · K','SNG-1-K'),('First · K+','SNG-1-K+'),('Shared · K','SNG-2-K'),('Shared · K+','SNG-2-K+'),('K+ continuation','SNG-2-continuation-K+')]]
INPUTS = [
    [('Original and November OFF / assisted',0,0),('Revised and Rust continuation',1,0)],
    [('Historical reconstruction',6,0),('OFF and assisted',8,0),('JVM pair K0 and K+ and follow-up',10,0)],
    [('First pair K and K+',13,0),('First pair design supplement for K+',13,1),
     ('Shared pair K and K+ and continuation',15,0),('Shared design supplement',15,3)]]
SNAPSHOTS = [[(0,'Rust / Microkit'),(4,'Retained Scala project · 9 November')],[(3,'K+ · JVM generation'),(1,'Rust / Microkit resumption')],[(2,'K+ · Microkit and JVM')]]


def costs(page, i, model_refs):
    rows, links = [], []
    with account.STATS.open() as stream:
        for rec in csv.DictReader(stream):
            case = rec['case']
            if not case.startswith(('Isolette','Producer-Consumer','SNG')[i]) or rec['endpoint']=='Conditional obligations':
                continue
            if rec['condition']=='September continuation':
                continue
            label = rec['condition']
            if i == 2:
                label = ('First' if case=='SNG 1' else 'Shared')+' · '+label
            tokens = rec['context_tokens_measured']
            time = rec['wall_seconds'] or rec['other_time_seconds']
            basis = 'wall' if rec['wall_seconds'] else 'checks' if label=='Assisted' else 'calls + checks'
            rows.append([label, rec['completed']+'/'+rec['targets'], int(tokens) if tokens else 'Unmetered',
                         f'{float(time):,.2f} s · {basis}' if time else 'Usage only'])
            path = rec['source_from_project_root']
            if i==0:
                phase = {'September original':'h1','September revised':'h2','November pilot':'p','November OFF':'off','Assisted':'a'}[label]
                path = account.isolette.STUDY/f'phase_{phase}.txt'
            links.append(page.link(label+' · phase record',path)+page.link(label+' · accounting',account.STATS))
    matches = [{'September revised':1,'November pilot':2,'November OFF':3,'Assisted':4},
               {'K0':3,'K+':4,'K0 follow-up':5},
               {'First · K':0,'First · K+':1,'Shared · K':2,'Shared · K+':3}][i]
    for pos,row in enumerate(rows):
        if row[0] in matches:
            links[pos] += model_refs[matches[row[0]]]
    compare(page,rows,i)
    page.table('Model completion and cost', ['Run or phase','Checkpoints passed','Worker tokens','Recorded time'],rows,
        ['A checkpoint passes when the tool parses and type-checks the model and records its architecture. September original ends at first pass. Revised usage covers metered calls. Assisted time covers added checks.',
         'The checkpoint covers parsing and type checking, JVM generation, Logika integration, architecture capture and binding. K0 is the baseline. The two K0 rows show usage recorded before HTTP 429. K+ used retained guidance. The follow-up ran separately.',
         'The checkpoint covers parsing and type checking, JVM and Microkit generation, Logika integration and architecture capture. Only K+ received the extra design material in the first comparison. Both received it in the shared comparison. Worker tokens count input and output once.'][i],
        links)
    if i==2:
        base = ROOT/account.STUDY
        calls = base/'outputs/sng-K+'
        groups = [('Model checks',list(calls.glob('model-*/model_call.json'))),
                  ('Rejected test removal',[calls/'implementation-0/model_call.json']),
                  ('Model repair 6',[base/'continuation/outputs/model-repair-6/model_call.json']),
                  ('Implementation repair 7',[base/'continuation/outputs/implementation-repair-7/model_call.json'])]
        total, stages, refs = 0, [], []
        for label, files in groups:
            added = account.receipt_usage(files).total
            total += added
            stages.append([label,added,total])
            refs.append(''.join(page.link(f.parent.name,f) for f in sorted(files)))
        stages.append(['Repair 8 through observation',0,total])
        refs.append(page.link('Repair 8',account.REPAIR/'ENGINEERING_COMPLETION.json')+
                    page.link('Build and observation',account.RUN/'evaluation/RUNTIME_REVIEW.json'))
        elapsed = account.sng_endpoint()['elapsed_seconds']
        page.table('K+ continuation',['Stage','Added tokens','Cumulative tokens'],stages,
                   f'First readiness took {elapsed:,.2f} wall seconds from the K+ start, including approvals and pauses. The first row carries forward the model cost.', refs)


def models_and_links(page,i,audit):
    selected = json.loads((HERE/'sources.json').read_text())
    models, refs = [], []
    for label,key in PHASES[i]:
        files = selected[audit[key]['id'] if isinstance(key,int) else key]
        paths = [ROOT/x['href'] for x in files]
        models.append([label,*account.model_lines(ROOT,paths)])
        group = [['sept','sept','nov','nov','nov','sept'],['early','off','off','pair','pair','follow','rust'],['first','first','shared','shared','shared']][i][len(models)-1]
        refs.append(''.join(
            page.link(f.name,f,x['sha256'], (group,f.name)) for f,x in zip(paths,files)))
    return models,refs


def sources(page,i,roles,census,models,refs):
    page.table('Model evolution',['Phase','Files','SysML v2 lines','GUMBO lines','Blocks'],models,
               'SysML v2 totals include GUMBO. Compare shows changed files with the earlier revision or baseline on the left.',refs)
    with (ROOT/ROLES).with_name('refined-source-role-files.csv').open() as stream:
        inventory = list(csv.DictReader(stream))
    for idx,title in SNAPSHOTS[i]:
        case = roles['cases'][idx]
        count = census[case['id']]
        totals, parts, total_links, role_links = [], [], [], []
        def file_list(language, role=None):
            records = [r for r in inventory if r['case_id']==case['id'] and r['count_group']==language
                       and (role is None or r['role']==role)]
            expected = case['by_language'][language]
            expected = expected['roles'][role] if role else expected['total']
            if (len(records),sum(int(r['code_lines']) for r in records)) != (expected['files'],expected['code_lines']):
                raise ValueError((language,role))
            return ''.join(page.link(Path(r['path']).name+' · '+r['code_lines']+' lines',r['path'],r['sha256'])
                           for r in records)
        if idx==4:
            files = roles['new_current_isolette_inventory']['files']
            values = account.model_lines(ROOT,[ROOT/x['path'] for x in files])
            total_links.append(''.join(page.link(Path(x['path']).name,x['path'],x['sha256']) for x in files))
            totals.append(['Associated SysML v2',*values[:2],f'{values[2]} GUMBO lines'])
        for language,key,sub in [('SysML v2 + GUMBO','sysml_gumbo','gumbo'),('Rust + Verus','rust_verus','verus'),('Slang / Scala','scala',None)]:
            if language not in case['by_language']:
                continue
            block = case['by_language'][language]
            n = block['total']
            if n['code_lines'] != count[key] or any(sum(x[k] for x in block['roles'].values())!=n[k] for k in ('files','code_lines')):
                raise ValueError(language)
            total_links.append(file_list(language))
            totals.append([language,n['files'],n['code_lines'],f'{count[sub]:,} {sub} lines' if sub else 'Scala sources'])
            if key!='sysml_gumbo':
                for role,x in block['roles'].items():
                    parts.append([role.replace('_',' '),language,x['files'],x['code_lines']])
                    role_links.append(file_list(language,role))
        totals.append(['Total',sum(x[1] for x in totals),sum(x[2] for x in totals),'Distinct files'])
        page.table(title,['Language','Files','Source lines','Included'],totals,
                   'Counts omit blank and ordinary comment lines. Verus regions include specifications, proofs and executable code. Each model counts once.',
                   total_links+[page.link(title+' · source census',ROLES)])
        page.table(title+' · file roles',['Role','Backend','Files','Lines'],parts,
                   'Each file contributes to one role. Test harnesses and input generators have separate rows.',role_links)



def outcomes(page,i,tests):
    folder = [account.isolette.STUDY,account.producer.CASE,account.RUN][i]
    approval = folder/'owner_release_2026-11-08/APPROVAL.json'
    decision = account.read(approval)
    rows = [[['Named conditional obligations','62 / 62'],['Component proof and test pairs','11 / 11'],['Experimental system verification','5 of 7 conditions proved']],
            [['JVM K+ connection implication','1 under connected-value equality'],['JVM K+ model checklist','36 / 36']],
            [['Conditional component relations','6 / 6'],['Ingress-to-egress proofs','0 / 6'],['Receiver events','18 in one observation']]][i]
    proof = [RUST/'verification-timeout-and-unavailable.json', RUST/'verification-producer-consumer-resumption.json',account.REPAIR/'checks/summary.json'][i]
    rows.append(['Microkit · target Verus units',f'{[115,14,32][i]} verified · 0 errors'])
    for name,n,total in tests[['Isolette','Producer','SNG'][i]]:
        rows.append([name,f'{n} / {total} passed'])
    if i==2:
        run = account.sng_endpoint()
        build, obs = run['build'], run['observation']
        runtime = account.RUN/'evaluation/RUNTIME_REVIEW.json'
    else:
        runtime = RUST/['isolette-timeout-runtime-cached.json','producer-consumer-resumption-runtime.json'][i]
        build,obs = [(69.404669595,20.007652569),(49.535254571,20.004936805)][i]
    rows.extend([['Microkit build',f'Passed · {build:.3f} s'],['QEMU',f'{obs:.6f} s '+('after readiness' if i==2 else 'including startup')]])
    def evidence(label):
        if label=='Experimental system verification':
            return ('<p>A separate model checked how component guarantees combine. Two conditions failed. '
                    'The initialization guarantees did not establish the initial input bounds. '
                    'The end of the cycle lacked the assertion needed to establish those bounds at the next start. '
                    'Both findings come from formal verification.</p>'+
                    page.link('Explanation',RUST/'SYSTEM_ORDERING_DIAGNOSIS.md')+
                    page.link('Verus output',RUST/'system-verification-unique-aliases.log'))
        if label in ('Microkit build','QEMU','Receiver events'):
            return page.link(label,runtime)
        if label.startswith('JVM K+'):
            return page.link(label,account.producer.PAIR/'evaluation/ENGLISH_REVIEW.md')
        if label in ('Conditional component relations','Ingress-to-egress proofs'):
            return page.link(label,account.RUN/'evaluation/coverage/NAMED_CONTRACT_PROOF_AUDIT.md')
        if label=='ScalaTest cases':
            return page.link('JVM test output',account.REPAIR/'slang-check/stdout.log')
        if label in ('Named conditional obligations','Component proof and test pairs'):
            return page.link('September Rust continuation',account.isolette.STUDY/'phase_r.txt')+page.link('Component results',account.isolette.STUDY/'engineering_scopes.csv')
        return page.link(label,proof)
    page.table('Verification and execution',['Measure','Result'],rows,
               ['The Rust continuation passed 52 test functions across 11 components.',
                'The September Rust resumption passed five GumboX and four other Rust functions. The November JVM pair ended at model generation.',
                'The approved window covers one boot and receiver observation. The six component relations use the recorded interface assumptions.'][i],
               [evidence(row[0]) for row in rows])
    page.section('Human release decision',f'<p><b>{h(decision["reviewer"])} · {h(decision["release_status"])} · {h(decision["recorded_utc"][:10])}</b></p><p>{h(decision["release_scope"])}</p>'+page.link('Approval record',approval))


def inputs(page,i,audit):
    parts = []
    items = [(label,audit[num]['english_inputs'][j]) for label,num,j in INPUTS[i]]
    if i==1:
        items.append(('Separate Rust resumption',{'path':'.scp-workbench/app/objects/6bad011c3f40d97e05b3a0813d7e859291286e7a728879e310301f201f7a2bb9.json','field':'requirements'}))
    for label,item in items:
        path = item['path']
        field = item.get('field') or ('english_requirements' if label=='Historical reconstruction' else None)
        raw = (ROOT/path).read_text()
        content = json.loads(raw)[field] if field else raw
        parts.append(f'<details><summary>{h(label)}</summary>'+page.link(Path(path).name,path,item.get('sha256'))+f'<pre>{h(content)}</pre></details>')
    page.section('English inputs and design material',''.join(parts)+page.link('Input history and settings',AUDIT))


def build(folder):
    folder = folder.resolve()
    if HERE not in folder.parents or folder.exists():
        raise ValueError('Choose a fresh folder under the development directory')
    audit = account.read(AUDIT)['input_and_model_provenance']
    roles = account.read(ROLES)
    census = account.census(ROOT)
    tests = account.test_counts()
    css = (HERE/'inspecta_scp/reporting/report.css').read_text()+(HERE/'study.css').read_text()
    pages = []
    for i,key in enumerate(TABS):
        page = Page(ROOT,folder,key,TITLES[i],SUMMARY[i],TABS)
        timeline(page,i)
        models,refs = models_and_links(page,i,audit)
        costs(page,i,refs)
        composition(page,roles,SNAPSHOTS[i])
        outcomes(page,i,tests)
        sources(page,i,roles,census,models,refs)
        inputs(page,i,audit)
        pages.append(page)
    folder.mkdir(parents=True)
    for page in pages:
        page.save(css)
    (folder/'evidence.json').write_text(json.dumps({p.name:p.files for p in pages},indent=2))
    print(folder/'index.html')


if __name__=='__main__':
    build(HERE/(sys.argv[1] if len(sys.argv)>1 else 'analysis-only'))

