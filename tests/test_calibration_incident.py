"""Invented HTTP responses exercise the production bridge and parser end to end."""

import io
import json
import math

import pytest

from app.research import calibration_run as run
from app.research.corpus_runner import CachedFailure, GenerationCache, build_corpus, prepare_corpus
from app.runtime import LocalRuntime
from tests.test_calibration_wrapper import invented_inputs, setup, attempt


def mocked_runtime(monkeypatch, shape):
    runtime = LocalRuntime('http://127.0.0.1:8091')
    monkeypatch.setattr(runtime, 'verify_artifacts', lambda: None)
    monkeypatch.setattr(runtime, 'count', lambda prompt: 100)
    calls = []

    def open_request(req, **kwargs):
        if isinstance(req, str):
            return io.BytesIO(json.dumps({'model_path': str(runtime.model), 'default_generation_settings': {'n_ctx': 4096},
                                         'total_slots': 1, 'build_info': 'b6096-fd1234cb'}).encode())
        payload = json.loads(req.data)
        calls.append(payload)
        source = json.loads(payload['prompt'].split('<|im_start|>user\n')[1].split('\n<|im_end|>')[0])
        evidence_id = source['source_records'][0]['evidence_id']
        if shape == 'prefixed_citation':
            evidence_id = 'evidence_id:' + evidence_id
        content = json.dumps({'answers': [{'requirement_id': r['requirement_id'], 'value': '7',
                                          'citations': [evidence_id]} for r in source['requirements']]})
        if shape == 'trailing_quote' or (shape == 'first_trailing_quote' and len(calls) == 1):
            content += '"'
        elif shape == 'delimiter':
            content = content.replace(', "value"', ' "value"', 1)
        elif shape == 'limit':
            content = content[:-5]
        response = {'content': content, 'completion_probabilities': [{'bytes': [b], 'logprob': -.2} for b in content.encode()],
                    'stop_type': 'limit' if shape == 'limit' else 'eos', 'truncated': False}
        return io.BytesIO(json.dumps(response).encode())

    monkeypatch.setattr(runtime._http, 'open', open_request)
    return runtime, calls


@pytest.mark.parametrize('shape,message', [
    ('trailing_quote', 'Generated output is not strict JSON; no repair/retry'),
    ('delimiter', 'Generated output is not strict JSON; no repair/retry'),
    ('prefixed_citation', 'Invalid generated requirement/value/citation contract'),
    ('limit', 'Runtime context/output truncated; no repair/retry'),
])
def test_real_bridge_preserves_private_failure_details_without_retry(monkeypatch, tmp_path, shape, message):
    runtime, calls = mocked_runtime(monkeypatch, shape)
    gold, requests, excerpts, _ = invented_inputs()
    corpus = build_corpus(excerpts, tmp_path / 'corpus')
    prepared = prepare_corpus(corpus, requests[0], runtime)
    cache = GenerationCache(tmp_path / 'cache', {'synthetic': True})
    with pytest.raises(CachedFailure):
        cache.generate(corpus, prepared, runtime)
    assert len(calls) == 1
    record = run.read(next(cache.root.glob('*.json')))['record']
    assert record['failure_type'] == 'ValueError'
    assert record['failure_message'] == message
    assert record['failure_stage'] == 'generation_or_candidate_validation'
    assert 'app' in record['private_traceback'] and 'runtime.py' in record['private_traceback']
    with pytest.raises(CachedFailure):
        cache.generate(corpus, prepared, runtime)
    assert len(calls) == 1


def test_all_invalid_real_bridge_responses_block_threshold_selection(monkeypatch, tmp_path):
    _, options = setup(monkeypatch, tmp_path)
    runtime, calls = mocked_runtime(monkeypatch, 'trailing_quote')
    options['runtime_factory'] = lambda: runtime
    monkeypatch.setattr(run, 'calibrate', lambda *a, **k: pytest.fail('Calibration ran on an all-invalid batch'))
    assert run.execute(**options) == 2
    folder = attempt(options)
    status = run.read(folder / 'status.json')
    assert status['state'] == 'failed_calibration_gate'
    assert status['generation_attempts'] == len(calls) == 17
    assert status['accepted_structured_generations'] == 0 and status['generation_failure_questions'] == 17
    assert (folder / 'failure-hashes.json').is_file()
    assert not (folder / 'threshold-lock.json').exists() and not (folder / 'grid.json').exists()
    assert not options['public'].exists()


def test_valid_synthetic_completion_uses_real_parser_and_raw_logprobs(monkeypatch, tmp_path):
    runtime, calls = mocked_runtime(monkeypatch, 'valid')
    _, requests, excerpts, _ = invented_inputs()
    corpus = build_corpus(excerpts, tmp_path / 'corpus')
    prepared = prepare_corpus(corpus, requests[0], runtime)
    candidates, _ = runtime.generate(prepared.request, prepared.packed)
    assert len(calls) == 1 and len(candidates) == 2
    assert all(c['confidence'] == pytest.approx(math.exp(-.2)) for c in candidates)
    assert calls[0]['temperature'] == 0 and calls[0]['seed'] == 1729 and calls[0]['n_predict'] == 384
    assert calls[0]['post_sampling_probs'] is False
