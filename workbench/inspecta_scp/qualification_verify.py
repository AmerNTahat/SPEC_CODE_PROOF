"""Independent scoped qualification checks and DSSE verification, without SQLite.

The trusted signer records observations; this adapter checks their bindings and
scope arithmetic. It checks the architecture witness and recomputes similarity,
not solver proofs or causal usefulness of a supplied rule bundle.
"""
from collections import Counter
import argparse
import copy
import json
from pathlib import Path
import re

from securesystemslib.dsse import Envelope
from securesystemslib.signer import Key
from .config import PolicyError, canonical, digest, relative_file
from .storage import safe_child, sha_file
from .verify_attestation import STATEMENT_TYPE, PAYLOAD_TYPE
from .evidence_review import FORMAL, score_evidence

PREDICATE_TYPE = 'urn:inspecta-scp:scoped-rulebook-qualification:v1'


def _require(condition, message):
    if not condition:
        raise PolicyError(message)


def without_id(value):
    return {k: v for k, v in value.items() if k != 'id'}


def qualification_record(snapshot):
    """Canonical identity shared by storage and independent verification."""
    return {'review_id': snapshot['review_id'], 'candidate_ids': snapshot['candidate_ids'],
            'snapshot': snapshot, 'snapshot_sha256': digest(snapshot),
            'dependency_run_ids': [r['id'] for r in snapshot['runs']],
            'dependency_records': [{'kind': r['kind'], 'id': r['id'], 'sha256': r['id']} for r in snapshot['records']],
            'artifact_dependencies': snapshot['artifact_dependencies']}


def safe_external(path):
    path = Path(path).absolute()
    _require(not any(p.is_symlink() for p in [path, *path.parents]), 'Unsafe external dependency')
    return path


def assess(snapshot, read_artifact=None):
    """Validate a controller snapshot; return honest incomplete/accepted status.

    Required checks come from the run AND each candidate revision, not caller
    supplied progress counts. Exclusions never change the original observations.
    """
    _require(snapshot.get('schema_version') == 1, 'Unsupported qualification snapshot')
    records = {}
    for entry in snapshot['records']:
        value = entry['value']
        _require(value['id'] == entry['id'] == digest(without_id(value)), 'Changed immutable qualification record')
        key = (entry['kind'], entry['id'])
        _require(key not in records, 'Duplicate qualification record')
        records[key] = value

    def record(kind, key):
        _require((kind, key) in records, 'Missing qualification dependency: ' + kind)
        return records[kind, key]

    def obj(ref):
        sha = ref.get('sha256')
        _require(ref.get('path') == 'objects/' + str(sha) + '.json', 'Unbound evidence path')
        value = snapshot['objects'].get(sha)
        _require(value is not None and digest(value) == sha, 'Missing or changed executed evidence')
        return value

    for sha, value in snapshot['objects'].items():
        _require(digest(value) == sha, 'Changed evidence object')
    dependencies = {d['path']: d for d in snapshot['artifact_dependencies']}
    _require(len(dependencies) == len(snapshot['artifact_dependencies']), 'Duplicate artifact dependency')

    def artifact(path):
        _require(path in dependencies, 'Unbound artifact: ' + path)
        data = read_artifact(path) if read_artifact else safe_external(path).read_bytes()
        import hashlib
        _require(hashlib.sha256(data).hexdigest() == dependencies[path]['sha256'], 'Changed artifact: ' + path)
        return data

    review = record('evidence_review', snapshot['review_id'])
    scope = record('scoped_rulebook', review['scope_id'])
    result = record('development_result', scope['result_id'])
    task = record('development_task', result['task_id'])
    candidates = [record('candidate_rule', key) for key in snapshot['candidate_ids']]
    _require(bool(candidates) and sorted(task['candidate_ids']) == sorted(scope['candidate_ids']) == sorted(snapshot['candidate_ids']), 'Wrong candidate revision bundle')
    _require(scope['task_id'] == task['id'], 'Scope belongs to another task')
    runs = {run['id']: run for run in snapshot['runs']}
    _require(len(runs) == len(snapshot['runs']), 'Duplicate run')
    for run in runs.values():
        _require(run['state'] in {'CHECKED', 'FAILED', 'BLOCKED', 'CANCELLED', 'BUDGET_EXHAUSTED'}, 'Unfinished qualification run')
        _require(digest(run['config']) == run['config_hash'], 'Changed run configuration')
        _require(run['manifest']['source_root'] == run['config']['project'], 'Manifest belongs to another source root')
        for relative, expected in run['manifest']['files'].items():
            path = str(safe_child(Path(run['config']['project']), relative_file(relative)))
            _require(dependencies.get(path, {}).get('sha256') == expected, 'Source manifest is not pinned')
            artifact(path)
        gates = (run.get('result') or {}).get('gates', [])
        _require(len({g['gate'] for g in gates}) == len(gates), 'Duplicate gate evidence')
        for gate in gates:
            if gate.get('evidence'):
                evidence = obj(gate['evidence'])
                while 'capture_evidence' in evidence:
                    evidence = obj(evidence['capture_evidence'])
                if 'config_sha256' in evidence:
                    _require(evidence['config_sha256'] == run['config_hash'] and evidence['input_manifest_sha256'] == digest(run['manifest']), 'Substituted gate evidence')
    _require(result['generated_run_id'] in runs and result.get('reference_run_id') in runs, 'Generated and golden runs required')
    run = runs[result['generated_run_id']]
    gates = {g['gate']: g for g in (run.get('result') or {}).get('gates', [])}
    approvals = {}
    for approval in snapshot['approvals']:
        raw = record('approval', approval['id'])
        _require(all(approval[k] == raw[k] for k in raw), 'Changed approval subject')
        _require(raw['subject_digest'] == digest(raw['subject']), 'Changed approval digest')
        _require(approval['id'] not in approvals, 'Duplicate approval')
        approvals[approval['id']] = approval

    def approved(action, subject):
        return [a for a in approvals.values() if a['action'] == action and a['subject'] == subject and a['status'] == 'APPROVED' and a.get('reviewer')]

    prerequisite_blockers = []
    task_approval = [a for a in approvals.values() if a['action'] == 'approve_development_task'
                     and a['subject'].get('task_id') == task['id'] and a['subject'].get('task_digest') == digest(task)
                     and a['status'] == 'APPROVED']
    if not task_approval:
        prerequisite_blockers.append('Exact current development-task approval required')
    for kind, key in [('prepared_requirements', task.get('prepared_requirements_id')),
                      ('capability_scope', task.get('capability_scope_id'))]:
        if key:
            value = record(kind, key)
            action = 'approve_prepared_requirements' if kind == 'prepared_requirements' else 'approve_capability_scope'
            if not any(a['status'] == 'APPROVED' and a['action'] == action and key in a['subject'].values() for a in approvals.values()):
                prerequisite_blockers.append('Current reviewed ' + kind + ' required')
    for plan_id in {task.get('plan_id'), task.get('validation_plan_id')} - {None}:
        plan = record('learning_plan', plan_id)
        if not any(a['status'] == 'APPROVED' and a['action'] == 'approve_learning_plan'
                   and a['subject'].get('plan_id') == plan_id and a['subject'].get('plan_digest') == digest(plan) for a in approvals.values()):
            prerequisite_blockers.append('Current learning-plan approval required')

    observed = snapshot['review_observation']
    _require(observed['id'] == review['id'], 'Wrong qualification review')
    evidence_rows = [{k: v for k, v in row.items() if k not in {'obligations', 'included_passed', 'included_total'}} for row in observed['rows']]
    _require(digest({'scope_fingerprint': observed['scope_fingerprint'], 'rows': evidence_rows}) == observed['evidence_fingerprint'], 'Reviewed evidence fingerprint differs')
    _require(digest({'review': review, 'evidence': observed['evidence_fingerprint'], 'exclusions': observed['exclusions'], 'blockers': observed['blockers']}) == observed['fingerprint'], 'Human approval is bound to another review snapshot')
    reviewed_rows = {row['id']: row for row in observed['rows']}
    _require(len(reviewed_rows) == len(observed['rows']), 'Duplicate reviewed check')
    accepted = approved('accept_evidence_scope', {'review_id': review['id'], 'fingerprint': observed['fingerprint']})
    excluded = {}
    for item in observed['exclusions']:
        raw = record('evidence_exclusion', item['id'])
        _require(raw['review_id'] == review['id'], 'Exclusion belongs to another review')
        effective = raw['evidence_fingerprint'] == observed['evidence_fingerprint'] and bool(approved('approve_evidence_exclusion', {'exclusion_id': raw['id'], 'digest': digest(raw)}))
        _require(bool(item['effective']) == effective, 'Unapproved or stale exclusion')
        if effective:
            _require(review['policy'] == 'partial' and raw['reason_code'] in {'TOOL_LIMITATION', 'GOLDEN_COVERAGE', 'DEFERRAL'} and raw['reason'].strip() and raw['revisit'].strip(), 'Invalid exclusion policy')
            excluded[raw['target']] = raw

    required = set(run['config']['required_gates']) | set(review['declared_gates'])
    required.update(g for c in candidates for g in c['record'].get('validation_gate_ids', []))
    required.discard('review')
    required.update({'parse_type', 'architecture_capture', FORMAL, 'semantic_similarity'})
    checks = {}
    for name in required - {'semantic_similarity'}:
        gate = gates.get(name, {})
        if name in reviewed_rows and not (review.get('engineering_job_id') and name in {FORMAL, 'verus', 'gumbox'}):
            _require(reviewed_rows[name].get('evidence') == gate.get('evidence'), 'Approved check evidence was substituted')
        evidence = obj(gate['evidence']) if gate.get('evidence') else {}
        scores = score_evidence(name, evidence)
        items = scores['items'] or [{'id': name, 'status': gate.get('status', 'NOT_RUN')}]
        checks[name] = {'status': gate.get('status', 'NOT_RUN'), 'items': items,
                        'mapped': bool(scores['items']), 'has_evidence': bool(gate.get('evidence')), 'unit': scores['unit']}

    # Recompute Rust component outcomes from the bound raw report and source.
    if review.get('engineering_job_id'):
        job = record('engineering_execution_job', review['engineering_job_id'])
        _require(all(reviewed_rows[name].get('evidence') == {'engineering_job_id': job['id']} for name in [FORMAL, 'verus', 'gumbox']), 'Approved implementation report differs')
        _require(job['model_run_id'] == run['id'], 'Engineering report belongs to another model')
        report = json.loads(artifact(job['report_path']))
        _require(report['source_run_id'] == run['id'] and report['workspace'] == job['workspace'], 'Wrong engineering lineage')
        _require(report.get('source_rs_preserved') is True and not report.get('stopped'), 'Incomplete engineering report')
        manifest = report.get('implementation_manifest')
        _require(bool(manifest) and bool(report.get('source_rs_sha256')), 'Complete implementation manifest required')
        for name, expected in {**report['source_rs_sha256'], **manifest}.items():
            path = str(safe_child(job['workspace'], name))
            _require(dependencies.get(path, {}).get('sha256') == expected, 'Unbound implementation configuration')
            artifact(path)
        groups = {}
        for check in report.get('checks', []):
            group = groups.setdefault(check['crate'], {})
            _require(check['kind'] not in group, 'Duplicate component check')
            group[check['kind']] = check
        formal, verus, tests = [], [], []
        expected = sorted({Path(n).parts[1] for n in report['source_rs_sha256'] if n.startswith('crates/') and '/src/component/' in n and n.endswith('_app.rs')})
        for crate in expected:
            component = groups.get(crate, {})
            proof = component.get('verus', {})
            summaries = re.findall(r'verification results:: (\d+) verified, (\d+) errors', proof.get('stdout', '') + '\n' + proof.get('stderr', ''))
            passed = proof.get('exit_code') == 0 and bool(summaries) and int(summaries[-1][0]) > 0 and all(int(e) == 0 for _, e in summaries)
            source = artifact(str(safe_child(job['workspace'], 'crates/' + crate + '/src/component/' + crate + '_app.rs'))).decode()
            formal.extend({'id': crate + '/' + name, 'requirement': 'Generated contract ' + name, 'contract': name, 'status': 'PASS' if passed else 'UNKNOWN'} for name in re.findall(r'// (?:guarantee|case) (\S+)', source))
            verus.append({'id': crate, 'status': 'PASS' if passed else 'FAIL'})
            testing = component.get('gumbo_tests', {})
            tests.extend({'id': crate + '/' + name, 'status': 'PASS' if status == 'ok' and testing.get('exit_code') == 0 else 'FAIL'} for name, status in re.findall(r'^test (\S+) \.\.\. (ok|FAILED|ignored)', testing.get('stdout', ''), re.M) if 'gumbo' in name.lower())
        for name, items in [(FORMAL, formal), ('verus', verus), ('gumbox', tests)]:
            required.add(name)
            checks[name] = {'status': 'PASS' if items and all(i['status'] == 'PASS' for i in items) else 'FAIL', 'items': items, 'mapped': True, 'has_evidence': True, 'unit': 'named generated contracts' if name == FORMAL else 'component results'}

    blockers, covered = list(prerequisite_blockers), []
    semantic = review.get('semantic_policy')
    if not semantic:
        blockers.append('Configured post-architecture similarity evidence required')
    else:
        assessment = record('development_graph_assessment', semantic['assessment_id'])
        _require(reviewed_rows['semantic_similarity'].get('evidence') == {'assessment_id': assessment['id']}, 'Approved comparison evidence differs')
        _require(assessment['result_id'] == result['id'], 'Comparison belongs to another example')
        threshold = semantic['max_distance']
        _require(type(threshold) in (int, float) and 0 <= threshold <= .3, 'Comparison threshold exceeds authorized ceiling')
        from .graph_equivalence import graph_from_air
        from .contract_similarity import compare_contract_features
        values, snapshots = [], []
        for key, sid in zip(['reference_run_id', 'generated_run_id'], assessment['snapshot_ids']):
            snap = record('architecture_snapshot', sid)
            observed_run = runs[result[key]]
            capture = next((g for g in observed_run['result']['gates'] if g['gate'] == 'architecture_capture' and g['status'] == 'PASS'), {})
            _require(capture.get('snapshot_id') == sid and snap['run_id'] == observed_run['id'] and snap['config_hash'] == observed_run['config_hash'], 'Architecture snapshot binding changed')
            snapshots.append(snap)
            values.append(obj(snap['normalized']))
        _require(len(values) == 2 and snapshots[0]['tool_identity'] == snapshots[1]['tool_identity'] and snapshots[0]['normalization'] == snapshots[1]['normalization'], 'Architecture capture tools differ')
        graphs = [graph_from_air(value) for value in values]
        adaptation = assessment.get('approved_adaptation')
        if adaptation:
            a = approvals.get(adaptation['approval_id'], {})
            _require(a.get('status') == 'APPROVED' and a.get('action') == 'approve_architecture' and a['subject'].get('kind') == 'engineering_proposal', 'Unapproved architecture adaptation')
            subject = a['subject']
            _require(dependencies.get(subject['artifact'], {}).get('sha256') == subject['sha256'], 'Adaptation artifact not bound')
            artifact(subject['artifact'])
            lineage, parent = set(), result
            while parent['id'] not in lineage:
                lineage.add(parent['id'])
                if not parent.get('parent_result_id'):
                    break
                parent = record('development_result', parent['parent_result_id'])
            matches = [p for p in json.loads(subject['proposal']) if p['result_id'] in lineage]
            _require(len(matches) == 1 and matches[0]['exact_candidate_additions'] == adaptation['exact_candidate_additions'], 'Adaptation does not cover this result lineage')
            for change in adaptation['exact_candidate_additions']:
                attrs = graphs[1]['nodes'].get(change['node'], {})
                _require(change['property'] in attrs.get('properties', []), 'Changed adapted property')
                attrs['properties'].remove(change['property'])
        witness = assessment['graph'].get('mapping')
        left, right = graphs
        if assessment['graph']['status'] == 'PASS':
            _require(isinstance(witness, dict) and set(witness) == set(left['nodes']) and set(witness.values()) == set(right['nodes']) and len(set(witness.values())) == len(witness), 'Missing complete architecture witness')
            _require(all(left['nodes'][a] == right['nodes'][b] for a, b in witness.items()) and Counter((witness[a], witness[b], label) for a, b, label in left['edges']) == Counter(map(tuple, right['edges'])), 'Invalid directed architecture witness')
        else:
            blockers.append('Architecture comparison did not pass: ' + assessment['graph']['status'])
        similarity = compare_contract_features(*values, assessment['graph'])
        _require(similarity == assessment['similarity_assistance'], 'Substituted semantic comparison')
        distance = similarity['cosine_distance']
        if distance is None or distance > threshold:
            blockers.append('Configured contract-feature similarity criterion did not pass')
        checks['semantic_similarity'] = {'status': 'PASS' if distance is not None and distance <= threshold else 'FAIL', 'items': [{'id': 'semantic_similarity', 'status': 'PASS' if distance is not None and distance <= threshold else 'FAIL'}], 'mapped': False, 'has_evidence': True, 'unit': similarity['representation']}

    protected = {'parse_type', 'architecture_capture', 'architecture', 'semantic_similarity'}
    valid_targets = set()
    included = passing = excluded_count = 0
    for name in sorted(required):
        check = checks.get(name, {'items': [{'id': name, 'status': 'NOT_RUN'}], 'mapped': False, 'has_evidence': False, 'status': 'NOT_RUN'})
        remaining = []
        _require(len({i['id'] for i in check['items']}) == len(check['items']), 'Duplicate obligation')
        for item in check['items']:
            target = name + ':' + item['id'] if check['mapped'] else name
            valid_targets.add(target)
            outside = target in excluded
            _require(not outside or name not in protected, 'Architecture, similarity and parse checks cannot be excluded')
            _require(not outside or name != FORMAL or check['mapped'], 'Entire formal gate cannot be excluded')
            if outside:
                excluded_count += 1
            else:
                included += 1
                success = item['status'] == 'PASS' and check['has_evidence'] and check['status'] not in {'UNKNOWN', 'NOT_RUN', 'STALE'}
                passing += bool(success)
                remaining.append(success)
                if not success:
                    blockers.append(target + ': ' + item['status'])
            covered.append({'target': target, 'original_status': item['status'], 'excluded': outside})
        if name == FORMAL and (not remaining or not all(remaining)):
            blockers.append('Nonempty passing formal scope required')
    _require(set(excluded) <= valid_targets, 'Exclusion target not in declared inventory')
    if not accepted:
        blockers.append('Exact human qualification approval required')
    if observed.get('blockers'):
        blockers.extend(observed['blockers'])
    qualified = not blockers
    return {'status': 'ACCEPTED_SCOPED_QUALIFICATION' if qualified else 'INCOMPLETE', 'qualified': qualified,
            'blockers': sorted(set(blockers)), 'human_accepted': bool(accepted),
            'candidate_ids': snapshot['candidate_ids'], 'review_id': review['id'], 'result_id': result['id'],
            'example': task.get('target_file'), 'checks': checks, 'inventory': covered,
            'coverage': {'included_passed': passing, 'included_total': included, 'excluded': excluded_count, 'declared_total': included + excluded_count,
                         'english_requirement_coverage': 'UNKNOWN', 'unit': 'declared gates or mapped obligations; not an overall correctness percentage'},
            'transfer': 'NOT_ESTABLISHED', 'causal_rule_use': 'NOT_ESTABLISHED', 'whole_system_acceptance': False,
            'scope': 'Exact supplied rule bundle on this reviewed example, conditional on recorded assumptions and exclusions'}


def verify_qualification(bundle, policy, trust):
    bundle = safe_external(bundle)
    envelope = Envelope.from_dict(copy.deepcopy(json.loads(safe_child(bundle, 'envelope.json').read_text())))
    _require(envelope.payload_type == PAYLOAD_TYPE, 'Unexpected DSSE payload type')
    _require(isinstance(trust, dict) and set(trust) == {'keys', 'threshold'} and type(trust['threshold']) is int and 1 <= trust['threshold'] <= len(trust['keys']), 'Positive external trust threshold required')
    signers = envelope.verify([Key.from_dict(k, copy.deepcopy(v)) for k, v in trust['keys'].items()], trust['threshold'])
    statement = json.loads(envelope.payload)
    _require(statement.get('_type') == STATEMENT_TYPE and statement.get('predicateType') == PREDICATE_TYPE, 'Unexpected qualification predicate')
    _require(statement['predicate']['policy_sha256'] == digest(policy), 'Independent qualification policy differs')
    names = {}
    for subject in statement['subject']:
        name = relative_file(subject['name'])
        _require(name != 'envelope.json' and name not in names and set(subject['digest']) == {'sha256'}, 'Invalid attestation subject')
        _require(sha_file(safe_child(bundle, name)) == subject['digest']['sha256'], 'Changed qualification subject')
        names[name] = subject['digest']['sha256']
    actual = {p.relative_to(bundle).as_posix() for p in bundle.rglob('*') if p.is_file() and p != bundle / 'envelope.json'}
    _require(actual == set(names) and not any(p.is_symlink() for p in bundle.rglob('*')), 'Unlisted or unsafe bundle files')
    _require('qualification.json' in names, 'Missing qualification record')
    snapshot = json.loads((bundle / 'qualification.json').read_text())
    _require(policy['qualification_id'] == digest(qualification_record(snapshot)), 'Substituted qualification record identity')
    _require(policy['schema_version'] == 1 and policy['snapshot_sha256'] == digest(snapshot) and policy['review_id'] == snapshot['review_id'] and policy['candidate_ids'] == snapshot['candidate_ids'], 'Substituted qualification identity')
    _require(policy['approval_sha256'] == digest(snapshot['approvals']) and policy['artifact_dependencies'] == snapshot['artifact_dependencies'], 'Policy approvals or dependencies differ')
    for dependency in snapshot['artifact_dependencies']:
        _require(sha_file(safe_external(dependency['path'])) == dependency['sha256'], 'Stale qualification dependency: ' + dependency['path'])
        if dependency['bundled']:
            _require(names.get('artifacts/' + dependency['sha256']) == dependency['sha256'], 'Missing packaged artifact')
    def read_artifact(path):
        dep = next(d for d in snapshot['artifact_dependencies'] if d['path'] == path)
        return safe_child(bundle, 'artifacts/' + dep['sha256']).read_bytes() if dep['bundled'] else safe_external(path).read_bytes()
    assessment = assess(snapshot, read_artifact)
    _require(statement['predicate']['assessment_sha256'] == digest(assessment), 'Substituted qualification outcome')
    _require(policy['scope'] in {'qualification_record', 'scoped_qualification'}, 'Unknown qualification verification scope')
    if policy['scope'] == 'scoped_qualification':
        _require(assessment['qualified'], 'Scoped qualification remains incomplete')
    return {**assessment, 'integrity_valid': True, 'freshness_valid': True, 'signers': sorted(signers),
            'policy_sha256': digest(policy), 'trust_sha256': digest(trust),
            'trust_scope': 'Local external trust/policy; decision freshness is relative to supplied policy, not an online revocation service'}


def verify_qualification_files(bundle, policy_path, trust_path):
    root = Path(bundle).resolve()
    for path in [Path(policy_path).resolve(), Path(trust_path).resolve()]:
        _require(path != root and root not in path.parents, 'Policy and trust must be outside the bundle')
    from securesystemslib.exceptions import Error
    try:
        return verify_qualification(bundle, json.loads(Path(policy_path).read_text()), json.loads(Path(trust_path).read_text()))
    except Error as exc:
        raise PolicyError('Qualification signature rejected: ' + str(exc)) from exc


def assess_pair(kind, snapshots):
    """Independent named application/regression checks on two signed snapshots.

    Generation provenance establishes the supplied bundle and annotated use, not
    counterfactual causation. Explicit human review is an additional controller
    decision and is not inferred here from two passing runs.
    """
    _require(kind in {'transfer', 'regression'} and len(snapshots) == 2, 'Choose a transfer or regression pair')
    _require(snapshots[0]['candidate_ids'] == snapshots[1]['candidate_ids'], 'Paired assessment requires the exact same rule bundle')
    blockers, examples, provenance = [], [], []
    for index, snapshot in enumerate(snapshots):
        label = 'Baseline' if index == 0 else 'Additional example'
        try:
            checked = assess(snapshot)
            _require(checked['qualified'], 'Current approved scoped qualification required')
            records = {(e['kind'], e['id']): e['value'] for e in snapshot['records']}
            def record(kind, key):
                _require((kind, key) in records, 'Missing actual application provenance: ' + kind)
                return records[kind, key]
            result = record('development_result', checked['result_id'])
            task = record('development_task', result['task_id'])
            _require(not result.get('supervised_amendment') and not result.get('parent_result_id'), 'Supervised repaired artifact needs its own exact application provenance')
            context = record('development_generation_context', result.get('context_id'))
            call = record('model_call', result.get('model_call_id'))
            _require(context['task_id'] == task['id'] and context.get('golden_reference_visible') is False and context['english_requirements'] == task['requirements'] and context['target_file'] == task['target_file'], 'Wrong or reference-visible generation context')
            _require(sorted(r['id'] for r in context['rules']) == snapshot['candidate_ids'], 'Generation did not receive the exact candidate bundle')
            for supplied in context['rules']:
                candidate = record('candidate_rule', supplied['id'])['record']
                _require(supplied['record'].get('id') == candidate['id'] and supplied['record'].get('revision') == candidate['revision'], 'Generation received another rule revision')
                _require(all(value == candidate.get(key) for key, value in supplied['record'].items() if key != 'counterexample'), 'Generation rule content differs')
            receipts = [e['value'] for e in snapshot['records'] if e['kind'] == 'development_attempt_receipt' and e['value'].get('context_id') == context['id'] and e['value'].get('task_id') == task['id'] and e['value'].get('model_call_id') == call['id']]
            _require(len(receipts) == 1, 'Exact controller generation receipt required')
            _require(call.get('isolation') == 'allowlisted mounts; selected inputs via stdin; no evaluator mount; tool network disabled; credential path denied to tools' and all(re.fullmatch(r'[0-9a-f]{64}', call.get(field, '')) for field in ['codex_sha256', 'sandbox_sha256', 'prompt_sha256', 'schema_sha256']), 'Recorded isolated worker identity required')
            _require(call['result']['status'] == 'RESPONSE_RECEIVED' and call.get('exit_code') == 0 and not call.get('campaign_usage_unknown'), 'Complete isolated generation response required')
            response = call['result']['response']
            annotations = response.get('rule_applications', [])
            _require(annotations == result.get('generation_annotations') and all(isinstance(x, str) for x in annotations), 'Rule application annotations do not match generation')
            _require(all(any(record('candidate_rule', key)['record']['id'] in a for a in annotations) for key in snapshot['candidate_ids']), 'Every supplied rule needs recorded application annotations and human review')
            generated = next(r for r in snapshot['runs'] if r['id'] == result['generated_run_id'])
            import hashlib
            _require(hashlib.sha256(response['content'].encode()).hexdigest() == generated['manifest']['files'][task['target_file']], 'Generated artifact differs from the recorded model response')
            _require(any(e['kind'] == 'generation_provenance' and e['payload'].get('task_id') == task['id'] and e['payload'].get('model_call_id') == call['id'] and e['payload'].get('context_id') == context['id'] for e in generated['events']), 'Run is not bound to this generation attempt')
            approvals = snapshot['approvals']
            def approved(action, field, key, digest_field, value):
                return any(a['status'] == 'APPROVED' and a['action'] == action and a['subject'].get(field) == key and a['subject'].get(digest_field) == digest(value) for a in approvals)
            _require(approved('approve_development_task', 'task_id', task['id'], 'task_digest', task), 'Exact development task approval required')
            plan = record('learning_plan', task.get('validation_plan_id', task.get('plan_id')))
            _require(approved('approve_learning_plan', 'plan_id', plan['id'], 'plan_digest', plan), 'Reviewed held-out selection required')
            _require(task.get('golden_sha256') in {p['source_sha256'] for p in plan['validation']}, 'Named target is outside reviewed validation selection')
            for train in plan['training']:
                for valid in plan['validation']:
                    _require(train['normalized_text_sha256'] != valid['normalized_text_sha256'] and not (train['source_sha256'] == valid['source_sha256'] and max(train['start'], valid['start']) <= min(train['end'], valid['end'])), 'Training overlaps validation')
            heldout = {p['source_sha256'] for p in plan['validation']}
            for shared in context.get('shared_context', []):
                _require(hashlib.sha256(shared['text'].encode()).hexdigest() not in heldout, 'Shared generation context contains a held-out source')
            for context_id in plan['context_ids']:
                doc = record('context_document', context_id)
                source = record('source', doc['source_id'])
                _require(source['role'] != 'evaluator' and source['sha256'] not in heldout, 'Reference material leaked through selected context')
            for key in snapshot['candidate_ids']:
                extracted = [e['value'] for e in snapshot['records'] if e['kind'] == 'learning_extraction' and e['value'].get('candidate_id') == key and e['value'].get('status') == 'DRAFT_PENDING_DEVELOPMENT_VALIDATION']
                _require(bool(extracted), 'Candidate has no recorded extraction lineage')
                origin = record('learning_plan', task.get('candidate_origin_plans', {}).get(key))
                _require(any(e['plan_id'] == origin['id'] for e in extracted) and origin['training'] == plan['training'] and set(origin['context_ids']) <= set(plan['context_ids']), 'Candidate training lineage differs from reviewed split')
                _require(approved('approve_learning_plan', 'plan_id', origin['id'], 'plan_digest', origin), 'Candidate training plan approval missing')
            examples.append({'result_id': result['id'], 'task_id': task['id'], 'example': task['target_file'],
                'golden_sha256': task['golden_sha256'], 'english_sha256': digest(task['requirements']),
                'training_sha256': digest(plan['training']), 'inventory': checked['inventory'],
                'model_call_id': call['id'], 'context_id': context['id']})
            provenance.append({'example': task['target_file'], 'rule_applications': annotations,
                'meaning': 'Controller-bound supplied rules and model annotations reviewed by a human; not proof of causal necessity'})
        except (PolicyError, KeyError, ValueError, TypeError, StopIteration, OSError) as exc:
            blockers.append(label + ': ' + str(exc))
    if len(examples) == 2:
        left, right = examples
        if left['result_id'] == right['result_id'] or left['model_call_id'] == right['model_call_id']:
            blockers.append('Two distinct application attempts are required')
        if left['training_sha256'] != right['training_sha256']:
            blockers.append('Reviewed training lineage changed between the paired applications')
        if kind == 'transfer':
            if left['task_id'] == right['task_id'] or left['golden_sha256'] == right['golden_sha256'] or left['example'] == right['example']:
                blockers.append('Transfer needs a distinct named task and held-out source, not a repeated run')
        else:
            if left['golden_sha256'] != right['golden_sha256'] or left['english_sha256'] != right['english_sha256'] or left['example'] != right['example']:
                blockers.append('Regression needs the same reviewed English and reference example')
            previous = {i['target'] for i in left['inventory'] if not i['excluded']}
            current = {i['target'] for i in right['inventory'] if not i['excluded'] and i['original_status'] == 'PASS'}
            if not previous <= current:
                blockers.append('Regression scope lost previously included passing targets')
    return {'kind': kind, 'eligible': not blockers, 'blockers': sorted(set(blockers)),
            'candidate_ids': snapshots[0]['candidate_ids'], 'examples': examples, 'application_provenance': provenance,
            'status': 'READY_FOR_NAMED_SCOPE_REVIEW' if not blockers else 'IN_PROGRESS',
            'causal_rule_use': 'NOT_ESTABLISHED', 'universal_transfer': False,
            'scope': 'Supervised named applications only; independent causal or final held-out generalization is not established'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['bundle', 'policy', 'trust']:
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = verify_qualification_files(args.bundle, args.policy, args.trust)
        print(json.dumps(result, indent=2))
        return 0 if result['qualified'] else 3
    except Exception as exc:
        print(json.dumps({'status': 'INVALID', 'error': str(exc)}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
