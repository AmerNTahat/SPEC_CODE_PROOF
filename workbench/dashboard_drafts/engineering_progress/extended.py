"""Attach named, fingerprinted comparison pairs to Extended study rows."""
import csv
import json
from html import escape, unescape
from pathlib import Path
import re

from evidence import Actions, save_registry
from inspecta_scp.reporting import web


def enhance(folder,root):
    def read(path):
        return json.loads((root/path).read_bytes())

    evidence=Actions(root)
    output=folder/'comparison-inputs'
    output.mkdir()
    def extract(title,value):
        path=output/title
        if not isinstance(value,str):
            value=json.dumps(value,ensure_ascii=False,indent=2)
        path.write_text(value)
        return path.relative_to(root)

    base=Path('experiments eval')
    iso=base/'isolette_report_2026-11-06'
    first=base/'sng_paired_preparation_2026-11-06'
    pc=base/'producer_consumer_report_2026-11-06/phases/historical/REPORT.md'
    audit=read('reports/review/pldi2027-next-revision-2026-11-08/case-accounting-and-review-audit.json')
    supplied=[]
    manifest={}
    for i,stage in enumerate(['initial','revised']):
        ref=audit['input_and_model_provenance'][i]['english_inputs'][0]
        data=read(ref['path'])
        from inspecta_scp.reporting.opener import fingerprint
        if fingerprint(root/ref['path'])!=ref['sha256']:
            raise ValueError('Generation record changed')
        manifest[stage]=ref
        retry=data.get('development_retry',{})
        selection={'rules':[dict(id=r['record']['id'],revision=r['record']['revision'],principle=r['record']['principle']) for r in data['rules']],
                   'shared_files':[r['path'] for r in data['shared_context']],
                   'workflow_documents':[r['name'] for r in data.get('engineering_workflow',{}).get('documents',[])],
                   'human_guidance':retry.get('human_suggestion'),'repair_guidance':retry.get('repair_rule_guidance',[]),
                   'golden_reference_visible':data['golden_reference_visible']}
        supplied.append((extract(stage+'-guidance.json',selection),extract(stage+'-requirements.txt',data['english_requirements']),Path(ref['path'])))
    extract('generation-records.json',manifest)
    with (root/first/'report/per_trial.csv').open() as stream:
        trials=[extract('SNG-first-'+r['arm']+'.json',r) for r in csv.DictReader(stream)]
    with (root/'reports/review/impact-2026-12-15/Consolidated_statistics.csv').open() as stream:
        records=list(csv.DictReader(stream))
    costs={}
    for case,conditions in [('Isolette',['November OFF','Assisted']),('Producer-Consumer',['K0','K+']),('SNG 2',['K','K+'])]:
        costs[case.split()[0].split('-')[0]]=[extract(case+'-'+cond+'.json',next(r for r in records if r['case']==case and r['condition']==cond)) for cond in conditions]
    pcrows=[line for line in (root/pc).read_text().splitlines() if line.startswith('| ')][:10]
    pcsummary=extract('Producer-September-results.txt','\n'.join(pcrows))
    pcinput=base/'rule_off_2026-11-05/inputs/producer_consumer/generator/english.txt'
    selected=read(Path(__file__).with_name('sources.json'))
    def model(group,name):
        return Path(next(item['href'] for item in selected[group] if item['href'].endswith('/'+name)))
    pair_cache={}
    def pair(title,labels,files):
        files=tuple(map(Path,files))
        if files[0].suffix!=files[1].suffix:
            raise ValueError(files)
        key=(title,labels,files)
        if key not in pair_cache:
            items=[]
            for j,file in enumerate(files):
                if not (root/file).resolve(strict=True).is_relative_to(root):
                    raise ValueError(file)
                path=str(file)
                evidence.controls(path)
                item=dict(label=labels[j],path=path,editor='Sireum IVE' if file.suffix=='.scala' else 'CodeIVE',
                          source_uri=evidence.uri('source',path),is_code=False)
                if j:
                    item['diff_uri']=evidence.uri('diff',*map(str,files))
                items.append(item)
            pair_cache[key]='<div class="extended-pair"><b>'+escape(title)+'</b>'+web._actions(items)+'</div>'
        return pair_cache[key]

    for page in folder.glob('*.html'):
        if page.name=='index.html':
            continue
        name=page.stem
        text=page.read_text()
        if 'class="extended-pair"' in text:
            raise ValueError('Build from a fresh export')
        def convert(match):
            row=match[0]
            label=unescape(re.search(r'<button[^>]+>(.*?)</button>',row,re.S)[1])
            if 'class="compare"' in row:
                return row
            if label=='Measurement records':
                case=name.split('-')[0]
                names={'Isolette':('K (OFF)','K+ (assisted)'),'Producer':('K0','K+'),'SNG':('K','K+')}[case]
                block=pair('Worker accounting · recorded conditions',names,costs[case])
            elif name.startswith('Isolette-0922'):
                if label in ('Architectural guidance','English requirements'):
                    field=0 if label=='Architectural guidance' else 1
                    block=pair('September 22 · '+('Selected rules and context' if field==0 else 'Supplied English'),
                               ('Initial generation','Revised generation'),[r[field] for r in supplied])
                    block+=pair('Full generation records',('Initial input','Revised input'),[r[2] for r in supplied])
                    if field==0:
                        row=re.sub(r'<div>The team used Monitor.*?</div>',
                            '<div>The first input supplied one draft rule. The revision supplied three selected rules, four architecture clauses, nine workflow documents and feedback from the previous attempt. Both included 17 shared files.</div>',row)
                else:
                    block=pair('September 22 · development records',('Original English phase','Revised English phase'),[iso/'phase_h1.txt',iso/'phase_h2.txt'])
            elif name.startswith('Isolette-0923'):
                if label=='English requirements':
                    block=pair('Origin of the English retained for Rust',('Initial English','Revised English used for Rust'),[r[1] for r in supplied])
                else:
                    block=pair('Stage records · the build and observation belong to September 23',
                               ('September 22 · revised model','September 23 · Rust continuation'),[iso/'phase_h2.txt',iso/'phase_r.txt'])
            elif name=='Producer-0922':
                if label=='Configuration':
                    from producer import GOLD
                    block=pair('Model revisions',('KSU reference','Reconstruction'),[GOLD,model('PC-historical-refined','ProdCons.sysml')])
                elif label=='English requirements':
                    ref=audit['input_and_model_provenance'][6]['english_inputs'][0]
                    used=extract('Producer-supplied.txt',read(ref['path'])['english_requirements'])
                    block=pair('Input identity · matching English',('Frozen transcription','Supplied text'),[pcinput,used])
                else:
                    block=pair('Historical accounting · source record and its cost breakdown',
                        ('Full phase report','Cost and outcome rows'),[extract('Producer-September-report.txt',(root/pc).read_text()),pcsummary])
            elif name.startswith('SNG-first'):
                if label=='Additional guidance':
                    block=pair('Design material · first SNG pair',('K · original requirements','K+ · requirements and supplement'),
                        [first/'context-proposal/common/english/requirements.md',extract('SNG-first-Kplus-material.md',
                        (root/first/'context-proposal/common/english/requirements.md').read_text()+'\n\n'+(root/first/'DESIGN_SUPPLEMENT_PROPOSAL.md').read_text())])
                elif label=='English requirements':
                    block=pair('English across both SNG comparisons',('First pair','Shared-supplement pair'),
                        [first/'context-proposal/common/english/requirements.md',base/'sng_shared_supplement_2026-11-06/common_inputs/requirements.md'])
                else:
                    block=pair('First SNG comparison · trial records',('K','K+'),trials)
            elif label=='Slang/JVM':
                after=Path(re.search(r'data-path="([^"]+\.scala)"',row)[1])
                before=Path(str(after).replace('continuation2/outputs/initialization-repair-8','outputs/sng-K+/implementation-0'))
                block=pair('K+ Gate test source · identical across revisions',('Initial implementation','Final repair'),[before,after])
            else:
                raise ValueError((name,label))
            return row.replace('<nav>','<nav>'+block,1)
        text=re.sub(r'<tbody data-status="extended">.*?</tbody>',convert,text,flags=re.S)
        if 'class="extended-pair"' in text:
            templates=web._dialog(evidence.previews).split('</dialog>',1)[1]
            text=text.replace('</dialog>','</dialog>'+templates,1)
            text=text.replace('</style>','.extended-pair{padding:10px 14px;background:white;border-left:3px solid #08695e;margin:6px 0 16px}.extended-pair>.artifact{margin-top:6px}</style>',1)
            page.write_text(text)
        evidence.previews.clear()
        pair_cache.clear()
    save_registry(folder,evidence.token,dict(root=str(root),actions=evidence.items))
    print(evidence.token)

