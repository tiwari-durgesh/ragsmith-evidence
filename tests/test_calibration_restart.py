"""Single-use restart tests use only invented inputs and mocked HTTP/model access."""

import io
import json
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError

import pytest

from app.research import calibration_restart as restart
from app.research import calibration_run as run
from app.research.calibration import calibrate
from tests.test_calibration_incident import mocked_runtime
from tests.test_calibration_wrapper import invented_inputs, setup


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob('*') if p.is_file()}


def configure(monkeypatch, tmp_path, shape='valid', low_ram=False, control=None):
    _, options = setup(monkeypatch, tmp_path)
    runtime, calls = mocked_runtime(monkeypatch, shape)
    original = tmp_path / 'original'
    original.mkdir()
    marker = original / 'run.claim'
    marker.write_bytes(b'{"synthetic_original":"preserved"}')
    (original / 'original-response.json').write_bytes(b'{"synthetic_output":"preserved"}')
    monkeypatch.setattr(restart, 'OUTPUT', tmp_path / 'restart-1')
    monkeypatch.setattr(restart, 'ORIGINAL_MARKER', marker)
    monkeypatch.setattr(restart, 'ORIGINAL_MARKER_SHA256', run.file_hash(marker))
    monkeypatch.setattr(run, 'load_inputs', invented_inputs)
    monkeypatch.setattr(restart, 'preparation_tests', lambda folder: {'passed': 1, 'failed': 0, 'synthetic': True})
    execute = run.execute
    control = {} if control is None else control

    def startup_preflight():
        if control.get('port_refusal'):
            raise run.InvalidInput('Invented occupied port before startup')

    monkeypatch.setattr(run, 'check_port', startup_preflight)

    def synthetic_execution(**kwargs):
        kwargs.update(runtime_factory=lambda: runtime, runtime_verifier=options['runtime_verifier'],
                      server_factory=control.get('server_factory', options['server_factory']),
                      memory_reader=lambda: {'available_ram_bytes': control.get('available_gib', 2 if low_ram else 3) * 2**30})
        return execute(**kwargs)

    monkeypatch.setattr(run, 'execute', synthetic_execution)
    return original, runtime, calls


def test_existing_model_start_claim_refused_without_writes(monkeypatch, tmp_path):
    original, _, calls = configure(monkeypatch, tmp_path)
    restart.OUTPUT.mkdir()
    (restart.OUTPUT / 'run.claim').write_text('synthetic prior marker')
    before_original, before_restart = snapshot(original), snapshot(restart.OUTPUT)
    with pytest.raises(FileExistsError):
        restart.start()
    assert snapshot(original) == before_original and snapshot(restart.OUTPUT) == before_restart
    assert calls == []


def test_existing_empty_directory_does_not_consume_model_start(monkeypatch, tmp_path):
    original, _, calls = configure(monkeypatch, tmp_path)
    restart.OUTPUT.mkdir()
    before = snapshot(original)
    assert restart.start() == 0
    assert len(calls) == 17 and snapshot(original) == before


def test_success_outputs_only_in_restart_namespace_and_links_original(monkeypatch, tmp_path):
    original, _, calls = configure(monkeypatch, tmp_path)
    before = snapshot(original)
    assert restart.start() == 0
    assert len(calls) == 17 and snapshot(original) == before
    assert set(p.name for p in tmp_path.iterdir()) == {'original', 'restart-1'}
    claim = run.read(restart.OUTPUT / 'run.claim')
    assert claim['restart_number'] == 1
    assert claim['original_run_marker_sha256'] == run.file_hash(original / 'run.claim')
    assert claim['output_limit'] == 384
    assert restart.status()['state'] == 'complete'
    assert (restart.OUTPUT / 'aggregate-summary.json').is_file()
    with pytest.raises(FileExistsError):
        restart.start()
    assert len(calls) == 17


@pytest.mark.parametrize('shape', ['trailing_quote', 'delimiter', 'prefixed_citation', 'limit', 'missing_probs'])
def test_all_invalid_responses_remain_in_denominator_and_block_threshold(monkeypatch, tmp_path, shape):
    original, runtime, calls = configure(monkeypatch, tmp_path, shape)
    before = snapshot(original)
    actual_open = runtime._http.open
    if shape == 'missing_probs':
        def changed_open(request, **kwargs):
            response = actual_open(request, **kwargs)
            if not isinstance(request, str) and shape == 'missing_probs':
                data = json.load(response)
                del data['completion_probabilities']
                return io.BytesIO(json.dumps(data).encode())
            return response
        monkeypatch.setattr(runtime._http, 'open', changed_open)
    monkeypatch.setattr(run, 'calibrate', lambda *args, **kwargs: pytest.fail('Threshold selection ran after a contract failure'))
    assert restart.start() == 2
    assert len(calls) == 17 and snapshot(original) == before
    assert restart.status()['state'] == 'failed_calibration_gate'
    attempt = next(restart.OUTPUT.glob('attempt-*'))
    assert not (attempt / 'threshold-lock.json').exists() and not (attempt / 'grid.json').exists()
    assert not (restart.OUTPUT / 'aggregate-summary.json').exists()
    counts = run.read(attempt / 'denominators.json')
    assert counts['generation_failure_questions'] == 17
    assert counts.get('unattempted_questions', 0) == 0
    with pytest.raises(FileExistsError):
        restart.start()
    assert len(calls) == 17


def test_prestartup_ram_refusal_preserved_and_does_not_consume_restart(monkeypatch, tmp_path):
    control = {'available_gib': 2}
    original, _, calls = configure(monkeypatch, tmp_path, control=control)
    before = snapshot(original)
    assert restart.start() == 2
    assert restart.status()['state'] == 'blocked_ram' and not calls
    assert snapshot(original) == before
    assert not (restart.OUTPUT / 'run.claim').exists()
    first = next(restart.OUTPUT.glob('attempt-*'))
    first_bytes = snapshot(first)
    control['available_gib'] = 3
    assert restart.start() == 0
    assert len(calls) == 17 and snapshot(first) == first_bytes and snapshot(original) == before


@pytest.mark.parametrize('refusal', ['input', 'port'])
def test_prestartup_input_refusal_can_be_corrected_without_new_allowance(monkeypatch, tmp_path, refusal):
    control = {'port_refusal': refusal == 'port'}
    original, _, calls = configure(monkeypatch, tmp_path, control=control)
    if refusal == 'input':
        def invalid_input():
            raise run.InvalidInput('Invented invalid pre-start input')
        monkeypatch.setattr(run, 'load_inputs', invalid_input)
    before = snapshot(original)
    assert restart.start() == 2
    assert not calls and not (restart.OUTPUT / 'run.claim').exists()
    first = next(restart.OUTPUT.glob('attempt-*'))
    prior = snapshot(first)
    monkeypatch.setattr(run, 'load_inputs', invented_inputs)
    control['port_refusal'] = False
    assert restart.start() == 0
    assert len(calls) == 17 and snapshot(first) == prior and snapshot(original) == before


def test_first_malformed_response_is_counted_without_aborting_other_cases(monkeypatch, tmp_path):
    original, _, calls = configure(monkeypatch, tmp_path, 'first_trailing_quote')
    before = snapshot(original)
    assert restart.start() == 0
    assert len(calls) == 17 and snapshot(original) == before
    result = run.read(restart.OUTPUT / 'aggregate-summary.json')
    counts = result['denominators']
    assert counts['development_questions'] == 17 and counts['supported_questions'] == 14
    assert counts['generation_failure_questions'] == 1 and counts['accepted_structured_generations'] == 16


def test_server_schema_rejection_stops_as_infrastructure_failure(monkeypatch, tmp_path):
    _, runtime, calls = configure(monkeypatch, tmp_path)
    actual_open = runtime._http.open
    def reject(request, **kwargs):
        if not isinstance(request, str):
            calls.append(json.loads(request.data))
            raise HTTPError(request.full_url, 400, 'Invented unsupported schema', {}, io.BytesIO())
        return actual_open(request, **kwargs)
    monkeypatch.setattr(runtime._http, 'open', reject)
    assert restart.start() == 2 and len(calls) == 1
    assert restart.status()['state'] == 'stopped'
    assert not (restart.OUTPUT / 'aggregate-summary.json').exists()
    with pytest.raises(FileExistsError):
        restart.start()


def test_active_preflight_refused_without_removing_its_lock(monkeypatch, tmp_path):
    _, _, calls = configure(monkeypatch, tmp_path)
    restart.OUTPUT.mkdir()
    lock = restart.OUTPUT / '.preflight.lock'
    lock.write_bytes(b'synthetic active preflight')
    with pytest.raises(FileExistsError):
        restart.start()
    assert lock.read_bytes() == b'synthetic active preflight' and not calls


def test_native_port_refusal_precedes_model_start_callback(monkeypatch, tmp_path):
    def refuse():
        raise run.InvalidInput('Invented port refusal')
    monkeypatch.setattr(run, 'check_port', refuse)
    starts = []
    with pytest.raises(run.InvalidInput):
        with run.server(object(), tmp_path, on_start=lambda: starts.append(True)):
            pytest.fail('Server startup was reached')
    assert not starts and not (tmp_path / 'server.log').exists()


def test_model_start_marker_blocks_restart_even_when_no_completion_occurs(monkeypatch, tmp_path):
    @contextmanager
    def failed_start(runtime, folder, on_start):
        on_start()
        raise run.GuardStop('Invented model-start failure')
        yield
    original, _, calls = configure(monkeypatch, tmp_path, control={'server_factory': failed_start})
    before = snapshot(original)
    assert restart.start() == 2 and not calls
    assert (restart.OUTPUT / 'run.claim').exists()
    assert restart.status()['model_start_attempted'] is True
    assert snapshot(original) == before
    with pytest.raises(FileExistsError):
        restart.start()


def test_status_before_run_is_read_only(monkeypatch, tmp_path):
    monkeypatch.setattr(restart, 'OUTPUT', tmp_path / 'missing')
    assert restart.status()['state'] == 'not_started'
    assert not restart.OUTPUT.exists()


def test_flat_region_uses_exact_grid_ties_then_always_abstain():
    envelope, _, _, _ = invented_inputs()
    predictions = []
    for case in envelope['evidence']['cases']:
        claims = [{'requirement_id': r['requirement_id'], 'value': r['raw_values'][0],
                   'confidence': .55, 'citations': r['anchors']} for r in case['labels'] if r['status'] == 'supported']
        predictions.append({'case_id': case['case_id'], 'claims': claims, 'failed': len(claims) < 2})
    predictions[14]['claims'] = [{'requirement_id': 'r0', 'value': '999', 'confidence': .3, 'citations': []}]
    selection = envelope['evidence']['selection_sha256']
    result = calibrate(envelope, predictions, development_selection_sha256=selection)
    assert result['threshold'] == .5
    assert next(t for t in result['trials'] if t['threshold'] == .3)['unsafe_questions'] == 1
    assert next(t for t in result['trials'] if t['threshold'] == .5)['unsafe_questions'] == 0
    for row in predictions:
        row.update(claims=[], failed=True)
    result = calibrate(envelope, predictions, development_selection_sha256=selection)
    assert result['threshold'] == 'always_abstain'
