"""Append paired accounting comparisons to the draft's measurement records."""
import csv
import json
import re
from pathlib import Path
from evidence import Actions, save_registry


def add_comparisons(folder, root):
    actions = Actions(root)
    cache = {}
    pages = {}
    for case in ('Isolette','Producer','SNG'):
        table = folder/'accounting'/f'{case}.csv'
        with table.open() as stream:
            rows = list(csv.reader(stream))
        def section(title):
            start = rows.index([title])+1
            return rows[start:rows.index([],start)] if [] in rows[start:] else rows[start:]
        tasks = section('Task completion and productivity')
        sources = section('Terminal model source')
        tokens = section('Token accounting')
        outcomes = section('Human-approved outcome and remaining work')
        labels = {'Isolette':['November OFF','Assisted'],'Producer':['K0','K+'],'SNG':['K','K+']}[case]
        assert [r[0] for r in tasks[1:3]] == labels == [r[0] for r in tokens[1:3]]
        def record(match):
            label, path = match.groups()
            key = (case,label,path)
            if key in cache:
                return cache[key]
            files = []
            scope = 'K vs K+'
            for i,arm in enumerate(('K','K+')):
                def fields(group):
                    return dict(zip(group[0],group[i+1],strict=True))
                data = {'Condition':arm,'Record':label,'Evidence':path}
                if label=='Productivity records':
                    with (root/path).open() as stream:
                        system = dict(Isolette='Isolette',Producer='Producer-Consumer',SNG='SNG 2')[case]
                        data['Productivity'] = next(r for r in csv.DictReader(stream) if r['case']==system and r['condition']==labels[i])
                elif label=='Source count summary':
                    scope += ' · terminal models'
                    data['Terminal model source'] = fields(sources)
                    data['Scope'] = 'Paired candidate counts from Accounting tables. The inventory lists builds separately.'
                elif label=='Timing':
                    with (root/path).open() as stream:
                        data['Timing'] = next(r for r in csv.DictReader(stream) if r['Condition'].startswith(('OFF complete','A added')[i]))
                else:
                    data['Completion'] = fields(tasks)
                    if label=='Accounting tables':
                        data['Source'] = fields(sources)
                        data['Tokens'] = fields(tokens)
                        data['Measurement scope'] = tasks[-1][0]
                    elif case=='SNG' and label!='Owner scope':
                        group = section('English input to first running image')
                        data['Readiness'] = [r for r in group[1:] if len(r)>1 and (r[0]!='K')==bool(i)]
                        if label=='Proof scope':
                            data['Component results'] = section('Requirements, verification and tests')[1:-1] if i else 'Stopped at model stage'
                    else:
                        scope = 'K vs K+ · model outcomes'
                        data['Outcome'] = [r for r in outcomes[1:] if len(r)>1 and (r[0].startswith(labels[i]) or (case=='Isolette' and i and r[0]=='November OFF'))]
                        if case=='Isolette' and i:
                            data['Outcome'] = 'Assisted recovery reused the OFF model. Structural checks passed. Graph comparison failed.'
                        if label=='Test results' or label=='Proof and test scope':
                            data['Scope'] = 'September Rust results are separate from this November model comparison.'
                        elif label=='Owner scope':
                            data['Scope'] = 'Owner approval covers the study scope. The comparison shows model outcomes.'
                data['Accounting source'] = str(table.relative_to(root))
                dest = folder/'comparison-inputs'/f"{case}-{label.replace(' ','-')}-{arm}.json"
                dest.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
                files.append(str(dest.relative_to(root)))
            uri = actions.uri('diff',*files)
            cache[key] = match[0][:-6]+f'<a class="compare" href="{uri}" title="{scope}">Compare ↗</a></div>'
            return cache[key]
        for suffix in ('','-learning'):
            page = folder/(case+suffix+'.html')
            text = page.read_text()
            start = text.index('Worker accounting · recorded conditions')
            end = text.index('</tbody>',start)
            block = text[start:end]
            block = re.sub(r'<a class="compare" href="scp-evidence://open/[a-f0-9/]+" title="K vs K\+[^"]*">Compare ↗</a>',"",block)
            pattern = r'>([^<>]+) · HTML ↗</a></b><small>[^<]*</small><button class="preview" data-path="([^"]+)"[^>]*>Preview</button><a [^>]*>Open in IDE ↗</a></div>'
            new,n = re.subn(pattern,record,block)
            assert n == block.count(' · HTML ↗') and n>0,(page,n)
            assert new.count('class="compare"')==n+1
            pages[page] = text[:start]+new+text[end:]
    save_registry(folder,actions.token,dict(root=str(root),actions=actions.items))
    for page,text in pages.items():
        page.write_text(text)
    print(actions.token)


if __name__=='__main__':
    here = Path(__file__).resolve().parent
    add_comparisons(here/'extended-review',here.parents[2])
