"""Supervised qualification snapshots, signing and current verification receipts.

Creating a snapshot is not acceptance. Signing stays in the local trusted CLI;
the browser never supplies a private key or an automatic trust root.
"""
import json
from pathlib import Path
import shutil
import tempfile

from cryptography.hazmat.primitives.serialization import load_pem_private_key
from securesystemslib.dsse import Envelope
from securesystemslib.signer import CryptoSigner
from .approvals import Approvals
from .config import PolicyError, canonical, digest
from .storage import safe_child, sha_file
from .qualification_verify import (PREDICATE_TYPE, STATEMENT_TYPE, PAYLOAD_TYPE,
                                   assess, safe_external, verify_qualification,
                                   verify_qualification_files, qualification_record, assess_pair)


class Qualification:
    def __init__(self, controller):
        self.controller = controller
        self.store = controller.store

    def _snapshot(self, review_id):
        from .evidence_review import EvidenceReview
        observation = EvidenceReview(self.controller).inspect(review_id)
        records, objects, artifacts, approvals, runs = {}, {}, {}, {}, {}

        def artifact(path, expected=None, role='source', bundled=True):
            path = safe_external(path)
            sha = sha_file(path)
            if expected is not None and sha != expected:
                raise PolicyError('Qualification dependency changed: ' + str(path))
            previous = artifacts.get(str(path))
            artifacts[str(path)] = {'path': str(path), 'sha256': sha, 'role': role,
                                    'bundled': bundled or bool(previous and previous['bundled'])}

        def scan(value):
            if isinstance(value, dict):
                if set(value) == {'sha256', 'path'} and str(value['path']).startswith('objects/'):
                    if value['sha256'] not in objects:
                        objects[value['sha256']] = self.store.load_object(value)
                        scan(objects[value['sha256']])
                for child in value.values():
                    scan(child)
            elif isinstance(value, list):
                for child in value:
                    scan(child)

        def record(kind, key):
            if not key:
                return None
            if (kind, key) not in records:
                value = self.store.read_record(kind, key)
                records[kind, key] = value
                scan(value)
            return records[kind, key]

        def approval(key):
            if key:
                record('approval', key)
                value = Approvals(self.store).get(key)
                approvals[key] = value
                subject = value['subject']
                if subject.get('artifact') and subject.get('sha256'):
                    artifact(subject['artifact'], subject['sha256'], 'approved_proposal')
                return value

        def source(key):
            value = record('source', key)
            root = record('source_root', value['root_id'])
            artifact(safe_child(root['path'], value['relative']), value['sha256'], 'rule_or_requirement_source')

        def plan(key):
            value = record('learning_plan', key)
            if value:
                for item in value['training'] + value['validation']:
                    source(item['source_id'])
                for context_id in value['context_ids']:
                    context = record('context_document', context_id)
                    source(context['source_id'])
            return value

        def checked_run(key):
            if key in runs:
                return
            current = self.controller.status(key)
            if not current.get('evidence_current_for_source') or not current.get('policy_current'):
                raise PolicyError('Qualification run is stale: ' + key)
            folder = safe_child(self.store.root, 'runs/' + key)
            manifest = json.loads((folder / 'input-workspace-manifest.json').read_text())
            for relative, sha in manifest['files'].items():
                artifact(safe_child(current['config']['project'], relative), sha)
                # The candidate snapshot is also a retained replay dependency.
                artifact(safe_child(folder / 'candidate', relative), sha, 'candidate_input')
            runs[key] = {k: current[k] for k in ['id', 'state', 'config', 'config_hash', 'result']}
            runs[key]['manifest'] = manifest
            runs[key]['events'] = self.store.events(key)
            runs[key]['last_event_id'] = runs[key]['events'][-1]['id']
            scan(current.get('result'))
            for gate in (current.get('result') or {}).get('gates', []):
                if gate.get('snapshot_id'):
                    record('architecture_snapshot', gate['snapshot_id'])
                if gate.get('evidence'):
                    evidence = self.store.load_object(gate['evidence'])
                    while 'capture_evidence' in evidence:
                        evidence = self.store.load_object(evidence['capture_evidence'])
                    identity = evidence.get('tool_identity', {})
                    if identity and current['config'].get('sireum'):
                        exe = Path(current['config']['sireum'])
                        if identity.get('launcher_sha256'):
                            artifact(exe, identity['launcher_sha256'], 'tool', False)
                        for name, sha in identity.get('runtime_files', {}).items():
                            artifact(safe_child(exe.parent.parent, name), sha, 'tool', False)
                        if identity.get('jar_sha256'):
                            artifact(exe.parent / 'sireum.jar', identity['jar_sha256'], 'tool', False)
            for field, kind in [('architecture_policy', 'architecture_policy'), ('requirement_ledger', 'requirement_ledger'), ('unit_registry', 'unit_registry'), ('dataset_assignment', 'dataset')]:
                value = record(kind, current['config'].get(field))
                if kind == 'requirement_ledger' and value:
                    for sid in value['sources']:
                        source(sid)

        review = record('evidence_review', review_id)
        scope = record('scoped_rulebook', review['scope_id'])
        result = record('development_result', scope['result_id'])
        lineage, pending = set(), [result]
        while pending:
            parent = pending.pop()
            if parent['id'] in lineage:
                continue
            lineage.add(parent['id'])
            record('development_generation_context', parent.get('context_id'))
            record('model_call', parent.get('model_call_id'))
            for receipt in self.store.records('development_attempt_receipt'):
                if parent.get('context_id') and receipt.get('context_id') == parent['context_id']:
                    record('development_attempt_receipt', receipt['id'])
            for field in ['parent_result_id', 'previous_result_id']:
                if parent.get(field):
                    pending.append(record('development_result', parent[field]))
        task = record('development_task', result['task_id'])
        for key in {task.get('plan_id'), task.get('validation_plan_id')} - {None}:
            plan(key)
        record('development_golden_comparison', result.get('comparison_id'))
        for key in sorted(task['candidate_ids']):
            candidate = record('candidate_rule', key)
            for sid in candidate['record'].get('source_references', []):
                source(sid)
            # Preserve recorded extraction/revision provenance without exporting it
            # into the sanitized release rules used for User generation.
            for extraction in self.store.records('learning_extraction'):
                if extraction.get('candidate_id') == key:
                    record('learning_extraction', extraction['id'])
                    plan(extraction.get('plan_id'))
        for key in [result.get('generated_run_id'), result.get('reference_run_id')]:
            if key:
                checked_run(key)
        for key in [task.get('prepared_requirements_id')]:
            record('prepared_requirements', key)
        if task.get('capability_scope_id'):
            cap = record('capability_scope', task['capability_scope_id'])
            checked_run(cap['tool_run_id'])
            for item in cap['items']:
                for key in item['evidence_run_ids']:
                    checked_run(key)
        for item in observation['exclusions']:
            record('evidence_exclusion', item['id'])
            if item.get('approval'):
                approval(item['approval']['id'])
        for item in observation['approvals']:
            approval(item['id'])
        if review.get('semantic_policy'):
            comparison = record('development_graph_assessment', review['semantic_policy']['assessment_id'])
            for name, field in [('graph_equivalence.py', 'checker_sha256'), ('contract_similarity.py', 'similarity_checker_sha256')]:
                artifact(Path(__file__).with_name(name), comparison[field], 'comparison_checker', False)
            for sid in comparison['snapshot_ids']:
                record('architecture_snapshot', sid)
            if comparison.get('approved_adaptation'):
                adaptation = comparison['approved_adaptation']
                approval(adaptation['approval_id'])
                artifact(Path(__file__).with_name('approved_comparison.py'), adaptation['checker_sha256'], 'comparison_checker', False)
        if review.get('engineering_job_id'):
            job = record('engineering_execution_job', review['engineering_job_id'])
            artifact(job['report_path'], role='engineering_report')
            report = json.loads(Path(job['report_path']).read_text())
            for relative, sha in {**report.get('source_rs_sha256', {}), **report.get('implementation_manifest', {})}.items():
                artifact(safe_child(job['workspace'], relative), sha, 'implementation')
        # Only exact artifact overlap establishes a repair disclosure link.
        # An unrelated curated golden case is never treated as this model's
        # accepted repair or as independent rule-application evidence.
        repair_disclosures = []
        for repair in self.store.records('golden_defect_review'):
            matching = [a for a in repair.get('artifacts', []) if a['path'] in artifacts and artifacts[a['path']]['sha256'] == a['sha256']]
            explicitly_linked = repair['id'] in task.get('golden_defect_review_ids', []) + result.get('golden_defect_review_ids', [])
            if matching or explicitly_linked:
                record('golden_defect_review', repair['id'])
                for item in repair['artifacts']:
                    artifact(item['path'], item['sha256'], 'golden_defect_disclosure')
                repair_disclosures.append({'record_id': repair['id'], 'binding': 'explicit' if explicitly_linked else 'exact_artifact_overlap',
                    'counts_as_qualification_evidence': False, 'scope': 'Human-curated contradiction/repair disclosure, not an unchanged-golden or transfer pass'})
        # Bind existing exact approvals for task, prepared English and capability.
        dependency_ids = {key for _, key in records}
        for item in self.store.records('approval'):
            if any(isinstance(value, str) and value in dependency_ids for value in item['subject'].values()):
                approval(item['id'])
        return {'schema_version': 1, 'review_id': review_id, 'candidate_ids': sorted(task['candidate_ids']),
                'review_observation': {**{k: observation[k] for k in ['id', 'fingerprint', 'evidence_fingerprint', 'exclusions', 'blockers', 'status', 'rows']},
                                       'scope_fingerprint': observation['scope']['fingerprint']},
                'records': [{'kind': kind, 'id': key, 'value': value} for (kind, key), value in sorted(records.items())],
                'objects': dict(sorted(objects.items())), 'approvals': [approvals[k] for k in sorted(approvals)],
                'runs': [runs[k] for k in sorted(runs)], 'artifact_dependencies': [artifacts[k] for k in sorted(artifacts)],
                'repair_disclosures': repair_disclosures,
                'interpretation': 'Supplied bundle on a named supervised example; no independent causal-use, universal transfer or full-PDF claim'}

    def prepare(self, review_id):
        snapshot = self._snapshot(review_id)
        value = self.store.record('qualification', qualification_record(snapshot))
        return self.inspect(value['id'])

    def inspect(self, qualification_id, include_comparisons=True):
        value = self.store.read_record('qualification', qualification_id)
        blockers, current, assessment = [], True, None
        try:
            current = digest(self._snapshot(value['review_id'])) == value['snapshot_sha256']
            if not current:
                blockers.append('Scope, decisions or evidence changed; prepare a new qualification snapshot')
            assessment = assess(value['snapshot'])
            blockers.extend(assessment['blockers'])
        except (PolicyError, OSError, ValueError, KeyError, TypeError) as exc:
            current = False
            blockers.append(str(exc))
        receipts = []
        for receipt in self.store.records('qualification_attestation'):
            if receipt['qualification_id'] != qualification_id:
                continue
            valid = current
            error = None
            try:
                if sha_file(Path(receipt['bundle']) / 'envelope.json') != receipt['envelope_sha256']:
                    raise PolicyError('Attestation envelope changed')
                verified = verify_qualification_files(receipt['bundle'], receipt['policy_path'], receipt['trust_path'])
                if verified['policy_sha256'] != receipt['policy_sha256'] or verified['trust_sha256'] != receipt['trust_sha256']:
                    raise PolicyError('External policy or trust changed')
            except (PolicyError, OSError, ValueError, KeyError, TypeError) as exc:
                valid = False
                error = str(exc)
            receipts.append({**receipt, 'current': valid, 'error': error})
        qualified = current and bool(assessment and assessment['qualified'])
        attested = qualified and any(r['current'] and r['qualified'] for r in receipts)
        comparisons = [self.inspect_comparison(r['id']) for r in self.store.records('qualification_comparison')
                       if qualification_id in r['qualification_ids']] if include_comparisons else []
        transfer = any(r['status'] == 'ACCEPTED_AND_TRANSFERRED_FOR_NAMED_EXAMPLES' for r in comparisons)
        regression = any(r['status'] == 'ACCEPTED_REGRESSION_FOR_NAMED_EXAMPLE' for r in comparisons)
        return {**value, 'current': current, 'qualified': qualified, 'eligible': qualified,
                'status': 'STALE' if not current else ('ACCEPTED_SCOPED_QUALIFICATION' if qualified else 'INCOMPLETE'),
                'blockers': sorted(set(blockers)), 'assessment': assessment,
                'attestation_status': 'VALID' if attested else ('INVALID_OR_STALE' if receipts else 'NOT_CREATED'),
                'attestations': receipts, 'publication_eligible': attested,
                'publication_status': 'SCOPED_RELEASE_ELIGIBLE' if attested else 'DRAFT',
                'transfer_status': 'ACCEPTED_AND_TRANSFERRED_FOR_NAMED_EXAMPLES' if transfer else 'NOT_ESTABLISHED',
                'regression_status': 'ACCEPTED_REGRESSION_FOR_NAMED_EXAMPLE' if regression else 'NOT_ESTABLISHED',
                'whole_system_acceptance': False,
                'scope': 'Exact supplied bundle, named example and approved scope only'}

    def catalog(self, review_id=None):
        return {'qualifications': [self.inspect(r['id']) for r in self.store.records('qualification') if review_id is None or r['review_id'] == review_id],
                'notice': 'Snapshot creation is not acceptance. External policy/trust verification is required for attested scoped publication.'}

    def policy(self, qualification_id):
        value = self.store.read_record('qualification', qualification_id)
        if digest(self._snapshot(value['review_id'])) != value['snapshot_sha256']:
            raise PolicyError('Qualification snapshot is stale')
        assessment = assess(value['snapshot'])
        return {'schema_version': 1, 'qualification_id': qualification_id,
                'scope': 'scoped_qualification' if assessment['qualified'] else 'qualification_record',
                'snapshot_sha256': value['snapshot_sha256'], 'review_id': value['review_id'],
                'candidate_ids': value['candidate_ids'], 'approval_sha256': digest(value['snapshot']['approvals']),
                'artifact_dependencies': value['artifact_dependencies'],
                'review_note': 'Review scope, exclusions and current decisions independently; select external trusted keys. Offline verification cannot discover later revocation without refreshed policy.'}

    def create(self, qualification_id, key_path, policy, output):
        key_path, output = safe_external(key_path), safe_external(output)
        repo = Path(__file__).resolve().parents[2]
        value = self.store.read_record('qualification', qualification_id)
        roots = [repo, self.store.root, output] + [Path(r['config']['project']) for r in value['snapshot']['runs']]
        if any(root == key_path or root in key_path.parents for root in roots) or key_path.stat().st_mode & 0o077:
            raise PolicyError('Private signing key must be outside repository, state, candidate and bundle')
        if self.policy(qualification_id) != policy:
            raise PolicyError('External qualification policy is stale')
        if output.exists():
            raise PolicyError('Use a new qualification bundle directory')
        output.parent.mkdir(parents=True, exist_ok=True)
        temp = Path(tempfile.mkdtemp(prefix='.qualification-', dir=output.parent))
        try:
            (temp / 'qualification.json').write_text(canonical(value['snapshot']))
            for dep in value['artifact_dependencies']:
                if dep['bundled']:
                    dest = safe_child(temp, 'artifacts/' + dep['sha256'])
                    dest.parent.mkdir(exist_ok=True)
                    shutil.copyfile(dep['path'], dest)
                    if sha_file(dest) != dep['sha256']:
                        raise PolicyError('Artifact changed during signing')
            subjects = [{'name': p.relative_to(temp).as_posix(), 'digest': {'sha256': sha_file(p)}} for p in sorted(temp.rglob('*')) if p.is_file()]
            signer = CryptoSigner(load_pem_private_key(key_path.read_bytes(), password=None))
            assessment = assess(value['snapshot'])
            statement = {'_type': STATEMENT_TYPE, 'subject': subjects, 'predicateType': PREDICATE_TYPE,
                         'predicate': {'policy_sha256': digest(policy), 'assessment_sha256': digest(assessment)}}
            envelope = Envelope(canonical(statement).encode(), PAYLOAD_TYPE, {})
            envelope.sign(signer)
            (temp / 'envelope.json').write_text(canonical(envelope.to_dict()))
            # This self-check proves packaging only. It is not the external-trust
            # receipt consumed by scoped publication.
            checked = verify_qualification(temp, policy, {'keys': {signer.public_key.keyid: signer.public_key.to_dict()}, 'threshold': 1})
            if self.policy(qualification_id) != policy:
                raise PolicyError('Qualification changed while signing')
            temp.rename(output)
            return {**checked, 'bundle': str(output), 'qualification_id': qualification_id,
                    'independent_receipt_recorded': False, 'envelope_sha256': sha_file(output / 'envelope.json')}
        finally:
            if temp.exists():
                shutil.rmtree(temp)

    def verify_and_record(self, qualification_id, bundle, policy_path, trust_path):
        policy = json.loads(Path(policy_path).read_text())
        if self.policy(qualification_id) != policy:
            raise PolicyError('Verification policy does not match current qualification')
        result = verify_qualification_files(bundle, policy_path, trust_path)
        if self.policy(qualification_id) != policy:
            raise PolicyError('Qualification changed during verification')
        return self.store.record('qualification_attestation', {'qualification_id': qualification_id,
            'bundle': str(Path(bundle).absolute()), 'policy_path': str(Path(policy_path).absolute()),
            'trust_path': str(Path(trust_path).absolute()), 'policy_sha256': result['policy_sha256'],
            'trust_sha256': result['trust_sha256'], 'envelope_sha256': sha_file(Path(bundle) / 'envelope.json'),
            'qualified': result['qualified'], 'verification': result})

    def applications(self, qualification_ids):
        """Assess named supervised examples; do not infer causal rule transfer."""
        if not qualification_ids or len(set(qualification_ids)) != len(qualification_ids):
            raise PolicyError('Select distinct qualification records')
        selected = [self.inspect(key, include_comparisons=False) for key in qualification_ids]
        candidates = selected[0]['candidate_ids']
        if any(s['candidate_ids'] != candidates for s in selected):
            raise PolicyError('Application assessment requires the exact same candidate bundle')
        examples = []
        for item in selected:
            assessed = item['assessment'] or {}
            examples.append({'qualification_id': item['id'], 'result_id': assessed.get('result_id'),
                'example': assessed.get('example'), 'accepted': item['publication_eligible'],
                'coverage': assessed.get('coverage'), 'blockers': item['blockers']})
        paired = [self.inspect_comparison(r['id']) for r in self.store.records('qualification_comparison')
                  if set(r['qualification_ids']) <= set(qualification_ids)]
        transferred = any(r['status'] == 'ACCEPTED_AND_TRANSFERRED_FOR_NAMED_EXAMPLES' for r in paired)
        regressed = any(r['status'] == 'ACCEPTED_REGRESSION_FOR_NAMED_EXAMPLE' for r in paired)
        return {'candidate_ids': candidates, 'examples': examples,
                'status': 'ATTESTED_NAMED_APPLICATIONS' if all(e['accepted'] for e in examples) else 'INCOMPLETE',
                'regression_status': 'ACCEPTED_REGRESSION_FOR_NAMED_EXAMPLE' if regressed else 'NOT_ESTABLISHED',
                'transfer_status': 'ACCEPTED_AND_TRANSFERRED_FOR_NAMED_EXAMPLES' if transferred else 'NOT_ESTABLISHED',
                'comparisons': [{'id': r['id'], 'status': r['status'], 'kind': r['kind'], 'qualification_ids': r['qualification_ids']} for r in paired],
                'causal_rule_use': 'NOT_ESTABLISHED',
                'scope': 'Multiple accepted examples expand only the named supervised scope; controlled regression/transfer comparisons need separately reviewed evidence'}

    def _pair(self, kind, qualification_ids):
        if kind not in {'transfer', 'regression'} or len(qualification_ids) != 2 or len(set(qualification_ids)) != 2:
            raise PolicyError('Select exactly two distinct qualifications and transfer or regression')
        selected = [self.inspect(key, include_comparisons=False) for key in qualification_ids]
        result = assess_pair(kind, [s['snapshot'] for s in selected])
        blockers = list(result['blockers'])
        for item in selected:
            if not item['publication_eligible']:
                blockers.append('Current externally attested qualification required: ' + item['id'])
        return {**result, 'eligible': not blockers, 'blockers': sorted(set(blockers)),
                'qualification_ids': qualification_ids, 'snapshot_sha256s': [s['snapshot_sha256'] for s in selected],
                'attestation_bindings': [[{k: r[k] for k in ['id', 'envelope_sha256', 'policy_sha256', 'trust_sha256']}
                                         for r in s['attestations'] if r['current'] and r['qualified']] for s in selected]}

    def prepare_comparison(self, kind, qualification_ids):
        evidence = self._pair(kind, qualification_ids)
        record = self.store.record('qualification_comparison', {'kind': kind, 'qualification_ids': qualification_ids,
            'evidence': evidence, 'evidence_sha256': digest(evidence),
            'dependency_records': [{'kind': 'qualification', 'id': key, 'sha256': key} for key in qualification_ids]})
        Approvals(self.store).request('approve_qualification_comparison', {'comparison_id': record['id'], 'comparison_digest': digest(record)})
        return self.inspect_comparison(record['id'])

    def inspect_comparison(self, comparison_id):
        record = self.store.read_record('qualification_comparison', comparison_id)
        subject = {'comparison_id': record['id'], 'comparison_digest': digest(record)}
        approvals = [Approvals(self.store).get(a['id']) for a in self.store.records('approval')
                     if a['action'] == 'approve_qualification_comparison' and a['subject'] == subject]
        try:
            evidence = self._pair(record['kind'], record['qualification_ids'])
            current = digest(evidence) == record['evidence_sha256']
            blockers = evidence['blockers'] + ([] if current else ['Pair evidence changed; prepare a new comparison'])
        except (PolicyError, OSError, ValueError, KeyError, TypeError) as exc:
            current, blockers, evidence = False, [str(exc)], record['evidence']
        eligible = current and not blockers
        accepted = eligible and any(a['status'] == 'APPROVED' for a in approvals)
        status = ('ACCEPTED_AND_TRANSFERRED_FOR_NAMED_EXAMPLES' if record['kind'] == 'transfer' else 'ACCEPTED_REGRESSION_FOR_NAMED_EXAMPLE') if accepted else 'IN_PROGRESS'
        return {**record, 'current': current, 'eligible': eligible, 'accepted': accepted, 'status': status,
                'blockers': blockers, 'assessment': evidence, 'approval': approvals[0] if approvals else None,
                'causal_rule_use': 'NOT_ESTABLISHED', 'universal_transfer': False}

    def validate_comparison(self, subject):
        record = self.store.read_record('qualification_comparison', subject['comparison_id'])
        if digest(record) != subject['comparison_digest']:
            raise PolicyError('Comparison review identity changed')
        current = self.inspect_comparison(record['id'])
        if not current['eligible']:
            raise PolicyError('Comparison evidence incomplete or stale: ' + '; '.join(current['blockers']))

    def comparisons(self):
        return {'comparisons': [self.inspect_comparison(r['id']) for r in self.store.records('qualification_comparison')],
                'notice': 'Named supervised transfer/regression needs two current attested applications, isolated provenance and explicit human review; no causal or universal claim.'}
