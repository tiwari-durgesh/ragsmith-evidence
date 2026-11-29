"""Single-use linked restart. Imports perform no inference or filesystem writes."""

import argparse
import json
from pathlib import Path

from app.research import calibration_run as run


OUTPUT = run.ROOT / 'data/evaluation/generated/development-calibration-restart-1'
ORIGINAL_MARKER = run.ROOT / 'data/evaluation/generated/development-calibration/run.claim'
ORIGINAL_MARKER_SHA256 = 'd4cc5bdea2cbf51577055c0f8f153c815950d1fad352cc6f3268ca064275163c'


def linked_inputs():
    # Read-only linkage. No function in this entry point writes to the original run.
    preparation_tests(None)
    if run.file_hash(ORIGINAL_MARKER) != ORIGINAL_MARKER_SHA256:
        raise run.InvalidInput('Original incident marker differs from the approved link')
    gold, requests, excerpts, hashes = run.load_inputs()
    hashes = {**hashes, 'original_run_marker_sha256': ORIGINAL_MARKER_SHA256}
    return gold, requests, excerpts, hashes


def preparation_tests(folder):
    """Tests run before the freeze, never from the one-shot inference process."""
    record = run.read(run.FREEZE)['linked_calibration_restart']['preparation_tests']
    if record.get('failed') != 0 or record.get('passed', 0) < 1:
        raise run.InvalidInput('Passing preparation tests must be frozen before startup')
    return {**record, 'source': 'hash-locked preparation suite', 'rerun_during_restart': False}


def start():
    if OUTPUT.is_symlink():
        raise run.InvalidInput('Restart namespace cannot be a symbolic link')
    if OUTPUT.resolve().is_relative_to(ORIGINAL_MARKER.parent.resolve()):
        raise run.InvalidInput('Restart path must be separate from the original run')
    if (OUTPUT / 'run.claim').exists():
        raise FileExistsError('The model-start allowance has already been consumed')
    OUTPUT.mkdir(exist_ok=True)
    lock = OUTPUT / '.preflight.lock'
    # Exclusive, temporary preflight ownership is distinct from the permanent model-start marker.
    with lock.open('xb') as stream:
        stream.write(b'preflight in progress\n')
    try:
        validate_preflight_history()
        return run.execute(
            root=OUTPUT, public=OUTPUT / 'aggregate-summary.json', input_loader=linked_inputs,
            test_runner=preparation_tests, startup_preflight=run.check_port, defer_start_marker=True,
            claim_metadata={'restart_number': 1, 'original_run_marker_sha256': ORIGINAL_MARKER_SHA256,
                            'decoder': 'json_schema', 'output_limit': 384, 'truncation': 'case failure'})
    finally:
        lock.unlink()


def validate_preflight_history():
    for entry in OUTPUT.iterdir():
        if entry.name == '.preflight.lock':
            continue
        if not entry.is_dir() or not entry.name.startswith('attempt-') or entry.is_symlink():
            raise run.InvalidInput('Unexpected restart artifact; preserve it for review')
        record = run.read(entry / 'status.json')
        if (record.get('model_start_attempted') is not False or record.get('generation_attempts') != 0
                or record.get('state') not in {'blocked_ram', 'stopped'}
                or (entry / 'server.log').exists() or list(entry.glob('generation-*'))):
            raise run.InvalidInput('An attempt cannot be proven to be a refused preflight; preserve it for review')


def status():
    if not OUTPUT.exists():
        return {'state': 'not_started', 'restart_number': 1, 'evaluation_released': False}
    if (OUTPUT / 'run.claim').is_file():
        attempt = run.read(OUTPUT / 'run.claim')['attempt']
        if not isinstance(attempt, str) or not attempt.startswith('attempt-') or Path(attempt).name != attempt:
            raise run.InvalidInput('Invalid restart marker')
        return run.read(OUTPUT / attempt / 'status.json')
    records = list(OUTPUT.glob('attempt-*/status.json'))
    if not records:
        return {'state': 'namespace_reserved', 'restart_number': 1, 'evaluation_released': False}
    latest = max(records, key=lambda path: run.read(path).get('updated_utc', ''))
    return run.read(latest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('run', 'status'))
    parser.add_argument('--approved-restart', action='store_true')
    args = parser.parse_args()
    if args.action == 'status':
        print(json.dumps(status(), indent=2))
        return
    if not args.approved_restart:
        parser.error('Separate explicit approval is required before starting the restart')
    try:
        result = start()
        print(json.dumps(status(), indent=2))
    except FileExistsError:
        parser.exit(2, 'A model-start marker or active preflight exists. No concurrent run or second model-start is allowed.\n')
    except (ValueError, OSError) as exc:
        parser.exit(2, f'Restart refused: {exc}\n')
    raise SystemExit(result)


if __name__ == '__main__':
    main()
