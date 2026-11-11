"""The single fixed schema recipe is checked with invented requests and HTTP."""

import json

from app.decoding import completion_schema
from app.research import calibration_run as run
from app.research.corpus_runner import build_corpus, prepare_corpus
from app.runtime import MODEL_SHA256, SERVER_SHA256, OUTPUT_LIMIT, pack
from scripts.tatqa_excerpt_ingestion import digest
from tests.test_calibration_incident import mocked_runtime
from tests.test_calibration_wrapper import invented_inputs
from tests.test_demo_runtime import question, row


def test_schema_is_exact_recipe_without_expected_values_or_support_filter():
    request = question()
    schema = completion_schema(request, [row('z'), row('a'), row('irrelevant', 'Other', '999')])
    assert set(schema) == {'type', 'properties', 'required', 'additionalProperties'}
    assert schema['type'] == 'object' and schema['required'] == ['answers']
    assert schema['additionalProperties'] is False
    answers = schema['properties']['answers']
    assert answers['type'] == 'array' and answers['minItems'] == answers['maxItems'] == 2
    answer = answers['items']
    assert answer['type'] == 'object' and answer['additionalProperties'] is False
    assert answer['required'] == ['requirement_id', 'value', 'citations']
    assert answer['properties'] == {
        'requirement_id': {'type': 'string', 'enum': ['r', 'c']},
        'value': {'type': 'string'},
        'citations': {'type': 'array', 'items': {'type': 'string', 'enum': ['a', 'irrelevant', 'z']}}}
    assert schema == completion_schema(request, [row('irrelevant', 'Changed', '123'), row('a'), row('z')])


def test_empty_evidence_set_allows_only_empty_citation_arrays():
    schema = completion_schema(question(), [])
    citations = schema['properties']['answers']['items']['properties']['citations']
    assert citations == {'type': 'array', 'items': {'type': 'string'}, 'maxItems': 0}


def test_real_parser_gets_same_prompt_and_schema_is_saved_before_http(monkeypatch, tmp_path):
    runtime, calls = mocked_runtime(monkeypatch, 'valid')
    _, requests, excerpts, _ = invented_inputs()
    corpus = build_corpus(excerpts, tmp_path / 'corpus')
    prepared = prepare_corpus(corpus, requests[0], runtime)
    original_http = runtime._http
    actual_open = original_http.open

    def checked_open(request, **kwargs):
        if not isinstance(request, str):
            schema_file = tmp_path / 'generation-01.schema.json'
            assert schema_file.is_file() and (tmp_path / 'generation-01.request.json').is_file()
            stored = run.read(schema_file)
            assert stored['sha256'] == digest(json.loads(request.data)['json_schema'])
            assert stored['json_schema'] == json.loads(request.data)['json_schema']
        return actual_open(request, **kwargs)

    monkeypatch.setattr(original_http, 'open', checked_open)
    runtime._http = run.RecordingHTTP(original_http, tmp_path)
    candidates, audit = runtime.generate(prepared.request, prepared.packed)
    schema = completion_schema(prepared.request, prepared.packed.evidence)
    assert len(calls) == 1 and len(candidates) == 2
    assert calls[0]['prompt'] == prepared.packed.prompt
    assert calls[0]['json_schema'] == schema and calls[0]['n_predict'] == 384
    assert calls[0]['temperature'] == 0 and calls[0]['seed'] == 1729
    assert calls[0]['post_sampling_probs'] is False and calls[0]['n_probs'] == 5
    assert 'grammar' not in calls[0]
    assert audit['json_schema_sha256'] == digest(schema)
    assert audit['cache_key'] == digest([MODEL_SHA256, SERVER_SHA256, prepared.packed.prompt, OUTPUT_LIMIT, 1729, digest(schema)])
    _, cached = runtime.generate(prepared.request, prepared.packed)
    assert len(calls) == 1 and cached['inference_requests'] == 0


def test_cache_identity_changes_when_schema_changes_even_with_same_prompt(monkeypatch):
    runtime, calls = mocked_runtime(monkeypatch, 'valid')
    from app.runtime import Packed
    q = question()
    first = pack(q, [row('a'), row('b', 'Cash', '4')], lambda p: 100)
    # Keep prompt bytes fixed here to isolate the schema's contribution to identity.
    changed = Packed((row('a'), row('b', 'Cash', '4'), row('extra')), first.prompt, first.token_count, first.audit)
    # The mocked HTTP fixture returns request IDs and source IDs from the actual prompt.
    _, one = runtime.generate(q, first)
    _, two = runtime.generate(q, changed)
    assert len(calls) == 2 and one['cache_key'] != two['cache_key']
