"""Render study-specific progression and source composition from reviewed data."""
from dashboard import h

STEPS = [
    [('September','Revised English → Rust continuation'),('September · Rust continuation','11 component proof and test pairs'),('November','OFF repair limit → assisted structural pass')],
    [('September','Separate Rust resumption → Microkit image'),('November K0','Provider interruption'),('November K+','Two repairs → five checks passed → JVM generation')],
    [('K+ model','187 lines · five checks passed'),('Repairs 6–8','202 model lines · 32 Verus units'),('Execution','33 Rust tests · 808 JVM cases → Microkit observation')]]


def timeline(page,i):
    steps = ''.join(f'<div><span>{h(label)}</span><b>{h(value)}</b></div>' for label,value in STEPS[i])
    page.section('Development timeline',f'<div class="metrics">{steps}</div>')


def compare(page,rows,i):
    selection = [rows[-2:], rows[1::-1], rows[-2:]][i]
    bars = []
    maximum = max(row[2] for row in selection if isinstance(row[2],int))
    for label,done,tokens,_ in selection:
        chart = f'<meter min="0" max="{maximum}" value="{tokens}"></meter>' if isinstance(tokens,int) else ''
        bars.append(f'<div class="pair"><b>{h(label)}</b> · {done} checkpoints<br>{h(tokens)} worker tokens{chart}</div>')
    note = ['Assistance reused the OFF candidate. Its interactive effort was unmetered.',
            'K0 usage ends at the provider interruption. K+ reached JVM generation.',
            'Both arms used the shared supplement. The chart ends at model checks or the repair limit.'][i]
    page.section('Cost and completion', '<div class="bars">'+''.join(bars)+'</div><p>'+note+'</p>')


def composition(page,roles,ids):
    colors = ['#173d57','#0b7668','#538bac','#a76036','#795880','#c89e35','#758894']
    items = []
    for idx,label in ids:
        groups = roles['cases'][idx]['compact_primary_groups']
        values = [groups.get(k,{}).get('code_lines',0) for k in roles['row_order']]
        if idx==4:
            values[0] = roles['new_current_isolette_inventory']['total']['code_lines']
        total = sum(values)
        segments, legend = [], []
        for key,n,color in zip(roles['row_order'],values,colors,strict=True):
            if n:
                text = h(roles['row_labels'][key])+f' · {n:,} ({n/total:.1%})'
                segments.append(f'<i title="{text}" style="background:{color};flex:{n}"></i>')
                legend.append(f'<span><b style="color:{color}">■</b> {text}</span>')
        items.append(f'<b>{h(label)} · {total:,} lines</b><div class="stack">{"".join(segments)}</div><div class="key">{"".join(legend)}</div>')
    page.section('Source composition',''.join(items))

