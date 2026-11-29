"""Single-use frozen v1 evaluation orchestration; imports never start a model.

No selection, materialization, calibration or gold-driven answer generation.
Release and inference remain separately gated by a later committed input freeze.
"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from uuid import uuid4

from app.evaluation_runner import run_prepared
from app.research import calibration_run as base
from app.research.corpus_runner import Excerpt, GenerationCache, StudyRequest, build_corpus, prepare_corpus
from scripts.tatqa_excerpt_ingestion import digest


ROOT = base.ROOT
FREEZE = base.FREEZE
OUTPUT = ROOT / 'data/evaluation/generated/v1-evaluation'
HELD_DIGEST = 'c58faa4aa53f881ae60775bfb5d857d80f94ef30d22ee8348fb58bf276836715'
POOL_HASH = '64a4d4b274ce3a78187583b73a012a715b058119e710800a9ff17d50e31986e3'
THRESHOLD_RECEIPT_HASH = '91b8bafc22a435d85e09d4feab40f4d572944c2a14455e21986f2f6cc85cf251'
CALIBRATION_FREEZE_HASH = '392bed27b869a3e5f232a56c12d4ae6a104cc2262123e35527bda71a6d951ee2'
MIX = {'full': 12, 'partial': 9, 'missing': 5}
POLICIES = ('never_abstain_retrieve_and_answer', 'confidence_threshold_abstainer', 'graded_sufficiency')


def dependencies():
    from importlib.metadata import distributions
    return sorted((d.metadata['Name'].lower(), d.version) for d in distributions())


def verify_preparation():
    """Check committed and deployed bytes; never alter calibration freezes/records."""
    import platform
    import sys
    freeze = base.read(FREEZE)
    base.verify_code(freeze)
    record = freeze['v1_evaluation_preparation']
    for name, hashes in record['files'].items():
        if (base.sha256(base.git('show', 'HEAD:' + name)).hexdigest() != hashes['git_blob_sha256']
                or base.file_hash(ROOT / name) != hashes['tested_checkout_sha256']):
            raise base.InvalidInput('Evaluation preparation code differs from its freeze')
    tests = record['preparation_tests']
    if tests.get('failed') != 0 or tests.get('passed', 0) < 1:
        raise base.InvalidInput('Passing preparation tests are required')
    if (platform.python_version() != record['python_version']
            or base.file_hash(Path(sys.executable)) != record['python_executable_sha256']
            or digest(dependencies()) != record['dependency_inventory_sha256']):
        raise base.InvalidInput('Python/dependency environment differs from the preparation freeze')
    for name, expected in record['native_runtime_files'].items():
        if base.file_hash(ROOT / name) != expected:
            raise base.InvalidInput('Native runtime dependency differs from the preparation freeze')
    return freeze, record


def pinned_file(entry):
    """Only hash-locked, ignored, repository-relative study inputs are allowed."""
    name = entry['path']
    if not isinstance(name, str) or Path(name).is_absolute() or '..' in Path(name).parts:
        raise base.InvalidInput('Input path must be repository-relative')
    path = base.private_path(ROOT / name)
    if not path.resolve().is_relative_to(ROOT.resolve()) or base.file_hash(path) != entry['sha256']:
        raise base.InvalidInput('Private input hash/path mismatch')
    if path.resolve().is_relative_to(OUTPUT.resolve()):
        raise base.InvalidInput('Run outputs cannot be their own frozen inputs')
    return path


def validate_packet(packet, raw_requests, *, expected_digest=HELD_DIGEST):
    """Validate an already released packet; never reconstruct or select its cases."""
    cases = packet['cases']
    ids = [c['case_id'] for c in cases]
    if (len(ids) != 26 or len(set(ids)) != 26 or digest(ids) != expected_digest
            or packet.get('seed') != 1729 or packet.get('partition') != 'evaluation'
            or packet.get('evaluation_selection_sha256') != expected_digest
            or Counter(c['stratum'] for c in cases) != MIX):
        raise base.InvalidInput('Materialized packet differs from the held 26-case commitment')
    if len({c['group_id'] for c in cases}) != 6 or max(Counter(c['group_id'] for c in cases).values()) > 5:
        raise base.InvalidInput('Five-per-excerpt-group cap exceeded')
    facts = [f for c in cases for f in c['fact_ids']]
    if len(facts) != 52 or len(set(facts)) != 52 or any(len(c['fact_ids']) != 2 for c in cases):
        raise base.InvalidInput('Fact reuse or invalid two-fact case')
    requests = [StudyRequest.model_validate(r) for r in raw_requests]
    if [r.case_id for r in requests] != ids:
        raise base.InvalidInput('Request order/roster differs from the held packet')
    excerpts = {}
    used_groups = {c['group_id'] for c in cases}
    if set(packet['source_scopes']) != used_groups:
        raise base.InvalidInput('Packet must contain exactly the complete declared group scopes')
    for case, req in zip(cases, requests, strict=True):
        scope = packet['source_scopes'][case['group_id']]
        if (req.question != case['question'] or req.group_id != case['group_id']
                or len(req.requested_facts) != 2 or not scope
                or req.context_ids != [c['context_id'] for c in scope]):
            raise base.InvalidInput('Request question, requirements or declared scope mismatch')
        for ctx in scope:
            item = Excerpt(group_id=req.group_id, **ctx)
            if item.context_id in excerpts and excerpts[item.context_id] != item:
                raise base.InvalidInput('Conflicting source versions across scopes')
            excerpts[item.context_id] = item
    return requests, list(excerpts.values())


def load_inputs():
    freeze, release = verify_preparation()
    if release.get('release_authorized') is not True or release.get('inference_authorized') is not True:
        raise base.InvalidInput('Evaluation release and inference require separate explicit authorizations')
    manifest_path = pinned_file(release['run_inputs_manifest'])
    manifest = base.read(manifest_path)
    if (manifest.get('schema') != 'v1-evaluation-inputs-v1' or manifest.get('partition') != 'evaluation'
            or manifest.get('evaluation_selection_sha256') != HELD_DIGEST
            or manifest.get('source_only_pool_sha256') != POOL_HASH
            or manifest.get('threshold') != 'always_abstain'):
        raise base.InvalidInput('Invalid frozen evaluation input manifest')
    required = {'evaluation_packet', 'ordered_requests', 'threshold_receipt', 'allocation_receipt',
                'source_only_pool', 'development_packet', 'author_labels_lock',
                'reviewer_labels_lock', 'adjudicated_evidence_lock'}
    if set(manifest['files']) != required:
        raise base.InvalidInput('Complete source, independent-label and adjudication file hashes required')
    paths = {name: pinned_file(entry) for name, entry in manifest['files'].items()}
    receipt = base.read(paths['threshold_receipt'])
    if (base.file_hash(paths['threshold_receipt']) != THRESHOLD_RECEIPT_HASH
            or not receipt.get('locked') or receipt['threshold'] != 'always_abstain'
            or receipt['sha256'] != digest({k: v for k, v in receipt.items() if k != 'sha256'})
            or receipt['input_file_hashes']['compatibility_freeze'] != CALIBRATION_FREEZE_HASH
            or receipt['denominators']['accepted_structured_generations'] <= 0):
        raise base.InvalidInput('Accepted development fallback receipt required')
    packet = base.read(paths['evaluation_packet'])
    requests, excerpts = validate_packet(packet, base.read(paths['ordered_requests']), expected_digest=HELD_DIGEST)
    allocation = base.read(paths['allocation_receipt'])
    if (allocation['held_evaluation_selection_sha256'] != HELD_DIGEST
            or allocation['source_only_pool_sha256'] != POOL_HASH
            or base.file_hash(paths['source_only_pool']) != POOL_HASH
            or base.file_hash(paths['development_packet']) != allocation['development_packet_sha256']):
        raise base.InvalidInput('Reservation/pool commitment mismatch')
    pool = base.read(paths['source_only_pool'])
    original_cases = {c['case_id']: c for c in pool['cases']}
    if (any(original_cases.get(c['case_id']) != c for c in packet['cases'])
            or any(pool['source_scopes'].get(g) != scope for g, scope in packet['source_scopes'].items())):
        raise base.InvalidInput('Packet questions or full source scopes differ from the frozen pool')
    # Compare only group/fact identities, not development questions or outcomes.
    dev = base.read(paths['development_packet'])['cases']
    if ({c['group_id'] for c in dev} & {c['group_id'] for c in packet['cases']}
            or {f for c in dev for f in c['fact_ids']} & {f for c in packet['cases'] for f in c['fact_ids']}):
        raise base.InvalidInput('Evaluation and development must have disjoint groups and facts')
    # Labels/evidence are hash-checked only and never passed to the model/policies.
    hashes = {name: base.file_hash(path) for name, path in paths.items()}
    hashes.update(input_manifest=base.file_hash(manifest_path), code_freeze=base.file_hash(FREEZE))
    return requests, excerpts, hashes


class RecordingHTTP:
    """Preserve every single completion, including malformed output; maximum 26."""
    def __init__(self, underlying, folder):
        self.underlying, self.folder, self.calls = underlying, folder, 0

    def open(self, request, **kwargs):
        url = request if isinstance(request, str) else request.full_url
        if not url.endswith('/completion'):
            return self.underlying.open(request, **kwargs)
        if self.calls >= 26:
            raise base.InvalidInput('26-request evaluation limit exceeded')
        self.calls += 1
        stem = self.folder / f'generation-{self.calls:02}'
        payload = json.loads(request.data)
        if 'json_schema' not in payload:
            raise base.InvalidInput('The frozen JSON schema is required')
        base.write_new(stem.with_suffix('.schema.json'), {'json_schema': payload['json_schema'],
                                                        'sha256': digest(payload['json_schema'])})
        with stem.with_suffix('.request.json').open('xb') as stream:
            stream.write(request.data)
        with self.underlying.open(request, **kwargs) as response:
            raw = response.read()
        with stem.with_suffix('.response.json').open('xb') as stream:
            stream.write(raw)
        return io.BytesIO(raw)


def denominators(results, attempts, accepted):
    return {'evaluation_questions': 26, 'partial_questions': 9, 'supported_questions': 21,
            'requirements': 52, 'supported_requirements': 33, 'missing_requirements': 19,
            'generation_attempts': attempts, 'accepted_structured_generations': accepted,
            'structured_generation_failures': attempts - accepted,
            'generation_failure_questions': max(sum(r['status'] != 'completed' for r in results), attempts - accepted),
            'unattempted_questions': 26 - attempts, 'generation_retries': 0}


def execute(*, root=OUTPUT, input_loader=load_inputs, runtime_factory=base.pinned_runtime,
            runtime_verifier=base.verify_runtime, server_factory=base.server, memory_reader=base.physical_memory):
    """Single-use orchestration. Injection points exist solely for invented tests."""
    root = Path(root)
    if root.is_symlink() or root.resolve() != root.absolute():
        raise base.InvalidInput('Output namespace cannot contain aliases or symlinks')
    root = base.private_path(root)
    for protected in ('development-calibration', 'development-calibration-restart-1', 'partial-confirmation'):
        if root.resolve().is_relative_to((ROOT / 'data/evaluation/generated' / protected).resolve()):
            raise base.InvalidInput('Output namespace overlaps a protected study input')
    if (root / 'run.claim').exists():
        raise FileExistsError('Evaluation model-start allowance already consumed')
    root.mkdir(parents=True, exist_ok=True)
    lock = root / '.preflight.lock'
    with lock.open('xb') as stream:
        stream.write(b'exclusive evaluation preflight\n')
    try:
        for old in root.iterdir():
            if old == lock:
                continue
            if not old.is_dir() or old.is_symlink() or not old.name.startswith('attempt-'):
                raise base.InvalidInput('Unexpected prior artifact; preserve for review')
            prior = base.read(old / 'status.json')
            if (prior.get('model_start_attempted') is not False or prior.get('generation_attempts') != 0
                    or prior.get('state') not in {'blocked_ram', 'stopped'}
                    or ((old / 'server.log').exists() and (old / 'server.log').stat().st_size != 0)
                    or list(old.glob('generation-*'))):
                raise base.InvalidInput('Prior record is not a proven pre-startup refusal')
        attempt = root / ('attempt-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '-' + uuid4().hex[:8])
        attempt.mkdir()
        state = {'state': 'preflight', 'planned_cases': 26, 'generation_attempts': 0,
                 'completed_cases': 0, 'model_start_attempted': False, 'threshold': 'always_abstain'}
        results, accepted = [], 0
        runtime = None

        def progress(**fields):
            state.update(fields, updated_utc=base.now())
            base.update(attempt / 'status.json', state)

        progress()
        try:
            before = memory_reader()
            base.write_new(attempt / 'ram-preflight.json', before)
            if before['available_ram_bytes'] < base.MIN_AVAILABLE:
                progress(state='blocked_ram')
                return 2
            requests, excerpts, hashes = input_loader()
            if len(requests) != 26 or len({r.case_id for r in requests}) != 26:
                raise base.InvalidInput('Exactly 26 distinct locked requests required')
            runtime = runtime_factory()
            environment = runtime_verifier(runtime, base.read(FREEZE))
            base.write_new(attempt / 'runtime-environment.json', environment)
            base.write_new(attempt / 'settings.json', base.SETTINGS)
            base.write_new(attempt / 'input-hashes.json', hashes)
            corpus = build_corpus(excerpts, attempt / 'corpus')
            base.write_new(attempt / 'corpus-manifest.json', {'sha256': corpus.sha256,
                           'database_sha256': corpus.database_sha256, 'contexts': corpus.contexts})
            before = memory_reader()
            base.write_new(attempt / 'ram-before-start.json', before)
            if before['available_ram_bytes'] < base.MIN_AVAILABLE:
                progress(state='blocked_ram')
                return 2
            base.check_port()

            def mark_start():
                # Revalidate immediately before claiming, including held packet digest.
                if input_loader()[2] != hashes:
                    raise base.InvalidInput('Frozen inputs changed during preparation')
                if memory_reader()['available_ram_bytes'] < base.MIN_AVAILABLE:
                    raise base.InvalidInput('Available RAM fell below 2.41 GiB before startup')
                base.write_new(root / 'run.claim', {'attempt': attempt.name, 'created_utc': base.now(),
                               'input_hashes': hashes, 'threshold': 'always_abstain',
                               'held_evaluation_selection_sha256': HELD_DIGEST})
                progress(model_start_attempted=True)

            cache = GenerationCache(attempt / 'cache', {'environment_sha256': digest(environment),
                                    'settings': base.SETTINGS, 'input_freeze': hashes, 'partition': 'evaluation'})
            runtime._http = RecordingHTTP(runtime._http, attempt)
            with server_factory(runtime, attempt, mark_start) as guard:
                if not state['model_start_attempted']:
                    raise base.InvalidInput('Server started without recording the model-start marker')
                for index, request in enumerate(requests, 1):
                    guard()
                    progress(state='preparing_case')
                    prepared = prepare_corpus(corpus, request, runtime)
                    base.write_new(attempt / f'packing-{index:02}.json', {'case_id': request.case_id,
                                   'prompt': prepared.packed.prompt, 'packing': prepared.packed.audit,
                                   'retrieval': prepared.retrieval})
                    guard()
                    before_calls = runtime._http.calls

                    class Shared:
                        def generate(self, req, packed):
                            return cache.generate(corpus, prepared, runtime)

                    progress(state='generating_case')
                    result = run_prepared(prepared, Shared(), threshold='always_abstain')
                    results.append(result)
                    base.write_new(attempt / f'case-{index:02}.json', result)
                    record = base.read(cache.root / (cache.key(corpus, prepared) + '.json'))
                    if record['sha256'] != digest(record['record']):
                        raise base.InvalidInput('Generation cache integrity mismatch')
                    accepted += record['record']['status'] == 'success'
                    progress(completed_cases=index, generation_attempts=runtime._http.calls)
                    if runtime._http.calls != before_calls + 1:
                        raise base.InvalidInput('Each case requires exactly one completion attempt')
                    if record['record'].get('failure_type') in {'OSError', 'TimeoutError', 'URLError', 'HTTPError', 'RuntimeError'}:
                        raise base.GuardStop('Operational generation failure; no retry')
                    guard()
            base.write_new(attempt / 'three-policies.json', {'results': results})
            counts = denominators(results, runtime._http.calls, accepted)
            base.write_new(attempt / 'denominators.json', counts)
            if accepted == 0:
                raise base.InvalidGenerationBatch('Zero accepted structured generations; evaluation gate failed')
            if input_loader()[2] != hashes:
                raise base.InvalidInput('Frozen inputs changed during evaluation')
            files = {p.relative_to(attempt).as_posix(): base.file_hash(p) for p in sorted(attempt.rglob('*'))
                     if p.is_file() and p.name != 'status.json'}
            receipt = {'status': 'complete', 'threshold': 'always_abstain', 'denominators': counts,
                       'input_hashes': hashes, 'private_file_hashes': files, 'scored': False,
                       'notice': 'Private outputs only; source-based scoring/reporting is a separate action.'}
            receipt['sha256'] = digest(receipt)
            base.write_new(attempt / 'run-receipt.json', receipt)
            base.write_new(attempt / 'hash-manifest.json', {**files, 'run-receipt.json': base.file_hash(attempt / 'run-receipt.json')})
            progress(state='complete', **counts, receipt_sha256=base.file_hash(attempt / 'run-receipt.json'))
            return 0
        except (Exception, KeyboardInterrupt) as exc:
            attempts = runtime._http.calls if runtime is not None and isinstance(runtime._http, RecordingHTTP) else 0
            counts = denominators(results, attempts, accepted)
            if not (attempt / 'denominators.json').exists():
                base.write_new(attempt / 'denominators.json', counts)
            base.write_new(attempt / 'stop.json', {'type': type(exc).__name__, 'message': str(exc), 'utc': base.now()})
            progress(state='failed_evaluation_gate' if isinstance(exc, base.InvalidGenerationBatch) else 'stopped',
                     failure_type=type(exc).__name__, **counts)
            base.write_new(attempt / 'failure-hashes.json', {p.relative_to(attempt).as_posix(): base.file_hash(p)
                           for p in sorted(attempt.rglob('*')) if p.is_file() and p.name != 'status.json'})
            return 2
    finally:
        lock.unlink()


def status():
    if not OUTPUT.exists():
        return {'state': 'not_started', 'evaluation_release_checked': False, 'model_start_attempted': False}
    marker = OUTPUT / 'run.claim'
    if marker.is_file():
        name = base.read(marker)['attempt']
        if Path(name).name != name or not name.startswith('attempt-'):
            raise base.InvalidInput('Invalid model-start marker')
        return base.read(OUTPUT / name / 'status.json')
    records = list(OUTPUT.glob('attempt-*/status.json'))
    return (base.read(max(records, key=lambda p: base.read(p)['updated_utc'])) if records
            else {'state': 'preflight_reserved', 'model_start_attempted': False})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('run', 'status'))
    parser.add_argument('--approved-evaluation', action='store_true')
    args = parser.parse_args()
    if args.action == 'status':
        print(json.dumps(status(), indent=2))
        return
    if not args.approved_evaluation:
        parser.error('Separate release and inference approvals are required')
    try:
        result = execute()
        print(json.dumps(status(), indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(2, f'Evaluation refused; preserve records: {exc}\n')
    raise SystemExit(result)


if __name__ == '__main__':
    main()
