"""Small display-only indexes. No summary authorizes a decision or asserts freshness."""
from .config import PolicyError


def page_args(query):
    try:
        offset=int(query.get('offset',['0'])[0]);limit=int(query.get('limit',['10'])[0])
    except (ValueError,TypeError,IndexError):raise PolicyError('Invalid page')
    if offset<0 or not 1<=limit<=25:raise PolicyError('Page limit must be 1–25 and offset nonnegative')
    return offset,limit


def evidence_index(store, query):
    offset,limit=page_args(query)
    total=store.db.execute("SELECT count(*) FROM records WHERE kind='evidence_review'").fetchone()[0]
    rows=store.db.execute("SELECT id FROM records WHERE kind='evidence_review' ORDER BY rowid DESC LIMIT ? OFFSET ?",(limit,offset)).fetchall()
    items=[]
    for row in rows:
        review=store.read_record('evidence_review',row[0])
        scope=store.read_record('scoped_rulebook',review['scope_id'])
        result=store.read_record('development_result',scope['result_id'])
        task=store.read_record('development_task',result['task_id'])
        items.append({'id':row[0],'example':task.get('target_file','Recorded model'),
            'title':scope.get('title','Recorded review'),'engineering_job_id':review.get('engineering_job_id'),
            'supersedes':review.get('supersedes'),'status':'RECORDED_NOT_RECHECKED'})
    # A bounded selector, not an assertion that a historical run is current.
    # Latest row per example/book combination is checked only when opened.
    current=[];seen=set();superseded=set()
    recent=store.db.execute("SELECT id FROM records WHERE kind='evidence_review' ORDER BY rowid DESC LIMIT 200").fetchall()
    for row in recent:
        review=store.read_record('evidence_review',row[0])
        if review.get('supersedes'):superseded.add(review['supersedes'])
        if row[0] in superseded or review.get('historical_successor'):continue
        scope=store.read_record('scoped_rulebook',review['scope_id'])
        result=store.read_record('development_result',scope['result_id'])
        task=store.read_record('development_task',result['task_id'])
        key=(task.get('target_file','Recorded model'),tuple(sorted(task.get('candidate_ids',[]))))
        if key in seen:continue
        seen.add(key)
        current.append({'id':row[0],'example':key[0],'title':scope.get('title','Recorded review'),
            'candidate_ids':list(key[1]),'status':'RECORDED_NOT_RECHECKED'})
        if len(current)>=20:break
    return {'items':items,'offset':offset,'limit':limit,'total':total,
        'current_examples':current,'selector_limit':20,'selector_scan_limit':200,
        'selector_notice':'Latest recorded review per example and selected rule revisions within the last 200 reviews. Freshness is checked when opened; older revisions remain in history.',
        'notice':'History index only. Open a review to check current evidence; all approval actions independently validate their exact scope.'}
