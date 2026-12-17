"""Read-only, on-demand file links derived from a review's recorded lineage.

This presentation layer never participates in approval fingerprints. IDs select
server-derived descriptors, not client filesystem paths or arbitrary objects.
"""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

from .config import PolicyError, digest, relative_file
from .evidence_review import CATEGORIES
from .storage import safe_child
from .traceability import Traceability

LIMIT = 4 * 1024 * 1024
MAX_FILES = 250
GUIDANCE = Path(__file__).resolve().parents[1] / 'review-guidance.json'


def _read(path):
    # Walk with anchored descriptors: ancestor swaps cannot redirect this open.
    # NONBLOCK avoids hanging if a regular file is replaced by a FIFO.
    path = Path(path).absolute()
    directory = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise PolicyError('File is not a regular review file')
            data = stream.read(LIMIT + 1)
    finally:
        os.close(directory)
    if len(data) > LIMIT:
        raise PolicyError('File exceeds the 4 MiB review limit')
    return data


class ReviewFiles:
    def __init__(self, controller):
        self.controller = controller
        self.store = controller.store
        self.trace = Traceability(controller)

    def _catalog(self, review_id, gate):
        if not isinstance(review_id, str) or not re.fullmatch('[0-9a-f]{64}', review_id):
            raise PolicyError('Choose an evidence review')
        review = self.store.read_record('evidence_review', review_id)
        if gate not in set(CATEGORIES) | set(review.get('declared_gates', [])):
            raise PolicyError('Check is not part of this review')
        scope = self.store.read_record('scoped_rulebook', review['scope_id'])
        result = self.store.read_record('development_result', scope['result_id'])
        task = self.store.read_record('development_task', result['task_id'])
        run_id = result['generated_run_id']
        run = self.store.get(run_id)
        files, unavailable = [], []

        def full():
            if len(files) < MAX_FILES:
                return False
            message = 'File list limited to 250 recorded files.'
            if message not in unavailable:
                unavailable.append(message)
            return True

        def add(label, path, kind, description, resolver):
            identity = digest({'review': review_id, 'gate': gate, 'resolver': resolver})
            if any(f['id'] == identity for f in files):
                return
            if full():
                return
            files.append({'id': identity, 'label': label, 'path': str(path), 'kind': kind,
                          'scope': description, '_resolver': resolver})

        def attempt(label, action):
            try:
                action()
            except (PolicyError, OSError, ValueError, KeyError, TypeError) as exc:
                unavailable.append(label + ': ' + str(exc))

        def record(kind, key, label, description, field=None):
            value = self.store.read_record(kind, key)
            if field and field not in value:
                raise PolicyError('Recorded text is unavailable')
            add(label, self.store.root / 'objects' / (key + '.json'), 'record', description,
                {'type': 'record', 'kind': kind, 'key': key, 'field': field})

        def inputs(source_run, reference=False, primary_only=False):
            manifest = self.trace.manifest(source_run)
            names = sorted(manifest['files'], key=lambda n: (n != task.get('target_file'), n))
            if reference or primary_only:
                names = [task['target_file']]
            for name in names:
                if full(): break
                relative_file(name)
                if name not in manifest['files']:
                    raise PolicyError('Target is absent from the recorded reference snapshot')
                label = ('Golden reference · ' if reference else 'Model input · ') + name
                add(label, self.store.root / 'runs' / source_run / 'candidate' / name, 'source',
                    'Exact recorded input snapshot for human review; not exported to a model.' +
                    (' Evaluator-only golden reference.' if reference else ''),
                    {'type': 'input', 'run': source_run, 'relative': name,
                     'sha256': manifest['files'][name], 'reference': reference})

        # Small records and diagnostics first; large source lists are lower down.
        record('development_task', task['id'], 'English requirements (recorded)',
               'Recorded task English, shown from its immutable task record; not a new extraction.',
               'requirements') if task.get('requirements') else unavailable.append('No task English is recorded.')
        attempt('Primary model snapshot', lambda: inputs(run_id, primary_only=True))
        reference_run = result.get('reference_run_id') or task.get('baseline_run_id')
        if reference_run:
            attempt('Golden snapshot', lambda: inputs(reference_run, True))
        raw = next((g for g in (run.get('result') or {}).get('gates', []) if g['gate'] == gate), {})
        if raw.get('evidence'):
            ref = raw['evidence']
            key = ref.get('sha256', '')
            if re.fullmatch('[0-9a-f]{64}', key):
                add('Executed check report · ' + gate, self.store.root / 'objects' / (key + '.json'),
                    'evidence', 'Recorded executed adapter output, including its failures and limitations.',
                    {'type': 'evidence', 'run': run_id, 'sha256': key})
        else:
            unavailable.append('No executed model-gate report is recorded for this check. Related files below do not establish a pass.')
        if gate in {'architecture', 'semantic_similarity'} and review.get('semantic_policy'):
            key = review['semantic_policy']['assessment_id']
            def comparison():
                assessment = self.store.read_record('development_graph_assessment', key)
                if assessment['result_id'] != result['id']:
                    raise PolicyError('Comparison belongs to another result')
                record('development_graph_assessment', key, 'Architecture and semantic comparison',
                       'Recorded comparison; opening it does not recheck its freshness or prove equivalence.')
            attempt('Comparison', comparison)

        # Static guidance is associated with an exact review, never inferred from
        # filenames found in logs. It is explicitly not executed evidence.
        def guidance():
            entries = json.loads(GUIDANCE.read_text()).get(review_id, {}).get(gate, []) if GUIDANCE.exists() else []
            repository = Path(__file__).resolve().parents[2]
            for entry in entries:
                if full(): break
                relative = relative_file(entry['path'])
                if not relative.startswith('reports/demo/') or Path(relative).suffix not in {'.md', '.txt', '.json', '.patch'}:
                    raise PolicyError('Guidance must be an explicitly mapped demonstration document')
                path = safe_child(repository, relative)
                try:
                    data = _read(path)
                    add(entry['label'], path, 'guidance', entry['scope'],
                        {'type': 'file', 'root': str(repository), 'relative': relative,
                         'sha256': hashlib.sha256(data).hexdigest()})
                except (PolicyError, OSError) as exc:
                    unavailable.append(entry['label'] + ': ' + str(exc))
        attempt('Review guidance', guidance)

        # Engineering reports are explicitly registered to this model run. Their
        # mutable paths are not proof by themselves: show the inspected revision,
        # and bind source links to the report's own checked source manifest.
        def engineering(job, system=False):
            if job['model_run_id'] != run_id:
                raise PolicyError('Implementation report belongs to a different model')
            root = self.store.root.parent.parent
            relative = str(Path(job['report_path']).relative_to(root))
            if not relative.startswith('reports/demo/') or Path(relative).suffix != '.json':
                raise PolicyError('Report is outside the registered demonstration scope')
            path = safe_child(root, relative)
            data = _read(path)
            report = json.loads(data)
            if report.get('source_run_id') != run_id or report.get('workspace') != job['workspace']:
                raise PolicyError('Report lineage differs from the registered job')
            name = 'System proof report' if system else 'Rust / Verus / GUMBOX report'
            add(name, path, 'engineering', 'Registered report revision; consult Results for current proof status and scope.',
                {'type': 'file', 'root': str(root), 'relative': relative,
                 'sha256': hashlib.sha256(data).hexdigest()})
            workspace_relative = str(Path(job['workspace']).relative_to(root))
            if not workspace_relative.startswith('.scp-workbench/'):
                raise PolicyError('Implementation workspace is outside the registered scope')
            workspace = safe_child(root, workspace_relative)
            for name, expected in sorted((report.get('source_rs_sha256') or report.get('implementation_manifest') or {}).items()):
                if full(): break
                if Path(name).suffix != '.rs':
                    continue
                relative_file(name)
                path = safe_child(workspace, name)
                add('Rust source · ' + name, path, 'source',
                    'Implementation source at the hash recorded by this report; no proof is run by opening it.',
                    {'type': 'file', 'root': str(root), 'relative': workspace_relative + '/' + name,
                     'sha256': expected})
        job_id = review.get('engineering_job_id')
        if job_id:
            attempt('Implementation files', lambda: engineering(self.store.read_record('engineering_execution_job', job_id)))
        def bounded_records(kind):
            keys = self.store.db.execute('SELECT id FROM records WHERE kind=? ORDER BY rowid DESC LIMIT 201', (kind,)).fetchall()
            if len(keys) > 200:
                unavailable.append(kind + ': only the latest 200 records were inspected.')
            for key in keys[:200]:
                if full(): break
                yield self.store.read_record(kind, key[0])

        if gate in {'integration_constraints', 'configured_formal_verification', 'INTERNAL_ASSUMPTION_PROPAGATION', 'PROPOSED-ASSUMPTION-DISCHARGE', 'PROPOSED-STATE-TIME-COMPOSITION'}:
            for job in bounded_records('system_verification_job'):
                if job.get('model_run_id') == run_id:
                    attempt('System files', lambda job=job: engineering(job, True))

        attempt('Model snapshots', lambda: inputs(run_id))
        for candidate_id in task.get('candidate_ids', []):
            if full(): break
            def candidate(candidate_id=candidate_id):
                rule = self.store.read_record('candidate_rule', candidate_id)
                if gate in rule['record'].get('validation_gate_ids', []):
                    record('candidate_rule', candidate_id, 'Supplied rule · ' + rule['record'].get('id', candidate_id[:8]),
                           'Rule supplied to this task declaring this check; this does not prove causal use or qualification.')
            attempt('Rule candidate', candidate)
        for repair in bounded_records('repair_candidate'):
            if repair.get('run_id') == run_id:
                add('Repair proposal · ' + repair.get('issue', repair['id'][:8]),
                    'Recorded repair ' + repair['id'][:12] + ' (diff view)', 'repair',
                    'Exact recorded provisional change; viewing does not approve or apply it.',
                    {'type': 'repair', 'key': repair['id']})
        return {'files': files, 'unavailable': unavailable}

    def catalog(self, review_id, gate):
        result = self._catalog(review_id, gate)
        return {**result, 'files': [{k: v for k, v in item.items() if k != '_resolver'} for item in result['files']]}

    def view(self, review_id, gate, file_id):
        item = next((f for f in self._catalog(review_id, gate)['files'] if f['id'] == file_id), None)
        if item is None:
            raise PolicyError('File is not linked to this review/check, or changed; reopen the file list')
        resolver = item['_resolver']
        kind = resolver['type']
        freshness = {}
        if kind == 'input':
            value = self.trace.input(resolver['run'], resolver['relative'])
            text = value['text']
            freshness = {'original_source_current': value['original_source_current']}
        elif kind == 'evidence':
            self._object_size(resolver['sha256'])
            text = json.dumps(self.trace.evidence(resolver['run'], resolver['sha256'])['record'], indent=2)
        elif kind == 'record':
            self._object_size(resolver['key'])
            value = self.store.read_record(resolver['kind'], resolver['key'])
            text = value[resolver['field']] if resolver['field'] else json.dumps(value, indent=2)
        elif kind == 'repair':
            from .repairs import Repairs
            value = Repairs(self.controller).diff(resolver['key'])
            text = '\n'.join(value['patches'].values())
        else:
            data = _read(safe_child(resolver['root'], resolver['relative']))
            if hashlib.sha256(data).hexdigest() != resolver['sha256']:
                raise PolicyError('Linked file changed since its recorded revision; content not shown')
            text = data.decode('utf-8')
        if not isinstance(text, str) or len(text.encode()) > LIMIT:
            raise PolicyError('File exceeds the 4 MiB text viewer limit')
        return {k: v for k, v in item.items() if k != '_resolver'} | {
            'text': text, **freshness,
            'integrity': 'Linked revision checked on open. Guidance and reports retain their stated scope; viewing is not validation.' +
            (' Original working source differs from this recorded snapshot.' if freshness.get('original_source_current') is False else '')}

    def _object_size(self, key):
        if safe_child(self.store.root, 'objects/' + key + '.json').stat().st_size > LIMIT:
            raise PolicyError('Evidence exceeds the 4 MiB review limit')
