"""The calibration entry point is exercised only with invented gold and a fake model."""

from contextlib import contextmanager
import io
import json
from pathlib import Path
from urllib.request import Request

import pytest

from app.research import calibration_run as run
from app.decoding import completion_schema
from app.research.corpus_runner import Excerpt, StudyRequest
from app.research.requirement_evidence import identity, source_context, source_markers
from scripts.tatqa_excerpt_ingestion import digest


class FakeHTTP:
    def open(self, request, **kwargs):
        return io.BytesIO(b'{"synthetic":true}')


class FakeRuntime:
    def __init__(self):
        self._http = FakeHTTP()
        self.generations = 0
        self.malformed_at = None
        self.wrong_values = False
        self.guess_missing = False

    def count(self, prompt):
        return len(prompt.split())

    def generate(self, request, packed):
        self.generations += 1
        payload = json.dumps({'synthetic': True, 'json_schema': completion_schema(request, packed.evidence)}).encode()
        with self._http.open(Request('http://127.0.0.1:8091/completion', data=payload)) as response:
            json.load(response)
        if self.generations == self.malformed_at:
            raise ValueError('Invented malformed model result')
        answers = []
        for req in request.requirements:
            found = next((e for e in packed.evidence if e.kind == 'table_row' and
                          e.content.startswith(f'Metric: {req.metric};')), None)
            value = ('999' if self.wrong_values else '7') if found else ('999' if self.guess_missing else '')
            cited = found or (packed.evidence[0] if self.guess_missing else None)
            answers.append({'requirement_id': req.requirement_id, 'value': value,
                            'citations': [cited.evidence_id] if cited else [], 'confidence': 1.0 if self.wrong_values else .8,
                            'generation_failure': not value})
        return answers, {'synthetic': True}


@contextmanager
def fake_server(runtime, folder, on_start=None):
    if on_start is not None:
        on_start()
    yield lambda: None


def invented_inputs():
    ctx = source_context('invented-group', {'context_id': 'invented', 'table': [
        ['Metric', '2025'], ['Revenue', '7'], ['Cash', '7']], 'paragraphs': []})
    ctx['unit'] = 'USD'
    doc, version = identity(ctx)
    source = Excerpt(group_id='invented-group', **ctx)
    cases, requests = [], []
    for i in range(17):
        label = 'full' if i < 8 else 'partial' if i < 14 else 'missing'
        metrics = ('Revenue', 'Cash') if label == 'full' else ('Revenue', 'Debt') if label == 'partial' else ('Debt', 'Tax')
        request = StudyRequest(case_id=f'invented-{i:02}', question=f'Invented request {i}', group_id='invented-group',
                               context_ids=['invented'], requested_facts=[
                                   {'requirement_id': f'r{n}', 'metric': metric, 'year': 2025}
                                   for n, metric in enumerate(metrics)])
        requests.append(request)
        labels = []
        for n, metric in enumerate(metrics):
            if metric in ('Revenue', 'Cash'):
                labels.append({'requirement_id': f'r{n}', 'status': 'supported', 'raw_values': ['7'], 'unit': 'USD',
                    'value_markers': source_markers('7', 'USD'), 'anchors': [{
                        'context_id': 'invented', 'document_id': doc, 'document_version': version,
                        'locator': f'table:invented/row:{1 if metric == "Revenue" else 2}/column:1', 'source_quote': '7'}]})
            else:
                labels.append({'requirement_id': f'r{n}', 'status': 'missing', 'raw_values': [], 'unit': 'USD',
                    'anchors': [], 'absence_scan': {'terms': [metric, '2025'], 'all_rows_and_paragraphs': True,
                                                   'source_versions': {'invented': version}}})
        cases.append({'case_id': request.case_id, 'request': request.model_dump(exclude_none=True),
                      'contexts': [ctx], 'author_label': label, 'labels': labels})
    evidence = {'schema': 'requirement-evidence-v1', 'partition': 'development', 'data_origin': 'synthetic',
                'selection_sha256': digest([r.case_id for r in requests]), 'cases': cases}
    return {'evidence': evidence, 'sha256': digest(evidence)}, requests, [source], {'compatibility_freeze': digest('synthetic')}


def setup(monkeypatch, tmp_path):
    monkeypatch.setattr(run, 'private_path', lambda p: Path(p))
    runtime = FakeRuntime()
    options = dict(root=tmp_path / 'private', public=tmp_path / 'public.json', input_loader=invented_inputs,
                   runtime_factory=lambda: runtime, runtime_verifier=lambda *args: {'synthetic': True},
                   server_factory=fake_server, memory_reader=lambda: {'available_ram_bytes': 3 * 2**30},
                   test_runner=lambda folder: {'exit_code': 0, 'synthetic': True})
    return runtime, options


def attempt(options):
    return next(options['root'].glob('attempt-*'))


def test_run_records_once_replays_cache_locks_receipt_and_exports_aggregates(monkeypatch, tmp_path):
    runtime, options = setup(monkeypatch, tmp_path)
    assert run.execute(**options) == 0
    assert runtime.generations == runtime._http.calls == 17
    folder = attempt(options)
    state = run.read(folder / 'status.json')
    receipt = run.read(folder / 'threshold-lock.json')
    public = run.read(options['public'])
    assert state['state'] == 'complete' and receipt['locked'] is True
    assert len(receipt['trials']) == 12 and receipt['denominators']['supported_questions'] == 14
    assert receipt['denominators']['generation_attempts'] == 17
    assert set(public['policies']) == {'never_abstain_retrieve_and_answer', 'confidence_threshold_abstainer', 'graded_sufficiency'}
    assert public['threshold'] == .8 and public['denominators']['generation_failure_questions'] == 9
    assert not any(word in options['public'].read_text() for word in ('invented-', 'source_quote', 'locator', 'case_id'))
    assert public['evaluation_released'] is False
    for name, value in run.read(folder / 'hash-manifest.json').items():
        assert run.file_hash(folder / name) == value
    assert run.execute(**options) == 2
    assert runtime.generations == 17


@pytest.mark.parametrize('available', [0, 2 * 2**30, int(run.MIN_AVAILABLE) - 1])
def test_low_ram_does_not_read_inputs_or_start_runtime(monkeypatch, tmp_path, available):
    runtime, options = setup(monkeypatch, tmp_path)
    def forbidden():
        pytest.fail('Inputs were loaded below the RAM limit')
    options.update(memory_reader=lambda: {'available_ram_bytes': available}, input_loader=forbidden)
    assert run.execute(**options) == 2
    assert run.read(attempt(options) / 'status.json')['state'] == 'blocked_ram'
    assert runtime.generations == 0 and not (options['root'] / 'run.claim').exists()


def test_ram_recheck_stops_after_preparation_before_server(monkeypatch, tmp_path):
    runtime, options = setup(monkeypatch, tmp_path)
    samples = iter((3 * 2**30, 2 * 2**30))
    options['memory_reader'] = lambda: {'available_ram_bytes': next(samples)}
    assert run.execute(**options) == 2
    assert runtime.generations == 0
    assert not (options['root'] / 'run.claim').exists()


def test_invalid_input_preserves_record_and_stops(monkeypatch, tmp_path):
    runtime, options = setup(monkeypatch, tmp_path)
    def invalid():
        raise run.InvalidInput('Invented invalid lock')
    options['input_loader'] = invalid
    assert run.execute(**options) == 2
    assert run.read(attempt(options) / 'status.json')['failure_type'] == 'InvalidInput'
    assert runtime.generations == 0 and not options['public'].exists()


def test_hardware_guard_stops_without_threshold_and_disables_rerun(monkeypatch, tmp_path):
    runtime, options = setup(monkeypatch, tmp_path)
    @contextmanager
    def tripped(runtime, folder):
        yield lambda: (_ for _ in ()).throw(run.GuardStop('Invented guard trip'))
    options['server_factory'] = tripped
    assert run.execute(**options) == 2
    assert run.read(attempt(options) / 'status.json')['failure_type'] == 'GuardStop'
    assert not (attempt(options) / 'threshold-lock.json').exists()
    assert run.execute(**options) == 2 and runtime.generations == 0


def test_malformed_generation_is_retained_without_retry(monkeypatch, tmp_path):
    runtime, options = setup(monkeypatch, tmp_path)
    runtime.malformed_at = 2
    assert run.execute(**options) == 0
    assert runtime.generations == 17
    receipt = run.read(attempt(options) / 'threshold-lock.json')
    assert receipt['denominators']['generation_failure_questions'] == 10


def test_status_is_read_only_and_follows_claimed_attempt(monkeypatch, tmp_path):
    _, options = setup(monkeypatch, tmp_path)
    monkeypatch.setattr(run, 'OUTPUT', options['root'])
    assert run.status()['state'] == 'not_started' and not options['root'].exists()
    options['root'].mkdir()
    selected = options['root'] / 'attempt-a'
    selected.mkdir()
    run.write_new(selected / 'status.json', {'state': 'generating_case', 'completed_cases': 3})
    run.write_new(options['root'] / 'run.claim', {'attempt': selected.name})
    before = {str(p): p.read_bytes() for p in options['root'].rglob('*') if p.is_file()}
    assert run.status()['completed_cases'] == 3
    assert {str(p): p.read_bytes() for p in options['root'].rglob('*') if p.is_file()} == before


def test_fixed_always_abstain_fallback_without_extra_generations(monkeypatch, tmp_path):
    runtime, options = setup(monkeypatch, tmp_path)
    runtime.wrong_values = True
    assert run.execute(**options) == 0
    receipt = run.read(attempt(options) / 'threshold-lock.json')
    assert receipt['threshold'] == 'always_abstain'
    assert runtime.generations == 17


def test_policy_abstention_is_scored_without_becoming_generation_failure(monkeypatch, tmp_path):
    runtime, options = setup(monkeypatch, tmp_path)
    runtime.guess_missing = True
    assert run.execute(**options) == 0
    public = run.read(options['public'])
    assert public['denominators']['generation_failure_questions'] == 0
    assert public['policies']['confidence_threshold_abstainer']['macro_supported_coverage'] == 0
    assert public['policies']['graded_sufficiency']['macro_supported_coverage'] == 1


def test_commit_stages_only_allowlisted_public_note(monkeypatch, tmp_path):
    public = tmp_path / 'docs/development-calibration-aggregates.json'
    public.parent.mkdir()
    run.write_new(public, {'status': 'complete', 'annotation_status': 'provisional',
                          'denominators': {'accepted_structured_generations': 17},
                          'grid': [], 'policies': {}, 'threshold': 'always_abstain', 'hashes': {},
                          'evaluation_released': False, 'graded_limitations': {}, 'tests': {'passed': 1}})
    monkeypatch.setattr(run, 'ROOT', tmp_path)
    monkeypatch.setattr(run, 'PUBLIC', public)
    monkeypatch.setattr(run, 'status', lambda: {'state': 'complete', 'public_summary_sha256': run.file_hash(public)})
    def fake_git(*args):
        if args == ('branch', '--show-current'):
            return b'codex/public-progress\n'
        if args == ('rev-parse', 'HEAD:src'):
            return run.SRC_TREE.encode()
        return b''
    monkeypatch.setattr(run, 'git', fake_git)
    calls = []
    monkeypatch.setattr(run.subprocess, 'run', lambda args, **kwargs: calls.append(args))
    run.commit_results()
    assert calls[0] == ['git', 'add', '--', 'docs/development-calibration-aggregates.json']
    assert all('push' not in call and '.' not in call for call in calls)
    old = run.read(public)
    old['denominators'] = {'generation_failure_questions': 17}
    public.write_bytes(run.canonical(old))
    count = len(calls)
    with pytest.raises(run.InvalidInput, match='cannot be committed'):
        run.commit_results()
    assert len(calls) == count


def test_native_guard_and_server_arguments_use_mocked_process_only(monkeypatch, tmp_path):
    runtime = FakeRuntime()
    runtime.server, runtime.model, runtime.base_url = Path('fake-server'), Path('fake-model'), 'http://127.0.0.1:8091'
    runtime._http.open = lambda *args, **kwargs: io.BytesIO(b'{"status":"ok"}')
    commands = []

    class Process:
        pid = 123
        terminated = False
        def poll(self):
            return 1 if self.terminated else None
        def terminate(self):
            self.terminated = True
        def wait(self, **kwargs):
            return 1

    process = Process()
    def start(command, **kwargs):
        commands.append(command)
        return process

    class Memory:
        def __init__(self, pid):
            assert pid == 123
        def peak(self):
            return 7 * 2**30
        def close(self):
            pass

    @contextmanager
    def probe():
        class Socket:
            def bind(self, address):
                assert address == ('127.0.0.1', 8091)
        yield Socket()

    monkeypatch.setattr(run.socket, 'socket', probe)
    monkeypatch.setattr(run.subprocess, 'Popen', start)
    monkeypatch.setattr(run, 'ProcessMemory', Memory)
    monkeypatch.setattr(run, 'physical_memory', lambda: {'available_ram_bytes': 3 * 2**30})
    with pytest.raises(run.GuardStop):
        with run.server(runtime, tmp_path) as guard:
            for _ in range(20):
                if process.terminated:
                    break
                run.time.sleep(.02)
            guard()
    command = commands[0]
    for flag, expected in (('-t', '6'), ('-tb', '6'), ('-c', '4096'), ('-b', '128'), ('-ub', '128'),
                           ('--parallel', '1'), ('--temp', '0'), ('--seed', '1729'), ('-n', '384')):
        assert command[command.index(flag) + 1] == expected
    assert process.terminated and run.read(tmp_path / 'hardware.json')['guard_tripped'] is True
