"""Rebuild offline accounting tables from existing study receipts."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import warnings

from inspecta_scp.reporting.accounting import (
    Task, Usage, compare_tasks, approval_scope, elapsed_seconds, number, productivity, receipt_usage, source_table, table, task_records)
from inspecta_scp.reporting.source_counts import census, model_lines
from sng_report import ROOT, STUDY, RUN, REPAIR
import isolette
import producer
import sng_views

STATS = ROOT / 'reports/review/impact-2026-12-15/Consolidated_statistics.csv'
SNAPSHOTS = {
    'SNG': [('K+ continuation · Rust and JVM','sng_rust_microkit_and_slang_jvm')],
    'Producer': [('September Rust resumption','producer_consumer_rust_microkit'),
                 ('November K+ JVM generation','producer_consumer_Kplus_slang_generation')],
    'Isolette': [('September Phase R · Rust','isolette_rust_microkit'),
                 ('Historical Scala inventory','isolette_historical_scala_inventory')],
}


def read(path):
    return json.loads((ROOT / path).read_text())


def utc(epoch):
    return datetime.fromtimestamp(epoch,timezone.utc).isoformat()


def sng_endpoint():
    arm = next(a for a in read(STUDY/'outputs/PROGRESS.json')['trajectories'] if a['arm']=='K+')
    qemu = read(RUN/'outputs/qemu/result.json')
    review = read(RUN/'evaluation/RUNTIME_REVIEW.json')
    if review['loader_image']['sha256'] != qemu['loader_image_sha256'] or not review['source_unchanged_before_after_build_and_qemu']:
        raise ValueError('Runtime image or source changed')
    start,ready = utc(arm['started']),utc(qemu['readiness_utc_epoch'])
    elapsed = elapsed_seconds(start,ready)
    return dict(start=start, ready=ready, elapsed_seconds=elapsed, build=review['build']['elapsed_seconds'],
                startup=qemu['startup_seconds'], observation=qemu['observed_seconds_after_readiness'],
                image=qemu['loader_image_sha256'])


def test_counts():
    groups = {}
    for path in (ROOT/REPAIR/'checks').glob('*/rust_gumbox/stdout.log'):
        groups[path.parent.parent.name] = path.read_text()
    pc = read('reports/demo/isolette-rust/verification-producer-consumer-resumption.json')
    def cargo(outputs):
        matches = [tuple(map(int,m)) for text in outputs for m in
                   re.findall(r'test result: \w+\. (\d+) passed; (\d+) failed;',text)]
        if not matches:
            raise ValueError('Missing Cargo test summary')
        return sum(x for x,_ in matches), sum(x+y for x,y in matches)
    slang = (ROOT/REPAIR/'slang-check/stdout.log').read_text()
    n,f = map(int,re.search(r'Tests: succeeded (\d+), failed (\d+)',slang).groups())
    iso = (ROOT/isolette.STUDY/'engineering_scopes.csv').read_text()
    def scope(key):
        line = next(x for x in iso.splitlines() if x.startswith(key+','))
        return tuple(map(int,re.search(r'(\d+) / (\d+) PASS',line).groups()))
    return dict(SNG=[('Rust functions', *cargo(groups.values())), ('ScalaTest cases',n,n+f)],
                Producer=[('September Rust tests', *cargo(c['stdout'] for c in pc['checks']))],
                Isolette=[('Phase R GumboX',*scope('GUMBOX tests')),('Phase R other Rust',*scope('Other Rust tests'))])


def inputs():
    pair = ROOT/producer.PAIR/'outputs'
    sng = ROOT/STUDY/'outputs'
    kplus = list((sng/'sng-K+').glob('model-*/model_call.json'))
    return {
        'SNG': [('K', (sng/'sng-K').glob('model-*/model_call.json')),
                ('K+',kplus)],
        'Producer': [('K0',(pair/'pair1-K0').glob('attempt-*/model_call.json')),
                     ('K+',(pair/'pair1-K+').glob('attempt-*/model_call.json'))],
        'Isolette': [('November OFF',(ROOT/isolette.OFF/'outputs_continued/attempts/isolette').glob('*/model_call.json')),
                     ('Assisted', None)]}


def models():
    return {
        'SNG': [('K · model 6',(ROOT/sng_views.OFF/'workspace/sng').glob('*.sysml')),
                ('K+ · model 4',(ROOT/sng_views.ON/'workspace/sng').glob('*.sysml'))],
        'Producer': [(label,[ROOT/producer.PAIR/'outputs'/path/'workspace/prod-cons/ProdCons.sysml'])
                     for label,path in [('K0','pair1-K0/attempt-0'),('K+','pair1-K+/attempt-2')]],
        'Isolette': [('OFF · Regulate',[ROOT/isolette.FAILED]),('Assisted · Regulate',[ROOT/isolette.REPAIRED])]}


def charge_row(label, usage, done, rate):
    if usage is None:
        return [label, 'Unmetered'] + ['—']*6
    amount = usage.price(rate) if rate and rate['model']==usage.model else None
    return [label,usage.model,*[number(n) for n in (usage.uncached,usage.cached,usage.output,usage.total)],
            number(amount,4),number(amount/done if amount is not None and done else None,4)]


def priced_metrics(record, usage, rates):
    amount = usage.price(rates) if usage and rates and rates['model']==usage.model else None
    record['dollars']=float(amount) if amount is not None else None
    record['dollars_per_verified_unit']=float(amount/record['completed']) if amount is not None and record['completed'] else None


def final_scope(case):
    approval_path={'SNG':RUN,'Isolette':isolette.STUDY,'Producer':producer.CASE}[case]/'owner_release_2026-11-08/APPROVAL.json'
    decision=read(approval_path)
    if decision['human_review_status']!='APPROVED':
        raise ValueError('Check recorded decision before publishing')
    if case=='SNG':
        audit=(ROOT/RUN/'evaluation/coverage/NAMED_CONTRACT_PROOF_AUDIT.md').read_text()
        cases = re.findall(r'^\| (Req_[^ ]+) \|',audit,re.M)
        verified = re.findall(r'^\| (Req_[^ ]+) \|.*Pass under recorded premises',audit,re.M)
        initial=['Req_C','Req_R_1','Req_R_2.a','Req_R_2.b','Req_R_2.c','Req_P']
        scope=approval_scope(initial,cases,verified)
        num,den=scope['approved']
        rows=[['Original English','4 named requirements','Six cases after splitting the three Restricted payload ranges.'],
              ['Approved component scope',f'{num}/{den} proved','Conditional on the recorded interface and entry assumptions.'],
              ['Original ingress-to-egress behavior','0/6 system proofs established','Physical transport and correspondence remain unproved.'],
              ['K stopped','Repair allowance exhausted','Six repairs consumed. The original limits were 500,000 tokens and 24 minutes per configuration.'],
              ['K+ completed','Approved after continuation','Separate continuation allowances and repairs contributed to this result.']]
    elif case=='Producer':
        rows=[['K+ source review','36/36 model and 2/2 workflow items','Approved checklist. These items overlap.'],
              ['K+ connection','1/1 implication proved','Assumes the connected values are identical. Delivery and timing are outside this proof.'],
              ['K0 stopped','Provider interruption','HTTP 429 left usage incomplete. No equal-success cost comparison.']]
    else:
        rows=[['Original English','Full denominator unavailable','No whole-system coverage percentage assigned.'],
              ['Approved September scope','11/11 component proof and test pairs','Physical operator excluded by review. System composition has separate unresolved postconditions.'],
              ['November OFF','Repair limit reached','Assisted recovery reused the failed model. Its structural pass is distinct from September proof evidence.']]
    return table('Human-approved outcome and remaining work',['Scope','Result','Reason or limitation'],rows,
        'Release approved '+decision['recorded_utc'][:10]+'. '+decision['release_scope'])


def build(rates=None):
    if rates is None:
        rates=read(Path(__file__).with_name('astra-standard-2026-12-16.json'))
    with warnings.catch_warnings():
        warnings.simplefilter('error', RuntimeWarning)
        inventory = census(ROOT)
    records = list(task_records(STATS))
    endpoint = sng_endpoint()
    tests = test_counts()
    sources = models()
    report = {}
    cases = {'SNG':'SNG 2','Producer':'Producer-Consumer','Isolette':'Isolette'}
    notes = {
        'SNG':'K exhausted six repairs. K+ reached the model checkpoint after four. Model and check durations total 1,045.02 s and 686.53 s respectively. The K+ checkpoint lacks a comparable wall duration. Later implementation work is separate.',
        'Producer':'HTTP 429 interrupted K0. Its 48,236 measured tokens exclude unknown usage. The November pair targeted the model only. The September Microkit observation belongs to separate repairs. No linked start-to-ready time.',
        'Isolette':'OFF exhausted its repair limit. The assisted continuation inherited that model. OFF model and check times total 602.50 s. Assisted checks took 31.37 s, excluding human work. No continuous time to the separate September image.'}
    assurance = {
        'SNG':[['Named English requirements','4','Req_R_2 splits into three payload cases.'],
               ['Formalized and component-proved','6/6','Under recorded assumptions. Ingress-to-egress proofs established for 0/6.'],
               ['Verus target units','32/32','Repair 8. Dependency proofs excluded.']],
        'Isolette':[['November structural checks','0/2 → 2/2','No GUMBO blocks in the assisted Regulator.'],
                    ['Phase R conditional contracts','62/62','No complete English denominator established.'],
                    ['Component proof/test pairs','11/11','Separate system probe verified 5/7 conditions.']],
        'Producer':[['Model source checklist','30/36 → 36/36','K0 textual matches include rejected source.'],
                    ['Workflow checklist','1/2 → 2/2','Checklist items can overlap.'],
                    ['K+ connection implication','1/1','Value equality assumed. Delivery remains unproved.']]}
    for key,arms in inputs().items():
        pair = [next(r for r in records if r['case']==cases[key] and r['condition']==label) for label,_ in arms]
        rows = []
        for rec,(label,paths) in zip(pair,arms):
            usage = receipt_usage(paths, rates) if paths is not None else None
            priced_metrics(rec,usage,rates)
            if usage and usage.total != rec['tokens']:
                raise ValueError(f"Receipt mismatch for {key} {label}")
            rows.append(charge_row(label,usage,rec['completed'],rates))
        if key=='SNG':
            receipts = [p for folder in (STUDY/'outputs/sng-K+',STUDY/'continuation/outputs')
                        for p in (ROOT/folder).glob('*/model_call.json')]
            usage = receipt_usage(receipts, rates)
            rows.append(charge_row('K+ through readiness',usage,1,rates))
            full = Task('K+ to first readiness',1,1,endpoint['elapsed_seconds'],usage.total).measure()
            priced_metrics(full,usage,rates)
            pair.append(dict(full,condition='K+ incl. continuations',endpoint='Running image'))
        unit_rows = assurance[key]+[[name,f'{n}/{total}','Executed tests. Counted separately from formal proofs.'] for name,n,total in tests[key]]
        model_rows = [[label,*map(number,model_lines(ROOT,paths))] for label,paths in sources[key]]
        model = table('Terminal model source', ['Candidate','Files','SysML + GUMBO','GUMBO subset','GUMBO blocks'],
                      model_rows,'Counts include rejected candidates. No inference of proof or quality follows from size.')
        rates_note = (f"USD estimate for {rates['model']} · {rates['tier']} · {rates['as_of']} · "
                      f"Input ${rates['uncached']}, cached ${rates['cached']}, output ${rates['output']} per million. "
                      f"No cache writes recorded. {rates['source']}" 
                      if rates else 'No current rate selected. USD estimates require an exact model and tier.')
        pricing = table('Token accounting',['Scope','Model','Uncached input','Cached input','Output','Total','USD','USD/unit'],
                        rows,rates_note+' Cached input is counted once. Partial usage cannot establish full cost. Rows with inherited work overlap.')
        tables = [productivity(pair,'Task completion and productivity'),model,source_table(inventory,SNAPSHOTS[key]),
                  table('Requirements, verification and tests',['Evidence','Count','Interpretation'],unit_rows,
                        'These units overlap. Human approval is tracked separately in the study.'),pricing]
        tables[0]['note'] += ' '+notes[key]
        tables[0]['figure']=compare_tasks(pair[:2], 'K vs K+ · Cost and productivity',
            {'SNG':['K','K+'],'Isolette':['K · OFF','K+ · assisted'],'Producer':['K0','K+']}[key],
            notes[key]+' Estimates use the documented API rate, not a Codex invoice. Each panel has its own scale.')
        tables.append(final_scope(key))
        if key=='SNG':
            t=endpoint
            tables.insert(1,table('English input to first running image',['Milestone','Time','Scope'],[
                ['K','Did not reach readiness','Stopped at the model stage.'],
                ['K+ run start',t['start'],'English and design supplement already prepared.'],
                ['K+ first readiness',t['ready'],'Initialization and receiver activity recorded.'],
                ['Elapsed',number(t['elapsed_seconds'],2)+' s','2 h 31 min 1 s including approvals, repairs and pauses.'],
                ['Build / startup',f"{t['build']:.2f} s / {t['startup']:.2f} s",'Already included in elapsed time.'],
                ['Observation',f"{t['observation']:.3f} s",'After readiness. Excluded from time to first running image.']],
                'One continuation history, without a completed K runtime comparison. Readiness does not establish complete behavioral verification.'))
        if key=='Isolette':
            historic=[r for r in records if r['case']=='DASC 2026 Isolette']
            tables.append(productivity(historic,'DASC 2026 Table II · Separate historical benchmark'))
            old=dict(model='DASC illustration',source='Table II',as_of='2026',tier='illustrative',uncached=60,cached=0,output=270)
            usd=[]
            for rec,parts in zip(historic,[(981770,18673920,85833),(381624,13391360,57821)]):
                usage=Usage(old['model'],*parts)
                if usage.total!=rec['tokens']:
                    raise ValueError('DASC token categories differ')
                priced_metrics(rec,usage,old)
                amt=usage.price(old)
                usd.append([rec['condition'],number(amt,2),number(amt/rec['completed'],2)])
            tables[-1]['figure']=compare_tasks(historic, 'DASC 2026 · Historical illustration',
                ['No Meta-Rules','Adjusted rulebook'],'42 targeted proof units. The adjusted run includes knowledge acquisition. Dollar values use the original Table II prices.')
            tables.append(table('Historical price illustration',['Condition','USD','USD/verified unit'],usd,
                'DASC Table II used $60, $0 and $270 per million uncached input, cached input and output tokens. Adjusted usage includes rule acquisition once. These historical prices apply only to these 42 targets.'))
        report[key]=tables
    return report


def save(out,report):
    out.mkdir(parents=True,exist_ok=False)
    (out/'tables.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    for case,tables in report.items():
        with (out/(case+'.csv')).open('x',newline='') as stream:
            writer=csv.writer(stream)
            for item in tables:
                writer.writerow([item['title']])
                writer.writerow(item['headers'])
                writer.writerows(item['rows'])
                writer.writerow([item['note']])
                writer.writerow([])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--rates',type=Path)
    args=parser.parse_args()
    save(args.out,build(read(args.rates) if args.rates else None))


def attach(doc, case, tables, out):
    """Add the same accounting scope in both views without relabeling either arm."""
    doc['accounting'] = tables
    doc['task_charts'] = [t['figure'] for t in tables if 'figure' in t]
    models_table = next(t for t in tables if t['title']=='Terminal model source')
    left,right = models_table['rows']
    doc.setdefault('charts',[]).append(dict(
        title='Terminal model · Source lines by knowledge condition',
        names=[left[0], right[0]], labels=['SysML including GUMBO','GUMBO subset'],
        golden=[int(n.replace(',','')) for n in left[2:4]],
        candidate=[int(n.replace(',','')) for n in right[2:4]],
        note='The GUMBO subset is included in the model total. The comparison includes rejected candidates.'))
    links = [('Productivity records',STATS),('Source count summary',ROOT/'reports/review/source-line-counts-2026-11-08/summary.csv'),
             ('Accounting tables',out/'accounting'/(case+'.csv'))]
    links.append(('Owner scope',{'SNG':RUN,'Producer':producer.CASE,'Isolette':isolette.STUDY}[case]/'owner_release_2026-11-08/APPROVAL.json'))
    if case=='SNG':
        links.extend([('Arm start',STUDY/'outputs/PROGRESS.json'),('First readiness',RUN/'outputs/qemu/result.json'),
                      ('Build and observation',RUN/'evaluation/RUNTIME_REVIEW.json'),
                      ('Proof scope',RUN/'evaluation/coverage/NAMED_CONTRACT_PROOF_AUDIT.md')])
    elif case=='Producer':
        links.extend([('Test results','reports/demo/isolette-rust/verification-producer-consumer-resumption.json'),
                      ('Source checklist',producer.PAIR/'evaluation/ENGLISH_REVIEW.md')])
    else:
        links.extend([('Timing',isolette.STUDY/'timing.csv'),('Proof and test scope',isolette.STUDY/'engineering_scopes.csv')])
    doc['sections'].append(dict(title='Accounting evidence',description='Review the scope of each count in the Engineering impact panel.',
        rows=[dict(label='Measurement records',golden='Source inventory',candidate='Task and test receipts',
                   status='extended',detail='Counts from different runs and checkpoints are reported separately.',
                   links=[dict(label=name,href=(ROOT/path).relative_to(ROOT).as_posix()) for name,path in links])]))
