"""DASC 2026 §V, equations 6–8. Each record has one endpoint and one denominator."""
from dataclasses import dataclass, asdict
import csv
from html import escape
from ..metrics import calculate


@dataclass(frozen=True)
class Task:
    name: str
    completed: int
    targets: int
    wall_seconds: float | None = None
    tokens: int | None = None
    dollars: float | None = None

    def measure(self):
        if (type(self.targets) is not int or type(self.completed) is not int
                or not 0 <= self.completed <= self.targets or not self.targets):
            raise ValueError("Expected 0 <= completed <= targets with a positive denominator")
        result = calculate(range(self.targets), range(self.completed), [], self.wall_seconds,
                           self.tokens, self.dollars)
        return {**asdict(self), **{key: result[key] for key in (
            'coverage', 'verified_per_minute', 'tokens_per_verified_unit', 'dollars_per_verified_unit')},
            'minutes_per_unit': self.wall_seconds / 60 / self.completed if self.wall_seconds and self.completed else None,
            'tokens_per_minute': 60 * self.tokens / self.wall_seconds if self.wall_seconds and self.tokens is not None else None}


def task_records(path):
    """Recompute rates from counts. Check times and summed tool durations never replace wall time."""
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            item = Task(row['case'] + ' · ' + row['condition'], int(row['completed']), int(row['targets']),
                        float(row['wall_seconds']) if row['wall_seconds'] else None,
                        int(row['context_tokens_measured']) if row['context_tokens_measured'] else None)
            yield {**row, **item.measure()}


def number(n, places=0):
    return '—' if n is None else f'{n:,.{places}f}'


def table(title, headers, rows, note):
    if not rows or any(len(r) != len(headers) for r in rows):
        raise ValueError('Expected one or more complete accounting rows')
    return dict(title=title, headers=headers, rows=rows, note=note)


def productivity(records, title):
    rows = []
    for r in records:
        rows.append([r['condition'],r['endpoint'],f"{r['completed']}/{r['targets']} ({r['coverage']:.1%})",
                     number(r['wall_seconds'],2),number(r['verified_per_minute'],4),
                     number(r['minutes_per_unit'],3),number(r['tokens']),number(r['tokens_per_verified_unit'],2)])
    return table(title, ['Run','Task','Completed','Wall s','Units/min','Min/unit','Tokens','Tokens/unit'], rows,
                 'DASC 2026 §V, equations 6–8. Coverage uses the declared targets. Rates use elapsed wall time. '
                 'Cost includes failed attempts within the measured run. A dash means unavailable or undefined. '
                 'Compare only common targets and equivalent cost scopes.')


def source_table(counts, snapshots):
    rows = []
    for name, key in snapshots:
        c = counts[key]
        values = [c[k] for k in ('sysml_gumbo','gumbo','rust_verus','verus','scala')]
        total = sum(x for x in values[::2] if x is not None)
        rows.append([name, *map(number, values),number(total)])
    return table('Source lines by build', ['Snapshot','SysML + GUMBO','GUMBO subset','Rust + Verus','verus! subset',
                 'Slang / Scala','Total'], rows,
                 'Count each nonblank source line containing code once. GUMBO and verus! lines are included in their parent columns. '
                 'A verus! block may contain executable Rust. These counts measure source volume, including generated support and tests. '
                 'They do not measure lines proved or authored by Codex. Shared SysML libraries and C support are excluded. '
                 'A dash means outside this snapshot. Keep separate builds separate.')


def render(tables, section_number=1):
    if not tables:
        return ''
    parts = [f'<details id="impact" class="account"><summary><h2><small>{section_number:02}</small> Engineering impact · Source lines, tests and productivity</h2></summary>']
    for item in tables:
        parts.append('<h3>'+escape(item['title'])+'</h3><div class="scroll"><table><thead><tr>')
        parts.extend('<th>'+escape(h)+'</th>' for h in item['headers'])
        parts.append('</tr></thead><tbody>')
        for row in item['rows']:
            parts.append('<tr>'+''.join('<td>'+escape(str(x))+'</td>' for x in row)+'</tr>')
        parts.append('</tbody></table></div><p>'+escape(item['note'])+'</p>')
    return ''.join(parts)+'</details>'


@dataclass(frozen=True)
class Usage:
    model: str
    uncached: int
    cached: int
    output: int
    complete: bool = True

    def __post_init__(self):
        if not self.model or any(type(v) is not int or v < 0 for v in (self.uncached, self.cached, self.output)):
            raise ValueError('Expected a model and disjoint nonnegative token counts')

    @property
    def total(self):
        return self.uncached + self.cached + self.output

    def price(self, rate):
        """USD per million tokens for this exact model and a single applicable tier."""
        from decimal import Decimal
        if rate['model'] != self.model or not all(rate.get(k) for k in ('source','as_of','tier')):
            raise ValueError('Specify matching model, price source, date and tier')
        if not self.complete:
            return None
        amount = Decimal(0)
        for key in ('uncached','cached','output'):
            count = getattr(self,key)
            if not count:
                continue
            price = Decimal(str(rate[key]))
            if not price.is_finite() or price < 0:
                raise ValueError('Invalid price')
            amount += price * count
        return amount / 1_000_000


def receipt_usage(paths, rate=None):
    """Workbench receipts include cached input inside input_tokens."""
    import json
    seen = set()
    raw = cached = output = 0
    model = None
    complete = True
    for path in paths:
        record = json.loads(path.read_text())
        if record['call_id'] in seen or (model and model != record['model']):
            raise ValueError('Duplicate call or mixed models')
        seen.add(record['call_id'])
        model = record['model']
        result = record['result']
        u = result.get('usage') or {}
        complete &= result.get('usage_complete') is True and all(
            k in u for k in ('input_tokens','cached_input_tokens','output_tokens'))
        n,c,o = (u.get(k,0) for k in ('input_tokens','cached_input_tokens','output_tokens'))
        if any(type(x) is not int or x < 0 for x in (n,c,o)) or c > n:
            raise ValueError(f'Invalid usage in {path}')
        if rate and rate['model']==model:
            if n>rate.get('max_input_per_request',float('inf')):
                raise ValueError('Long-context request requires a separate price card')
            for event in record.get('events',[]):
                if (event.get('usage') or {}).get('cache_write_input_tokens',0):
                    raise ValueError('Separate cache write charges before using this rate card')
        raw += n-c
        cached += c
        output += o
    return Usage(model,raw,cached,output,complete)


def elapsed_seconds(start, ready):
    """Use timestamped boundaries for one continuous trajectory."""
    from datetime import datetime
    if start is None or ready is None:
        return None
    a,b = (datetime.fromisoformat(t.replace('Z','+00:00')) for t in (start,ready))
    if a.utcoffset() is None or b.utcoffset() is None or b < a:
        raise ValueError('Expected ordered timezone-aware boundaries')
    return (b-a).total_seconds()


def compare_tasks(records, title, labels, note):
    """Build independent axes from unrounded metrics, preserving unknown values."""
    if len(records)!=2 or len(labels)!=2 or records[0]['endpoint']!=records[1]['endpoint']:
        raise ValueError('Two configurations at a shared checkpoint are required')
    metrics = []
    for field, caption, digits in [
        ('coverage','Checkpoint completion',0),
        ('verified_per_minute','Completed tasks per wall minute',4),
        ('tokens_per_verified_unit','Context tokens per completed task',2),
        ('dollars_per_verified_unit','Estimated USD per completed task',2),
        ('tokens','Recorded context tokens',0),
        ('dollars','Estimated total USD',2)]:
        values = []
        for r in records:
            n = r[field]
            if field=='coverage':
                text=f"{r['completed']}/{r['targets']} · {n:.1%}"
            elif field.endswith('_per_verified_unit') and not r['completed']:
                text='Undefined · 0 completed'
            elif n is None:
                text='Wall time unavailable' if field=='verified_per_minute' else 'Unpriced' if field.startswith('dollars') else 'Unmetered'
            else:
                text=('$' if field.startswith('dollars') else '')+number(n,digits)
            values.append(dict(value=n, text=text))
        metrics.append(dict(title=caption, maximum=1 if field=='coverage' else None, values=values))
    return dict(title=title, names=labels, note=note, metrics=metrics)


def task_figure(data):
    """Render accessible paired bars. Missing observations have no bar."""
    import math
    cards=[]
    for metric in data['metrics']:
        entries=metric['values']
        observed=[v['value'] for v in entries if v['value'] is not None]
        if any(type(v) not in (float,int) or v<0 or not math.isfinite(v) for v in observed):
            raise ValueError('Invalid cost or rate')
        scale=metric['maximum'] or max(observed,default=0) or 1
        if type(scale) not in (float,int) or not math.isfinite(scale) or scale<=0:
            raise ValueError('Invalid scale')
        label=escape(metric['title'])
        rows=[]
        for i,(name,item) in enumerate(zip(data['names'],entries)):
            n=item['value']
            who=escape(name)
            text=escape(item['text'])
            meter='' if n is None else (f'<meter aria-label="{who} · {label}" aria-valuetext="{text}" '
                                        f'min="0" max="{scale}" value="{n}"></meter>')
            rows.append(f'<div class="costrow s{i}"><span>{who}</span><strong>{text}</strong>{meter}</div>')
        cards.append(f'<div class="pair"><b>{label}</b>{"".join(rows)}</div>')
    return (f'<figure class="costfig"><h2>{escape(data["title"])}</h2>'
            f'<figcaption>{escape(data["note"])}</figcaption><div class="costgrid">{"".join(cards)}</div></figure>')


def approval_scope(original, approved, verified, deferred=()):
    """Count distinct requirement IDs after reconciling revisions to their original IDs."""
    groups=[]
    for ids in (original,approved,verified,deferred):
        ids=list(ids)
        if len(ids)!=len(set(ids)):
            raise ValueError('Duplicate requirement ID')
        groups.append(set(ids))
    initial,scope,passed,later=groups
    if scope & later or not (passed|later) <= initial|scope:
        raise ValueError('Unreconciled approval scope')
    return dict(original=(len(initial & passed),len(initial)),approved=(len(scope & passed),len(scope)),
                unfinished=sorted(scope-passed),deferred=sorted(later),added=sorted(scope-initial),
                outside=sorted(initial-scope-later))
