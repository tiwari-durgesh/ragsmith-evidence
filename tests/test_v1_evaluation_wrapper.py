"""Invented 26-case fixtures only; real runtime parser over mocked HTTP."""

from contextlib import contextmanager
import io
import json
from pathlib import Path
from urllib.error import HTTPError

import pytest

from app.research import evaluation_run as ev
from app.research import calibration_run as base
from app.research.corpus_runner import StudyRequest
from tests.test_calibration_incident import mocked_runtime


def invented_packet():
    cases, scopes, requests = [], {}, []
    for index in range(26):
        group, context = f'invented-group-{index // 5}', f'invented-context-{index // 5}'
        scopes[group] = [{'context_id': context, 'table': [['Metric', '2025'], ['Revenue', '7'], ['Cash', '7']],
                          'paragraphs': [], 'source_reference': 'invented synthetic source', 'unit': 'USD'}]
        stratum = 'full' if index < 12 else 'partial' if index < 21 else 'missing'
        metrics = ('Revenue', 'Cash') if stratum == 'full' else ('Revenue', 'Debt') if stratum == 'partial' else ('Debt', 'Tax')
        request = StudyRequest(case_id=f'invented-{index:02}', question=f'Invented question {index}',
                               group_id=group, context_ids=[context], requested_facts=[
                                   {'requirement_id': f'r{n}', 'metric': metric, 'year': 2025}
                                   for n, metric in enumerate(metrics)])
        requests.append(request.model_dump(exclude_none=True))
        cases.append({'case_id': request.case_id, 'question': request.question, 'group_id': group,
                      'stratum': stratum, 'fact_ids': [f'invented-fact-{index}-{n}' for n in range(2)]})
    digest = ev.digest([c['case_id'] for c in cases])
    return {'seed': 1729, 'partition': 'evaluation', 'evaluation_selection_sha256': digest,
            'source_scopes': scopes, 'cases': cases}, requests, digest


def setup(monkeypatch, tmp_path, shape='valid', control=None):
    packet, raw, digest = invented_packet()
    requests, excerpts = ev.validate_packet(packet, raw, expected_digest=digest)
    runtime, calls = mocked_runtime(monkeypatch, shape)
    if shape == 'missing_probs':
        original_open = runtime._http.open
        def without_probabilities(request, **kwargs):
            response = original_open(request, **kwargs)
            if isinstance(request, str):
                return response
            data = json.load(response);del data['completion_probabilities']
            return io.BytesIO(json.dumps(data).encode())
        monkeypatch.setattr(runtime._http, 'open', without_probabilities)
    control = {} if control is None else control
    freeze = tmp_path / 'freeze.json'
    freeze.write_text('{}')
    monkeypatch.setattr(ev, 'FREEZE', freeze)
    monkeypatch.setattr(base, 'private_path', lambda p: Path(p))
    monkeypatch.setattr(base, 'check_port', lambda: None)
    root = tmp_path / 'outputs'

    def loader():
        if control.get('invalid_input'):
            raise base.InvalidInput('Invented invalid input')
        return requests, excerpts, {'synthetic_freeze': ev.digest('invented')}

    @contextmanager
    def server(runtime, folder, on_start):
        on_start()
        if control.get('startup_failure'):
            raise base.GuardStop('Invented startup failure')
        yield lambda: (_ for _ in ()).throw(base.GuardStop('Invented hardware trip')) if control.get('hardware_trip') else None

    options = {'root': root, 'input_loader': loader, 'runtime_factory': lambda: runtime,
               'runtime_verifier': lambda *a: {'synthetic': True}, 'server_factory': server,
               'memory_reader': lambda: {'available_ram_bytes': control.get('available_gib', 3) * 2**30}}
    monkeypatch.setattr(ev, 'OUTPUT', root)
    return options, runtime, calls, control


def attempt(options):
    return next(options['root'].glob('attempt-*'))


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob('*') if p.is_file()}


def test_full_batch_real_parser_one_request_each_three_policies_and_hashes(monkeypatch, tmp_path):
    options, runtime, calls, _ = setup(monkeypatch, tmp_path)
    monkeypatch.setattr(base, 'calibrate', lambda *a, **k: pytest.fail('Evaluation calibrated'))
    assert ev.execute(**options) == 0
    assert len(calls) == runtime._http.calls == 26
    folder = attempt(options)
    receipt = base.read(folder / 'run-receipt.json')
    assert receipt['denominators']['accepted_structured_generations'] == 26
    assert receipt['denominators']['generation_retries'] == 0
    assert receipt['sha256'] == ev.digest({k: v for k, v in receipt.items() if k != 'sha256'})
    results = base.read(folder / 'three-policies.json')['results']
    assert len(results) == 26
    for result in results:
        assert tuple(p['variant'] for p in result['policies']) == ev.POLICIES
        assert result['confidence_threshold'] == 'always_abstain'
        confidence = result['policies'][1]
        assert confidence['decision'] == 'abstain' and confidence['values'] == []
    for rel, h in base.read(folder / 'hash-manifest.json').items():
        assert base.file_hash(folder / rel) == h
    assert not list(folder.glob('*grid*')) and not list(folder.glob('*threshold-lock*'))
    assert ev.status()['state'] == 'complete'
    before = snapshot(options['root'])
    with pytest.raises(FileExistsError):
        ev.execute(**options)
    assert snapshot(options['root']) == before and len(calls) == 26
    assert all(p['n_predict'] == 384 and p['seed'] == 1729 and 'json_schema' in p for p in calls)


@pytest.mark.parametrize('shape', ['limit', 'trailing_quote', 'delimiter', 'prefixed_citation', 'missing_probs'])
def test_invalid_outputs_real_parser_retained_and_zero_accepted_gate(monkeypatch, tmp_path, shape):
    options, _, calls, _ = setup(monkeypatch, tmp_path, shape)
    assert ev.execute(**options) == 2 and len(calls) == 26
    assert ev.status()['state'] == 'failed_evaluation_gate'
    counts = base.read(attempt(options) / 'denominators.json')
    assert counts['evaluation_questions'] == 26 and counts['partial_questions'] == 9
    assert counts['supported_questions'] == 21 and counts['generation_failure_questions'] == 26
    assert counts['accepted_structured_generations'] == 0 and counts['unattempted_questions'] == 0
    assert not (attempt(options) / 'run-receipt.json').exists()
    with pytest.raises(FileExistsError):
        ev.execute(**options)
    assert len(calls) == 26


def test_mixed_failure_continues_without_repair(monkeypatch, tmp_path):
    options, _, calls, _ = setup(monkeypatch, tmp_path, 'first_trailing_quote')
    assert ev.execute(**options) == 0 and len(calls) == 26
    counts = base.read(attempt(options) / 'denominators.json')
    assert counts['accepted_structured_generations'] == 25
    assert counts['generation_failure_questions'] == counts['structured_generation_failures'] == 1


@pytest.mark.parametrize('gib', [0, 2, 2.409999])
def test_ram_preflight_refuses_before_reading_inputs_or_starting(monkeypatch, tmp_path, gib):
    options, _, calls, _ = setup(monkeypatch, tmp_path, control={'available_gib': gib})
    options['input_loader'] = lambda: pytest.fail('Loaded inputs below RAM guard')
    assert ev.execute(**options) == 2 and not calls
    assert ev.status()['state'] == 'blocked_ram'
    assert not (options['root'] / 'run.claim').exists()


def test_final_ram_recheck_does_not_consume_allowance(monkeypatch, tmp_path):
    options, _, calls, _ = setup(monkeypatch, tmp_path)
    samples = iter([3, 3, 2])
    options['memory_reader'] = lambda: {'available_ram_bytes': next(samples) * 2**30}
    assert ev.execute(**options) == 2 and not calls
    assert not (options['root'] / 'run.claim').exists()


def test_second_ram_check_refuses_before_server(monkeypatch, tmp_path):
    options, _, calls, _ = setup(monkeypatch, tmp_path)
    samples = iter([3, 2])
    options['memory_reader'] = lambda: {'available_ram_bytes': next(samples) * 2**30}
    assert ev.execute(**options) == 2 and not calls
    assert ev.status()['state'] == 'blocked_ram'
    assert not (options['root'] / 'run.claim').exists()


def test_prestartup_input_refusal_preserved_and_correctable(monkeypatch, tmp_path):
    options, _, calls, control = setup(monkeypatch, tmp_path, control={'invalid_input': True})
    assert ev.execute(**options) == 2 and not calls
    old = attempt(options); before = snapshot(old)
    assert not (options['root'] / 'run.claim').exists()
    control['invalid_input'] = False
    assert ev.execute(**options) == 0 and len(calls) == 26
    assert snapshot(old) == before


@pytest.mark.parametrize('kind', ['startup_failure', 'hardware_trip'])
def test_post_start_failure_consumes_model_start_and_preserves_denominators(monkeypatch, tmp_path, kind):
    options, _, calls, _ = setup(monkeypatch, tmp_path, control={kind: True})
    assert ev.execute(**options) == 2 and not calls
    assert (options['root'] / 'run.claim').exists()
    assert ev.status()['unattempted_questions'] == 26
    with pytest.raises(FileExistsError):
        ev.execute(**options)


def test_http_schema_rejection_stops_without_fallback(monkeypatch, tmp_path):
    options, runtime, calls, _ = setup(monkeypatch, tmp_path)
    original = runtime._http.open
    def rejected(request, **kwargs):
        if isinstance(request, str):
            return original(request, **kwargs)
        calls.append(json.loads(request.data))
        raise HTTPError(request.full_url, 400, 'Invented schema rejection', {}, io.BytesIO())
    monkeypatch.setattr(runtime._http, 'open', rejected)
    assert ev.execute(**options) == 2 and len(calls) == 1
    assert ev.status()['state'] == 'stopped'
    assert ev.status()['unattempted_questions'] == 25


def test_mismatch_digest_rejected_before_model_start(monkeypatch, tmp_path):
    options, _, calls, _ = setup(monkeypatch, tmp_path)
    packet, raw, _ = invented_packet()
    options['input_loader'] = lambda: ev.validate_packet(packet, raw)  # Real held digest intentionally differs.
    assert ev.execute(**options) == 2 and not calls
    assert not (options['root'] / 'run.claim').exists()


@pytest.mark.parametrize('fault', ['order', 'duplicate_id', 'fact_reuse', 'group_cap', 'scope', 'mix', 'request'])
def test_packet_contract_uses_invented_fixtures_only(fault):
    packet, raw, digest = invented_packet()
    if fault == 'order':packet['cases'].reverse()
    elif fault == 'duplicate_id':packet['cases'][0]['case_id'] = packet['cases'][1]['case_id']
    elif fault == 'fact_reuse':packet['cases'][0]['fact_ids'] = packet['cases'][1]['fact_ids']
    elif fault == 'group_cap':packet['cases'][5]['group_id'] = packet['cases'][0]['group_id']
    elif fault == 'scope':packet['source_scopes'].clear()
    elif fault == 'mix':packet['cases'][0]['stratum'] = 'missing'
    else:raw[0]['question'] = 'Another invented question'
    with pytest.raises((ValueError, KeyError)):
        ev.validate_packet(packet, raw, expected_digest=digest)


def test_authorization_gate_is_closed_before_inputs_are_read(monkeypatch):
    monkeypatch.setattr(ev, 'verify_preparation', lambda: ({}, {'release_authorized': False, 'inference_authorized': False}))
    monkeypatch.setattr(ev, 'pinned_file', lambda *a: pytest.fail('Touched held inputs without authorization'))
    with pytest.raises(base.InvalidInput, match='separate explicit'):
        ev.load_inputs()


def prepared_input_files(monkeypatch, tmp_path):
    """A complete future input contract, entirely invented and hash-bound."""
    packet, raw, digest = invented_packet()
    monkeypatch.setattr(ev, 'ROOT', tmp_path)
    monkeypatch.setattr(ev, 'HELD_DIGEST', digest)
    monkeypatch.setattr(base, 'private_path', lambda p: Path(p))
    folder = tmp_path / 'private';folder.mkdir()
    def save(name, data):
        p = folder / (name + '.json');base.write_new(p, data)
        return {'path': p.relative_to(tmp_path).as_posix(), 'sha256': base.file_hash(p)}
    pool = {'cases': packet['cases'], 'source_scopes': packet['source_scopes']}
    files = {'evaluation_packet': save('packet', packet), 'ordered_requests': save('requests', raw),
             'source_only_pool': save('pool', pool),
             'development_packet': save('development', {'cases': [{'group_id': 'another-invented-group',
                                                                    'fact_ids': ['other-invented-fact']}]})}
    pool_hash = files['source_only_pool']['sha256']
    monkeypatch.setattr(ev, 'POOL_HASH', pool_hash)
    allocation = {'held_evaluation_selection_sha256': digest, 'source_only_pool_sha256': pool_hash,
                  'development_packet_sha256': files['development_packet']['sha256']}
    files['allocation_receipt'] = save('allocation', allocation)
    receipt = {'locked': True, 'threshold': 'always_abstain',
               'input_file_hashes': {'compatibility_freeze': ev.CALIBRATION_FREEZE_HASH},
               'denominators': {'accepted_structured_generations': 10}}
    receipt['sha256'] = ev.digest(receipt)
    files['threshold_receipt'] = save('threshold', receipt)
    monkeypatch.setattr(ev, 'THRESHOLD_RECEIPT_HASH', files['threshold_receipt']['sha256'])
    for name in ['author_labels_lock', 'reviewer_labels_lock', 'adjudicated_evidence_lock']:
        files[name] = save(name, {'synthetic': True})
    manifest = {'schema': 'v1-evaluation-inputs-v1', 'partition': 'evaluation',
                'evaluation_selection_sha256': digest, 'source_only_pool_sha256': pool_hash,
                'threshold': 'always_abstain', 'files': files}
    release = {'release_authorized': True, 'inference_authorized': True,
               'run_inputs_manifest': save('manifest', manifest)}
    monkeypatch.setattr(ev, 'verify_preparation', lambda: ({}, release))
    return packet, raw, files, release, manifest


def test_complete_invented_input_manifest_validates_without_label_content(monkeypatch, tmp_path):
    packet, raw, files, _, _ = prepared_input_files(monkeypatch, tmp_path)
    requests, excerpts, hashes = ev.load_inputs()
    assert [r.case_id for r in requests] == [c['case_id'] for c in packet['cases']]
    assert len(excerpts) == 6 and hashes['threshold_receipt'] == files['threshold_receipt']['sha256']


@pytest.mark.parametrize('fault', ['digest', 'scope', 'question', 'file_hash', 'threshold'])
def test_frozen_input_tampering_refused_without_model(monkeypatch, tmp_path, fault):
    packet, raw, files, release, manifest = prepared_input_files(monkeypatch, tmp_path)
    if fault in {'digest', 'scope', 'question'}:
        if fault == 'digest':packet['cases'].reverse()
        elif fault == 'scope':packet['source_scopes'][packet['cases'][0]['group_id']][0]['paragraphs'] = ['Altered invented text']
        else:packet['cases'][0]['question'] = 'Altered invented question'
        path = tmp_path / files['evaluation_packet']['path']
        path.write_bytes(base.canonical(packet))
        # Even if a new manifest pins the changed file, held digest/pool binding must reject it.
        files['evaluation_packet']['sha256'] = base.file_hash(path)
    elif fault == 'file_hash':files['author_labels_lock']['sha256'] = '0' * 64
    else:manifest['threshold'] = 0.5
    path = tmp_path / release['run_inputs_manifest']['path']
    path.write_bytes(base.canonical(manifest))
    release['run_inputs_manifest']['sha256'] = base.file_hash(path)
    with pytest.raises(base.InvalidInput):ev.load_inputs()


def test_active_lock_and_existing_claim_refuse_without_writes(monkeypatch, tmp_path):
    options, _, calls, _ = setup(monkeypatch, tmp_path)
    root = options['root'];root.mkdir()
    lock = root / '.preflight.lock';lock.write_bytes(b'invented active preflight')
    before = snapshot(root)
    with pytest.raises(FileExistsError):ev.execute(**options)
    assert snapshot(root) == before and not calls


def test_original_namespaces_remain_untouched_and_all_writes_local(monkeypatch, tmp_path):
    options, _, calls, _ = setup(monkeypatch, tmp_path)
    for name in ['development-calibration', 'development-calibration-restart-1', 'held-evaluation']:
        folder = tmp_path / name;folder.mkdir();(folder / 'run.claim').write_bytes(b'invented preserved marker')
    before = {p.name:snapshot(p) for p in tmp_path.iterdir() if p.is_dir()}
    assert ev.execute(**options) == 0 and len(calls) == 26
    assert all(snapshot(tmp_path / name) == contents for name, contents in before.items())
    assert set(p.name for p in tmp_path.iterdir()) == {'freeze.json', 'outputs', *before}


def test_status_is_read_only_before_start(monkeypatch, tmp_path):
    monkeypatch.setattr(ev, 'OUTPUT', tmp_path / 'not-created')
    assert ev.status()['state'] == 'not_started'
    assert not ev.OUTPUT.exists()


def test_cli_without_approval_does_not_execute(monkeypatch):
    import sys
    monkeypatch.setattr(sys, 'argv', ['evaluation_run', 'run'])
    monkeypatch.setattr(ev, 'execute', lambda: pytest.fail('Unapproved Run executed'))
    with pytest.raises(SystemExit) as exc:ev.main()
    assert exc.value.code == 2


def test_wrapper_contains_separate_approval_and_no_commit_or_push_action():
    text = (ev.ROOT / 'scripts/run_v1_evaluation.ps1').read_text(encoding='utf-8')
    assert "[ValidateSet('Run', 'Status')]" in text
    assert '--approved-evaluation' in text and 'ApprovedEvaluation' in text
    assert 'git add' not in text and 'git push' not in text
