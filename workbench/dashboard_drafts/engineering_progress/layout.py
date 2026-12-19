"""Keep the same study sections and explicit baseline labels across dated views."""
from html import escape
import re

HEADINGS = ['Model checkpoint','Knowledge used','Provenance','Accounting evidence']
ROW = re.compile(r'<tbody data-status=.*?</tbody>', re.S)


def arrange(text, key, primary, reference):
    original = key==reference or key=='Producer-0922'
    sept = primary.startswith('Isolette-09')
    iso = primary.startswith('Isolette')
    first = primary.startswith('SNG-first')
    if sept:
        rust = '0923' in primary
        previous = 'K+ (revised)' if rust else 'K+ (initial)'
        selected = 'K+ (Rust continuation)' if rust else 'K+ (revised)'
    elif iso:
        previous,selected='K (OFF)','K+ (assisted)'
    else:
        previous,selected='K','K+'
    if key=='Producer-0922':
        selected='K+ (historical reconstruction)'
    left='Original' if original else previous
    if sept or iso:
        text=re.sub(r'>(Compare with previous|OFF vs assisted|Compare with original|Original vs assisted)</a>',
                    lambda m:'>'+('Original' if 'original' in m[1].lower() else previous)+' vs '+selected+'</a>',text)
    if key=='Producer-0922':
        text=text.replace('>Compare with original</a>', '>Original vs K+ (historical reconstruction)</a>')
    text=text.replace('Phase R','Rust continuation').replace('Separate Rust continuation continuation','Separate Rust continuation')
    text=text.replace('September Rust continuation · Rust','September Rust continuation')
    text=text.replace('OFF and assisted</option>','K (OFF) and K+ (assisted)</option>')
    def header(m):
        return f'<thead><tr><th>{m[1]}</th><th>{left}</th><th>{selected}</th><th>Finding</th></tr></thead>'
    text=re.sub(r'<thead><tr><th>(Property|Original English)</th><th>[^<]*</th><th>[^<]*</th><th>Finding</th></tr></thead>',header,text)
    sections=list(re.finditer(r'<section><h2><small>\d+</small> (.*?)</h2>(.*?)</section>',text,re.S))
    buckets=[[],[],[],[]]
    for match in sections:
        name,body=match.groups()
        if name in ['Study design','Inputs and knowledge']:
            for j,part in enumerate(ROW.findall(body)):
                label=re.search(r'<button[^>]+>(.*?)</button>',part)[1]
                target=2 if label in ('English input','English and revision','Revision and configuration','English requirements') else 3 if label=='Observed effort' else 1
                buckets[target].append(ROW.sub(lambda m:part if m[0]==part else '',body).split('<div class="scroll">',1)[-1])
                buckets[target][-1]='<div class="scroll">'+buckets[target][-1]
            continue
        target={'Accounting evidence':3,'Knowledge use':1,'Provenance':2,'Separate Rust continuation':2}.get(name,0)
        if name=='Provenance' and key=='SNG':
            rows=ROW.findall(body)
            buckets[1].append('<p>Both runs received the same design supplement. K+ also used prior SNG experience.</p>'+body[body.index('<div class="scroll">'):].replace(rows[1],''))
            body=body.replace(rows[0],'')
        buckets[target].append((f'<h3>{name}</h3>' if name not in HEADINGS and name!='Knowledge use' else '')+body)
    if not all(buckets):
        raise ValueError((key,[len(g) for g in buckets]))
    blocks=''.join(f'<section><h2><small>{i:02}</small> {title}</h2>'+''.join(group)+'</section>'
                   for i,(title,group) in enumerate(zip(HEADINGS,buckets),1))
    text=text[:sections[0].start()]+blocks+text[sections[-1].end():]
    text=re.sub(r'<small>\d+</small> Engineering impact','<small>05</small> Engineering impact',text)
    metrics=[]
    table=re.search(r'<h3>Model source by revision</h3>.*?<tbody>(.*?)</tbody>',text,re.S)
    if table:
        pairs=[re.findall('<td>(.*?)</td>',r) for r in re.findall('<tr>(.*?)</tr>',table[1])]
        metrics=[('Model lines',pairs[0][2]+' → '+pairs[1][2],'SysML v2 including contracts'),
                 ('GUMBO lines',pairs[0][3]+' → '+pairs[1][3],'Included in model lines')]
        marker='Reference' if original else 'Not run'
        if sept and rust:
            metrics += [('Component pairs',marker+' → 11/11','Proof and test checks'),('Rust tests',marker+' → 52 passed','29 GumboX and 23 other'),('Microkit image',marker+' → Built','20.008 s QEMU command including startup')]
        elif sept:
            metrics += [('Structural checks',('Reference' if original else '2/2')+' → 2/2','Parse and type check, architecture capture'),
                        ('Directed graph',('Reference' if original else 'Unassessed')+' → Match','1,162 vertices and 3,164 edges in the revised comparison')]
        elif first:
            metrics += [('Model checkpoint',('Reference' if original else '0/1')+' → 1/1','First SNG pair'),('Worker tokens',('Reference' if original else '387,144')+' → 397,520','Through the model check or stop')]
        else:
            metrics += [('JVM checks','Reference → 4/4','September reconstruction'),('Graph','Reference → Match','15 vertices and 32 edges')]
    elif key=='SNG-learning':
        text=text.replace('<span>K+ continuation</span><strong>6/6</strong>', '<span>Downstream stages</span><strong>0/6 → 6/6</strong>')
        text=re.sub(r'(Downstream stages</span><strong>0/6 → 6/6</strong><small>).*?</small>',r'\1K stopped before entry. K+ continued with authorization.</small>',text)
    elif key=='Producer-learning':
        metrics=[('Model checkpoint','0/1 → 1/1','K interrupted during repair'),('Worker tokens','48,236 → 179,515','K usage covers recorded calls'),('Model checklist','30/36 → 36/36','Source review'),('Connection proof','0 → 1','Assumes equal connected values')]
    elif key in ('Isolette','Isolette-learning'):
        metrics=[('Structural checks',('Reference' if original else '0/2')+' → 2/2','Type checking and architecture capture'),
                 ('Directed graph',('Reference' if original else 'Not run')+' → Mismatch','960 vertices and 2,304 edges in the assisted model'),
                 ('Component proofs','Reference → Not run' if original else 'Not run → Not run','November model checks only')]
    elif key=='Producer':
        text=text.replace('<strong>5/5</strong>','<strong>Reference → 5/5</strong>',1)
    if metrics:
        cards=''.join(f'<div><span>{escape(k)}</span><strong>{escape(v)}</strong><small>{escape(n)}</small></div>' for k,v,n in metrics)
        text=re.sub(r'<div class="metrics">.*?</div>\s*<div class="controls"', '<div class="metrics">'+cards+'</div><div class="controls"',text,count=1,flags=re.S)
    return text

