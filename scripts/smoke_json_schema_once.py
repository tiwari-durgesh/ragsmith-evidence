"""One invented schema/logprob probe. Requires separate explicit user approval."""

import argparse
import json
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.research.calibration_run import (FREEZE, MIN_AVAILABLE, SETTINGS, RecordingHTTP,
                                         file_hash, physical_memory, read, server, verify_code,
                                         verify_runtime, write_new)
from app.research.development_labeling import private_path
from app.runtime import LocalRuntime, pack
from ragsmith.evidence.models import Evidence
from ragsmith.value_lookup import LookupQuestion, MetricLookup


OUTPUT = ROOT / 'data/evaluation/generated/json-schema-one-request-smoke'


def fixture():
    """All request, document and evidence identities are deliberately invented."""
    request = LookupQuestion('synthetic-schema-probe', 'What was the invented stock balance in 2026?', (
        MetricLookup('synthetic-stock', 'Invented stock balance', 2026, ('synthetic-document',)),))
    evidence = [Evidence('synthetic-evidence-001', 'synthetic-document', 'synthetic-version-001',
                         'table_row', 'Metric: Invented stock balance; 2026: 23',
                         'table:synthetic-only/row:1/column:1', metadata={'unit': 'invented units'})]
    return request, evidence


class OneCompletionHTTP(RecordingHTTP):
    def open(self, request, **kwargs):
        url = request if isinstance(request, str) else request.full_url
        if url.endswith('/completion') and self.calls:
            raise RuntimeError('The synthetic smoke permits only one completion request')
        return super().open(request, **kwargs)


def run():
    output = private_path(OUTPUT)
    output.mkdir(parents=True, exist_ok=True)
    if (output / 'smoke.claim').exists():
        raise RuntimeError('The synthetic smoke already has a model-start marker; do not retry automatically')
    folder = output / ('attempt-' + uuid4().hex)
    folder.mkdir()
    runtime = None
    try:
        memory = physical_memory()
        write_new(folder / 'ram-preflight.json', memory)
        if memory['available_ram_bytes'] < MIN_AVAILABLE:
            raise RuntimeError('Available RAM is below 2.41 GiB; no model startup')
        freeze = read(FREEZE)
        verify_code(freeze)
        runtime = LocalRuntime('http://127.0.0.1:8091')
        environment = verify_runtime(runtime, freeze)
        write_new(folder / 'environment.json', environment)
        write_new(folder / 'settings.json', SETTINGS)
        request, evidence = fixture()
        write_new(folder / 'synthetic-input.json', {'question_id': request.question_id, 'question': request.question,
                                                  'evidence_ids': [e.evidence_id for e in evidence]})
        before_start = physical_memory()
        write_new(folder / 'ram-before-start.json', before_start)
        if before_start['available_ram_bytes'] < MIN_AVAILABLE:
            raise RuntimeError('Available RAM is below 2.41 GiB; no model startup')
        write_new(output / 'smoke.claim', {'attempt': folder.name, 'restart_allowance_consumed': False})
        runtime._http = OneCompletionHTTP(runtime._http, folder)
        with server(runtime, folder) as guard:
            guard()
            packed = pack(request, evidence, runtime.count)
            write_new(folder / 'packing.json', packed.audit)
            guard()
            candidates, audit = runtime.generate(request, packed)
            guard()
        if runtime._http.calls != 1 or len(candidates) != 1 or candidates[0]['value_token_count'] < 1:
            raise RuntimeError('One parsed value with raw token log-probabilities was not returned')
        response = read(folder / 'generation-01.response.json')
        result = {'status': 'completed', 'synthetic_only': True, 'completion_requests': 1,
                  'schema_request_accepted': True, 'strict_parser_passed': True,
                  'value_token_count': candidates[0]['value_token_count'],
                  'exp_mean_raw_value_token_logprob': candidates[0]['confidence'],
                  'returned_probability_records': len(response.get('completion_probabilities', [])),
                  'output_tokens': response.get('tokens_predicted'),
                  'schema_sha256': audit['json_schema_sha256'], 'script_sha256': file_hash(Path(__file__)),
                  'compatibility_freeze_sha256': file_hash(FREEZE), 'restart_allowance_consumed': False,
                  'evaluation_released': False}
        write_new(folder / 'result.json', result)
        write_new(folder / 'hash-manifest.json', {p.name: file_hash(p) for p in folder.iterdir() if p.is_file()})
        print(json.dumps(result, indent=2))
        return 0
    except (Exception, KeyboardInterrupt) as exc:
        failure = {'status': 'stopped', 'failure_type': type(exc).__name__, 'message': str(exc),
                   'completion_requests': getattr(getattr(runtime, '_http', None), 'calls', 0),
                   'restart_allowance_consumed': False, 'evaluation_released': False}
        write_new(folder / 'stop.json', failure)
        print(json.dumps(failure, indent=2))
        return 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approved-one-request-smoke', action='store_true')
    args = parser.parse_args()
    if not args.approved_one_request_smoke:
        parser.error('Separate explicit user approval is required before running this synthetic smoke')
    sys.exit(run())


if __name__ == '__main__':
    main()
