"""Render dated Isolette checkpoints with the study library and verified sources."""
import json
from pathlib import Path
from inspecta_scp.reporting import desktop,opener
from snapshot import present

DATES = [('Isolette-0922.html','22 Sep 2026 · Model development'),
         ('Isolette-0923.html','23 Sep 2026 · Rust continuation'),
         ('Isolette-learning.html','5 Nov 2026 · OFF and assisted')]


def selector(current):
    options = ''.join(f'<option value="{url}" {"selected" if current==url else ""}>{label}</option>' for url,label in DATES)
    return f'<label>Recorded date <select onchange="location.href=this.value">{options}</select></label>'


def add_history(out,root,here,account):
    study = account.isolette.STUDY
    manifest = json.loads((here/'sources.json').read_text())
    models = []
    for key in ('isolette_20260922_original_english','isolette_20260922_revised_architecture','isolette_postcutoff_rust_microkit_development'):
        files = manifest[key]
        for rec in files:
            if opener.fingerprint(root/rec['href']) != rec['sha256']:
                raise ValueError(key)
        models.append(next(rec['href'] for rec in files if rec['href'].endswith('/Regulate.sysml')))
    workspace = out/'September.code-workspace'
    workspace.write_text(json.dumps(dict(folders=[dict(path=str((root/p).parent)) for p in models],
                                        settings={'files.readonlyInclude':{'**/*':True}})))
    for i,(name,label) in enumerate(DATES[:2]):
        title = 'Isolette · '+label
        left,right = ('Revised model','Rust continuation') if i else ('Original English','Revised English')
        rows = []
        def row(label,a,b,detail,paths,status='different'):
            links = [dict(label=caption,href=str(path)) for caption,path in paths]
            rows.append(dict(label=label,golden=a,candidate=b,detail=detail,status=status,links=links))
        row('Regulator source', ['268 lines','313 lines'][i],['313 lines','323 lines'][i],
            'Compare opens the earlier Regulate.sysml on the left and the next revision on the right.',
            [(left,models[i]),(right,models[i+1])])
        if not i:
            row('Requirements','FAA A.5.1 extract','Approved architectural detail added',
                'The second revision used the approved reference structure.',
                [('Supplied English',account.isolette.ENGLISH),('Revised context',account.isolette.REVISED)])
            row('Worker tokens','241,477','73,865','The first structural pass used 188,658 tokens. The full original phase includes six attempts. The revised figure covers the metered generation. A separate timeout has unknown usage.',
                [('Phase H1',study/'phase_h1.txt'),('Phase H2',study/'phase_h2.txt')])
            row('Structural checks','Passed','Passed','The revised graph comparison passed with 1,162 vertices and 3,164 edges.',[('Overview',study/'overview.csv')],'match')
            summary='The original model reached its first structural pass on attempt five. The revised English added architectural details and the resulting model passed the graph comparison.'
            metrics=[('Original phase','241,477','Measured worker tokens'),('Revised phase','73,865','Measured worker tokens'),('Graph','1,162 vertices','3,164 edges')]
        else:
            summary='The Rust continuation reused the revised September model. The team added contracts, repaired the implementation and built a Microkit image.'
            proof=Path('reports/demo/isolette-rust')
            row('Component checks','Architecture captured','11 of 11 pairs passed','115 target Verus units verified. The 62 named conditional contracts use their recorded assumptions.',
                [('Verification',proof/'verification-timeout-and-unavailable.json')],'verified')
            row('Tests and image','Model stage','52 test functions passed','29 GumboX and 23 other functions passed. The image built successfully. The 20.008-second QEMU command includes startup.',
                [('Runtime',proof/'isolette-timeout-runtime-cached.json'),('Phase R',study/'phase_r.txt')],'verified')
            row('Separate composition probe','Component scope','5 verified, 2 errors','The strengthened probe checks additional system conditions.',[('Scope',study/'engineering_scopes.csv')],'open')
            metrics=[('Component pairs','11 / 11','Proof and test checks'),('Rust tests','52 passed','29 GumboX and 23 other'),('Image','Built','Microkit')]
        doc=dict(title=title,subtitle='September engineering history',summary=summary,baseline_label=left,candidate_label=right,
                 metrics=[dict(label=k,value=v,note=n) for k,v,n in metrics],
                 charts=[dict(title='Eight model files',labels=['SysML v2 lines','GUMBO subset'],golden=[[874,261],[919,262]][i],candidate=[[919,262],[936,268]][i],note='SysML totals include the embedded contracts.')],
                 sections=[dict(title='Development history',description='Expand a row to inspect its sources.',rows=rows)])
        target=out/name
        present(doc,target,root,workspace,account)
