"""Explicit development-only calibration entry point. Importing starts nothing."""

import argparse
from collections import Counter
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import io
import json
from pathlib import Path
import platform
import re
import socket
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError, URLError
from uuid import uuid4

from app.evaluation_runner import run_prepared
from app.research.calibration import calibrate, lock_calibration, predictions_from_batch, score_claims
from app.research.corpus_runner import Excerpt, GenerationCache, StudyRequest, build_corpus, prepare_corpus
from app.research.development_labeling import BASE, FOLDER, PACKET_HASH, RELEASE, ROOT, SELECTION_HASH, private_path
from app.research.requirement_evidence import source_context, verify_evidence_lock
from app.runtime import LocalRuntime
from scripts.smoke_local_qwen import Counters, physical_memory
from scripts.tatqa_excerpt_ingestion import canonical, digest


OUTPUT = ROOT / 'data/evaluation/generated/development-calibration'
PUBLIC = ROOT / 'docs/development-calibration-aggregates.json'
FREEZE = ROOT / 'docs/natural-study-compatibility-freeze.json'
SRC_TREE = '3261c6087757b9f3d9aed1166e264de45ac4f479'
MIN_AVAILABLE = 2.41 * 2**30
SETTINGS = {'threads': 6, 'slots': 1, 'context': 4096, 'batch': 128, 'microbatch': 128,
            'temperature': 0, 'seed': 1729, 'output_limit': 384, 'input_limit': 3200,
            'host': '127.0.0.1', 'port': 8091, 'timeout_seconds': 240,
            'preflight_available_gib': 2.41, 'running_available_min_bytes': 64 * 2**20,
            'server_peak_max_bytes': 6 * 2**30}


def now():
    return datetime.now(timezone.utc).isoformat()


def file_hash(path):
    with Path(path).open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def write_new(path, obj):
    with Path(path).open('xb') as stream:
        stream.write(canonical(obj))


def update(path, obj):
    temp = path.with_name(path.name + '.' + uuid4().hex + '.tmp')
    write_new(temp, obj)
    temp.replace(path)


class GuardStop(RuntimeError):
    pass


class InvalidInput(ValueError):
    pass


class InvalidGenerationBatch(ValueError):
    pass


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def verify_code(freeze):
    if git('branch', '--show-current').decode().strip() != 'codex/public-progress':
        raise InvalidInput('Wrong working branch')
    if (git('rev-parse', 'HEAD:src').decode().strip() != SRC_TREE or git('diff', 'HEAD', '--', 'src')
            or git('ls-files', '--others', '--exclude-standard', '--', 'src')):
        raise InvalidInput('Frozen src tree mismatch')
    if git('status', '--porcelain', '--untracked-files=no'):
        raise InvalidInput('Tracked working files must be clean before calibration')
    records = dict(freeze['changed_code_and_synthetic_tests'])
    records.update(freeze['calibration_wrapper']['files'])
    for name, expected in records.items():
        if sha256(git('show', 'HEAD:' + name)).hexdigest() != expected['git_blob_sha256']:
            raise InvalidInput('Committed code hash mismatch')
        if file_hash(ROOT / name) not in {expected['git_blob_sha256'], expected['tested_checkout_sha256']}:
            raise InvalidInput('Deployed code hash mismatch')
    for name, expected in freeze['unchanged_input_code_and_specification_git_blob_sha256'].items():
        blob = git('show', 'HEAD:' + name)
        if sha256(blob).hexdigest() != expected or (ROOT / name).read_bytes().replace(b'\r\n', b'\n') != blob:
            raise InvalidInput('Frozen dependency or specification mismatch')


def load_inputs():
    freeze = read(FREEZE)
    verify_code(freeze)
    pins = freeze['development']
    paths = {'development_packet': RELEASE, 'author_labels': FOLDER / 'labels.json',
             'author_lock': FOLDER / 'labels-lock.json', 'requirement_evidence': FOLDER / 'requirement-evidence-lock.json'}
    expected = {'development_packet': PACKET_HASH, 'author_labels': pins['author_labels_sha256'],
                'author_lock': pins['author_lock_sha256'], 'requirement_evidence': pins['requirement_evidence_file_sha256']}
    for name, path in paths.items():
        if file_hash(private_path(path)) != expected[name]:
            raise InvalidInput('Locked development input hash mismatch')
    envelope = read(paths['requirement_evidence'])
    gold = verify_evidence_lock(envelope)
    if (gold['selection_sha256'] != SELECTION_HASH or gold['author_labels_sha256'] != expected['author_labels']
            or gold['author_lock_sha256'] != expected['author_lock']):
        raise InvalidInput('Requirement evidence provenance mismatch')
    packet = read(RELEASE)
    cases = gold['cases']
    if (len(cases) != 17 or Counter(c['author_label'] for c in cases) != {'full': 8, 'partial': 6, 'missing': 3}
            or sum(any(r['status'] == 'supported' for r in c['labels']) for c in cases) != 14
            or [c['case_id'] for c in cases] != [c['case_id'] for c in packet['cases']]):
        raise InvalidInput('Development roster or denominator mismatch')
    # Exact source scopes only. Gold values, labels and locators never enter retrieval or prompting.
    excerpts = {}
    requests = []
    for case in cases:
        request = StudyRequest.model_validate(case['request'])
        requests.append(request)
        original = next(c for c in packet['cases'] if c['case_id'] == case['case_id'])
        if request.question != original['question'] or request.group_id != original['group_id']:
            raise InvalidInput('Authored request changed')
        expected_contexts = [source_context(request.group_id, c) for c in packet['source_scopes'][request.group_id]]
        if case['contexts'] != expected_contexts:
            raise InvalidInput('Declared excerpt scope changed')
        for context in case['contexts']:
            item = Excerpt(group_id=request.group_id, **context)
            if item.context_id in excerpts and excerpts[item.context_id] != item:
                raise InvalidInput('Inconsistent excerpt version')
            excerpts[item.context_id] = item
    hashes = {name: file_hash(path) for name, path in paths.items()}
    hashes['compatibility_freeze'] = file_hash(FREEZE)
    return envelope, requests, list(excerpts.values()), hashes


def verify_runtime(runtime, freeze):
    runtime.verify_artifacts()
    pins = freeze['recorded_runtime_artifact_sha256']
    paths = (runtime.model, runtime.server, runtime.tokenizer)
    actual = {path.name: file_hash(path) for path in paths}
    for path in paths:
        if actual[path.name] != pins[path.name]:
            raise InvalidInput('Pinned runtime artifact mismatch')
    libraries = {p.name: file_hash(p) for p in sorted(runtime.server.parent.glob('*.dll'))}
    return {'artifacts': actual, 'runtime_libraries': libraries,
            'python_version': platform.python_version(), 'python_executable_sha256': file_hash(sys.executable),
            'packages': subprocess.check_output([sys.executable, '-m', 'pip', 'freeze', '--all'], cwd=ROOT).decode().splitlines()}


class ProcessMemory:
    def __init__(self, pid):
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.psapi = ctypes.WinDLL('psapi', use_last_error=True)
        self.kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.kernel.OpenProcess.restype = wintypes.HANDLE
        self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        self.psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        self.handle = self.kernel.OpenProcess(0x0410, False, pid)
        if not self.handle:
            raise GuardStop('Cannot monitor server memory')

    def peak(self):
        counter = Counters()
        counter.cb = ctypes.sizeof(counter)
        if not self.psapi.GetProcessMemoryInfo(self.handle, ctypes.byref(counter), counter.cb):
            raise GuardStop('Cannot monitor server memory')
        return counter.PeakWorkingSetSize

    def close(self):
        self.kernel.CloseHandle(self.handle)


class RecordingHTTP:
    def __init__(self, underlying, folder):
        self.underlying, self.folder = underlying, folder
        self.calls = 0

    def open(self, request, **kwargs):
        url = request if isinstance(request, str) else request.full_url
        if not url.endswith('/completion'):
            return self.underlying.open(request, **kwargs)
        self.calls += 1
        if self.calls > 17:
            raise InvalidInput('Generation attempt limit exceeded')
        # Preserve actual request and response bytes before parsing, even on malformed output.
        stem = self.folder / f'generation-{self.calls:02}'
        payload = json.loads(request.data)
        if 'json_schema' not in payload:
            raise InvalidInput('The fixed JSON schema is required for every completion')
        write_new(stem.with_suffix('.schema.json'), {'json_schema': payload['json_schema'],
                                                    'sha256': digest(payload['json_schema'])})
        with stem.with_suffix('.request.json').open('xb') as stream:
            stream.write(request.data)
        with self.underlying.open(request, **kwargs) as response:
            raw = response.read()
        with stem.with_suffix('.response.json').open('xb') as stream:
            stream.write(raw)
        return io.BytesIO(raw)


@contextmanager
def server(runtime, folder, on_start=None):
    # Refuse an occupied port instead of attaching to another process.
    check_port()
    command = [str(runtime.server), '-m', str(runtime.model), '--host', '127.0.0.1', '--port', str(SETTINGS['port']),
               '-c', '4096', '-t', '6', '-tb', '6', '-b', '128', '-ub', '128', '--parallel', '1',
               '--temp', '0', '--seed', '1729', '-n', '384', '--no-warmup']
    process = None
    memory = None
    stop = threading.Event()
    fault = []
    observed = {'peak_server_bytes': 0, 'minimum_available_bytes': None}

    def check():
        if fault:
            raise GuardStop(fault[0])
        if process.poll() is not None:
            raise GuardStop('Server exited unexpectedly')

    def monitor():
        while not stop.wait(.1):
            try:
                available = physical_memory()['available_ram_bytes']
                peak = memory.peak()
                observed['peak_server_bytes'] = max(observed['peak_server_bytes'], peak)
                lowest = observed['minimum_available_bytes']
                observed['minimum_available_bytes'] = available if lowest is None else min(lowest, available)
                if available < SETTINGS['running_available_min_bytes'] or peak > SETTINGS['server_peak_max_bytes']:
                    raise GuardStop('Hardware memory guard tripped')
                check()
            except Exception as exc:
                fault.append(str(exc))
                if process.poll() is None:
                    process.terminate()
                return

    with (folder / 'server.log').open('xb') as log:
        try:
            if on_start is not None:
                on_start()
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            memory = ProcessMemory(process.pid)
            watcher = threading.Thread(target=monitor, daemon=True)
            watcher.start()
            deadline = time.monotonic() + 240
            ready = False
            while time.monotonic() < deadline:
                check()
                try:
                    with runtime._http.open(runtime.base_url + '/health', timeout=2) as response:
                        ready = json.load(response).get('status') == 'ok'
                    if ready:
                        break
                except (HTTPError, URLError, TimeoutError):
                    pass  # Startup polling only. Completion requests are never retried.
                time.sleep(.25)
            if not ready:
                raise GuardStop('Server startup timed out')
            check()
            yield check
            check()
        finally:
            stop.set()
            if process is not None and process.poll() is None:
                process.terminate()
                process.wait(timeout=15)
            if 'watcher' in locals():
                watcher.join(timeout=2)
            if memory is not None:
                memory.close()
            write_new(folder / 'hardware.json', {**observed, 'guard_tripped': bool(fault)})


def policy_metrics(gold, batch, policy_name):
    """Use the same fixed scorer on a policy's cached claims, without choosing a threshold."""
    # Graded output has no confidence field. Score its already emitted claims at
    # threshold zero with a sentinel, which cannot change that policy's output.
    projected = {'results': [{**r, 'policies': [{**p, 'variant': 'never_abstain_retrieve_and_answer',
                  'values': [{**v, 'confidence': v.get('confidence', 1.0)} for v in p.get('values', [])]}
                  for p in r.get('policies', []) if p['variant'] == policy_name]} for r in batch['results']]}
    return score_claims(gold['evidence'], predictions_from_batch(projected))


def graded_limit_counts(gold, results):
    by_id = {r['question_id']: r for r in results}
    counts = {'prose_supported_requirements': 0, 'prose_returned_requirements': 0,
              'fiscal_quarter_requirements': 0, 'fiscal_quarter_returned_requirements': 0}
    for case in gold['evidence']['cases']:
        result = by_id[case['case_id']]
        graded = next((p for p in result.get('policies', []) if p['variant'] == 'graded_sufficiency'), {})
        returned = {v['requirement_id'] for v in graded.get('values', [])}
        facts = case['request']['requested_facts']
        for fact, label in zip(facts, case['labels'], strict=True):
            rid = fact['requirement_id']
            if any(a['locator'].startswith('paragraph:') for a in label['anchors']):
                counts['prose_supported_requirements'] += 1
                counts['prose_returned_requirements'] += rid in returned
            if ' Q' in fact.get('period', '').upper():
                counts['fiscal_quarter_requirements'] += 1
                counts['fiscal_quarter_returned_requirements'] += rid in returned
    return counts


def full_tests(folder):
    completed = subprocess.run([sys.executable, '-m', 'pytest', '-q'], cwd=ROOT,
                               capture_output=True, timeout=300)
    raw = completed.stdout + completed.stderr
    with (folder / 'full-tests.log').open('xb') as stream:
        stream.write(raw)
    if completed.returncode:
        raise InvalidInput('Full test suite failed; read the private test log')
    text = raw.decode('utf-8', errors='replace')
    passed = re.search(r'(\d+) passed', text)
    warnings = re.search(r'(\d+) warnings?', text)
    if not passed:
        raise InvalidInput('Could not verify the full test count')
    return {'exit_code': 0, 'passed': int(passed[1]), 'warnings': int(warnings[1]) if warnings else 0,
            'log_sha256': sha256(raw).hexdigest()}


def pinned_runtime():
    return LocalRuntime('http://127.0.0.1:8091')


def publish(path, summary):
    write_new(path, summary)


def check_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', SETTINGS['port']))


def execute(*, root=OUTPUT, public=PUBLIC, input_loader=load_inputs, runtime_factory=pinned_runtime,
            runtime_verifier=verify_runtime, server_factory=server, memory_reader=physical_memory,
            test_runner=full_tests, claim_metadata=None, startup_preflight=None, defer_start_marker=False):
    root = private_path(root)
    root.mkdir(parents=True, exist_ok=True)
    attempt = root / ('attempt-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '-' + uuid4().hex[:8])
    attempt.mkdir()
    status = {'state': 'preflight', 'started_utc': now(), 'completed_cases': 0, 'planned_cases': 17,
              'generation_attempts': 0, 'evaluation_released': False, 'model_start_attempted': False}

    def progress(**fields):
        status.update(fields, updated_utc=now())
        update(attempt / 'status.json', status)

    progress()
    try:
        if (root / 'run.claim').exists():
            raise InvalidInput('A model-start attempt already exists. Automatic resume and rerun are disabled')
        before = memory_reader()
        write_new(attempt / 'ram-preflight.json', before)
        if before['available_ram_bytes'] < MIN_AVAILABLE:
            progress(state='blocked_ram', available_gib=before['available_ram_bytes'] / 2**30)
            return 2
        progress(state='validating')
        gold, requests, excerpts, hashes = input_loader()
        evidence = verify_evidence_lock(gold)
        if (len(requests) != 17 or len({r.case_id for r in requests}) != 17
                or {r.case_id for r in requests} != {c['case_id'] for c in evidence['cases']}
                or Counter(c['author_label'] for c in evidence['cases']) != {'full': 8, 'partial': 6, 'missing': 3}):
            raise InvalidInput('All 17 development requests and the fixed 8/6/3 mix are required')
        runtime = runtime_factory()
        environment = runtime_verifier(runtime, read(FREEZE))
        write_new(attempt / 'runtime-environment.json', environment)
        write_new(attempt / 'settings.json', SETTINGS)
        write_new(attempt / 'input-hashes.json', hashes)
        write_new(attempt / 'requests.json', [r.model_dump(exclude_none=True) for r in requests])
        corpus = build_corpus(excerpts, attempt / 'corpus')
        write_new(attempt / 'corpus-manifest.json', {'sha256': corpus.sha256, 'database_sha256': corpus.database_sha256,
                                                    'contexts': corpus.contexts})
        # Recheck available RAM immediately before allocating the server.
        before_start = memory_reader()
        write_new(attempt / 'ram-before-start.json', before_start)
        if before_start['available_ram_bytes'] < MIN_AVAILABLE:
            progress(state='blocked_ram', available_gib=before_start['available_ram_bytes'] / 2**30)
            return 2
        if public.exists():
            raise InvalidInput('Public result already exists')
        if startup_preflight is not None:
            startup_preflight()
        def mark_model_start():
            write_new(root / 'run.claim', {**(claim_metadata or {}), 'attempt': attempt.name, 'created_utc': now()})
            progress(model_start_attempted=True)
        if not defer_start_marker:
            mark_model_start()
        cache = GenerationCache(attempt / 'cache', {'environment_sha256': digest(environment), 'settings': SETTINGS,
                                                   'code_freeze_sha256': hashes['compatibility_freeze']})
        runtime._http = RecordingHTTP(runtime._http, attempt)
        prepared_cases, results = [], []
        structured_generations = 0
        context = (server_factory(runtime, attempt, mark_model_start) if defer_start_marker
                   else server_factory(runtime, attempt))
        with context as guard:
            if not status['model_start_attempted']:
                raise InvalidInput('Server factory did not record its model-start attempt')
            for request in sorted(requests, key=lambda r: r.case_id):
                guard()
                progress(state='preparing_case')
                prepared = prepare_corpus(corpus, request, runtime)
                prepared_cases.append(prepared)
                write_new(attempt / f'packing-{len(prepared_cases):02}.json', {
                    'case_id': request.case_id, 'prompt': prepared.packed.prompt, 'packing': prepared.packed.audit,
                    'retrieval': prepared.retrieval})
                guard()
                progress(state='generating_case')
                attempts_before = runtime._http.calls

                class Shared:
                    def generate(self, req, packed):
                        return cache.generate(corpus, prepared, runtime)

                result = run_prepared(prepared, Shared(), threshold=None)
                guard()
                progress(generation_attempts=runtime._http.calls)
                if runtime._http.calls != attempts_before + 1:
                    raise InvalidInput('Each case requires exactly one completion attempt')
                cached_path = cache.root / (cache.key(corpus, prepared) + '.json')
                if not cached_path.is_file():
                    raise InvalidInput('Generation cache record missing')
                cached_record = read(cached_path)['record']
                structured_generations += cached_record['status'] == 'success'
                if cached_record.get('failure_type') in {'OSError', 'TimeoutError', 'URLError', 'HTTPError', 'RuntimeError'}:
                    raise GuardStop('Operational generation failure; stopping without retry')
                # A cached failure is a terminal generation failure, retained in the denominator.
                results.append(result)
                write_new(attempt / f'case-{len(results):02}.json', result)
                progress(completed_cases=len(results), generation_attempts=runtime._http.calls)
        batch = {'results': results}
        write_new(attempt / 'batch.json', batch)
        predictions = predictions_from_batch(batch)
        write_new(attempt / 'predictions.json', predictions)
        if structured_generations == 0:
            failure_counts = {'development_questions': 17, 'supported_questions': 14,
                              'generation_attempts': runtime._http.calls, 'accepted_structured_generations': 0,
                              'generation_failure_questions': sum(p['failed'] for p in predictions)}
            write_new(attempt / 'denominators.json', failure_counts)
            write_new(attempt / 'failure-hashes.json', {p.relative_to(attempt).as_posix(): file_hash(p)
                      for p in sorted(attempt.rglob('*')) if p.is_file() and p.name != 'status.json'})
            progress(**failure_counts)
            raise InvalidGenerationBatch('Zero structured generations accepted; calibration gate failed')
        progress(state='calibrating')
        calibrated = calibrate(gold, predictions, development_selection_sha256=gold['evidence']['selection_sha256'])
        write_new(attempt / 'grid.json', calibrated['trials'])
        # Replay each cached generation for the chosen confidence policy. No model calls.
        replayed = []
        for prepared in prepared_cases:
            record_path = cache.root / (cache.key(corpus, prepared) + '.json')
            if not record_path.is_file():
                raise InvalidInput('Missing generation record')
            cached = read(record_path)
            if cached['sha256'] != digest(cached['record']):
                raise InvalidInput('Generation record hash mismatch')
            class Replay:
                def generate(self, req, packed):
                    key = cache.key(corpus, prepared)
                    path = cache.root / (key + '.json')
                    if not path.is_file():
                        raise InvalidInput('Missing generation record; replay cannot generate')
                    return cache.generate(corpus, prepared, runtime)
            replayed.append(run_prepared(prepared, Replay(), threshold=calibrated['threshold']))
        write_new(attempt / 'three-policies.json', {'results': replayed})
        if runtime._http.calls != status['generation_attempts']:
            raise InvalidInput('Policy replay attempted a model request')
        policies = {name: policy_metrics(gold, {'results': replayed}, name) for name in
                    ('never_abstain_retrieve_and_answer', 'confidence_threshold_abstainer', 'graded_sufficiency')}
        write_new(attempt / 'policy-aggregates.json', policies)
        limitations = graded_limit_counts(gold, replayed)
        write_new(attempt / 'graded-limitations.json', limitations)
        denominators = {'development_questions': 17, 'supported_questions': 14, 'requirements': 34,
                        'supported_requirements': 22, 'missing_requirements': 12,
                        'accepted_structured_generations': structured_generations,
                        'generation_failure_questions': sum(p['failed'] for p in predictions),
                        'generation_attempts': runtime._http.calls, 'generation_retries': 0}
        write_new(attempt / 'denominators.json', denominators)
        progress(state='testing')
        test_result = test_runner(attempt)
        write_new(attempt / 'test-result.json', test_result)
        # Revalidate the original bytes after inference, before locking the threshold.
        if input_loader()[3] != hashes:
            raise InvalidInput('An input changed during the run')
        file_hashes = {p.relative_to(attempt).as_posix(): file_hash(p) for p in sorted(attempt.rglob('*'))
                       if p.is_file() and p.name != 'status.json'}
        receipt = lock_calibration({**calibrated, 'denominators': denominators, 'input_file_hashes': hashes,
                                    'private_file_hashes': file_hashes, 'evaluation_released': False}, attempt / 'threshold-lock.json')
        write_new(attempt / 'hash-manifest.json', {**file_hashes, 'threshold-lock.json': file_hash(attempt / 'threshold-lock.json')})
        summary = {'status': 'complete', 'annotation_status': 'provisional, single-annotator',
                   'denominators': denominators, 'grid': calibrated['trials'], 'policies': policies,
                   'tests': test_result,
                   'graded_limitations': limitations,
                   'threshold': receipt['threshold'], 'hashes': {'threshold_receipt_sha256': file_hash(attempt / 'threshold-lock.json'),
                   'private_hash_manifest_sha256': file_hash(attempt / 'hash-manifest.json'), **hashes},
                   'evaluation_released': False}
        write_new(attempt / 'public-summary.json', summary)
        publish(public, summary)
        progress(state='complete', generation_failure_questions=denominators['generation_failure_questions'],
                 threshold=receipt['threshold'], public_summary_sha256=file_hash(public))
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        if 'runtime' in locals() and isinstance(getattr(runtime, '_http', None), RecordingHTTP):
            status['generation_attempts'] = runtime._http.calls
        progress(state='failed_calibration_gate' if isinstance(exc, InvalidGenerationBatch) else 'stopped',
                 failure_type=type(exc).__name__)
        # Details remain private. Public failures have aggregate progress and hashes only.
        write_new(attempt / 'stop.json', {'type': type(exc).__name__, 'message': str(exc), 'utc': now()})
        if not (attempt / 'denominators.json').exists():
            attempted = status['generation_attempts']
            accepted = locals().get('structured_generations', 0)
            failed = sum(r['status'] != 'completed' for r in locals().get('results', []))
            write_new(attempt / 'denominators.json', {
                'development_questions': 17, 'supported_questions': 14,
                'generation_attempts': attempted, 'accepted_structured_generations': accepted,
                'generation_failure_questions': max(failed, attempted - accepted),
                'unattempted_questions': 17 - attempted, 'generation_retries': 0})
        if not (attempt / 'failure-hashes.json').exists():
            write_new(attempt / 'failure-hashes.json', {p.relative_to(attempt).as_posix(): file_hash(p)
                      for p in sorted(attempt.rglob('*')) if p.is_file() and p.name != 'status.json'})
        return 2


def status():
    if not OUTPUT.exists():
        return {'state': 'not_started', 'evaluation_released': False}
    if (OUTPUT / 'run.claim').is_file():
        claimed = read(OUTPUT / 'run.claim')['attempt']
        if not isinstance(claimed, str) or Path(claimed).name != claimed or not claimed.startswith('attempt-'):
            raise InvalidInput('Invalid run marker')
        return read(OUTPUT / claimed / 'status.json')
    attempts = sorted(OUTPUT.glob('attempt-*/status.json'), key=lambda p: p.parent.name)
    return read(attempts[-1]) if attempts else {'state': 'not_started', 'evaluation_released': False}


def commit_results():
    if status().get('state') != 'complete' or not PUBLIC.is_file():
        raise InvalidInput('Completed calibration and public aggregates required')
    if git('branch', '--show-current').decode().strip() != 'codex/public-progress':
        raise InvalidInput('Wrong branch')
    if git('diff', '--cached', '--name-only'):
        raise InvalidInput('Index must be empty before staging the explicit public file')
    if git('rev-parse', 'HEAD:src').decode().strip() != SRC_TREE or git('diff', 'HEAD', '--', 'src'):
        raise InvalidInput('Frozen src mismatch')
    # Validate the allowlisted schema and private hash linkage before publication.
    summary = read(PUBLIC)
    allowed = {'status', 'annotation_status', 'denominators', 'grid', 'policies', 'threshold', 'hashes', 'evaluation_released',
               'graded_limitations', 'tests'}
    if set(summary) != allowed or summary['evaluation_released'] is not False:
        raise InvalidInput('Unexpected public result fields')
    if summary['denominators'].get('accepted_structured_generations', 0) <= 0:
        raise InvalidInput('An all-invalid or legacy unverified batch cannot be committed as calibration')
    if file_hash(PUBLIC) != status().get('public_summary_sha256'):
        raise InvalidInput('Public summary changed after the completed run')
    name = PUBLIC.relative_to(ROOT).as_posix()
    subprocess.run(['git', 'add', '--', name], cwd=ROOT, check=True)
    subprocess.run(['git', 'diff', '--cached', '--check'], cwd=ROOT, check=True)
    subprocess.run(['git', 'commit', '-m', 'docs: record locked development calibration aggregates', '--', name], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('run', 'status', 'commit'))
    args = parser.parse_args()
    if args.action == 'status':
        print(json.dumps(status(), indent=2))
    elif args.action == 'commit':
        commit_results()
    else:
        code = execute()
        print(json.dumps(status(), indent=2))
        sys.exit(code)


if __name__ == '__main__':
    main()
