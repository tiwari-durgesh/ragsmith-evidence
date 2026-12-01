"""Private source-only v1 packet/annotation tooling. Importing performs no work.

No model interface, inference, calibration, external API or public result writer.
Materialization requires separate explicit approval. All writes are git-ignored.
"""

import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import secrets
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.research import evaluation_run as evaluation
from app.research import calibration_run as base
from app.research.corpus_runner import StudyRequest
from scripts.tatqa_excerpt_ingestion import canonical, digest
from ragsmith.evaluation.agreement import cohen_kappa


OUTPUT = ROOT / 'data/evaluation/generated/v1-evaluation-inputs'
SELECTION = ROOT / 'data/evaluation/generated/partial-confirmation'
HELD = evaluation.HELD_DIGEST
COORDINATOR_HASH = 'f0f0e6557c79c50869a88e1855f60b5bce5c49e29c1deab8abab7ab5586f179c'
SELECTOR_HASH = '266739803044470b243fcbe0edb4b0013bf382b1d960dfc54131c95e61af1891'
ROLES = ('author', 'reviewer')
CASE_LABELS = {'full', 'partial', 'missing', 'unsure'}
FACT_LABELS = {'supported', 'missing', 'unsure'}
GUIDE = ROOT / 'docs/reviewer-kit/v1-evaluation-instructions.md'
GLOSSARY = ROOT / 'docs/reviewer-kit/glossary.md'


def checked_output(folder):
    folder = Path(folder)
    if folder.is_symlink() or folder.absolute() != folder.resolve():
        raise ValueError('Output path must not contain aliases or symbolic links')
    folder = base.private_path(folder)
    protected = [SELECTION, ROOT / 'data/evaluation/generated/development-calibration',
                 ROOT / 'data/evaluation/generated/development-calibration-restart-1', evaluation.OUTPUT]
    if any(folder.is_relative_to(p.resolve()) for p in protected):
        raise ValueError('Packet output overlaps protected study records')
    return folder


def verify_tooling():
    freeze, _ = evaluation.verify_preparation()
    pins = freeze['v1_packet_preparation']
    if pins['preparation_tests'].get('failed') != 0 or pins['preparation_tests'].get('passed', 0) < 1:
        raise ValueError('Passing packet preparation tests must be frozen')
    for name, record in pins['files'].items():
        if (sha256(base.git('show', 'HEAD:' + name)).hexdigest() != record['git_blob_sha256']
                or base.file_hash(ROOT / name) != record['tested_checkout_sha256']):
            raise ValueError('Packet tooling differs from its committed freeze')


def production_inputs():
    """Called only by an explicitly approved materialize command, never tests."""
    pool_path = SELECTION / 'selection-stage/source-only-pool.json'
    allocation_path = SELECTION / 'selection-stage/allocation-receipt.json'
    coordinator_path = SELECTION / 'frozen-session/coordinator-reservation.json'
    selector_path = SELECTION / 'select_frozen.py'
    pins = base.read(base.FREEZE)['v1_packet_preparation']['private_input_hashes']
    for path in (pool_path, allocation_path, coordinator_path, selector_path):
        if base.file_hash(base.private_path(path)) != pins[path.relative_to(ROOT).as_posix()]:
            raise ValueError('Frozen allocation/pool/selector bytes changed')
    if base.file_hash(pool_path) != evaluation.POOL_HASH or base.file_hash(coordinator_path) != COORDINATOR_HASH:
        raise ValueError('Frozen pool or coordinator commitment changed')
    if base.file_hash(selector_path) != SELECTOR_HASH:
        raise ValueError('Original source-only allocation algorithm changed')
    # Load definitions only; never execute the private helper's main() or write its folders.
    namespace = {'__name__': '_frozen_v1_selection_definitions', '__file__': str(selector_path)}
    exec(compile(selector_path.read_bytes(), str(selector_path), 'exec'), namespace)
    return base.read(pool_path), base.read(coordinator_path), base.read(allocation_path), namespace['select']


def ordered_requests(packet):
    """Same mechanical decomposition as the frozen development evidence adapter."""
    output = []
    for case in packet['cases']:
        if len(case['requirements']) != 2 or len(case['source_checks']) != 2:
            raise ValueError('Exactly two original requirements/checks are required')
        facts = []
        for index, (req, check) in enumerate(zip(case['requirements'], case['source_checks'], strict=True), 1):
            if isinstance(req, dict):
                metric, period = req['metric'], req['period']
            elif isinstance(req, str):
                metric = check['metric']
                period = f"{check['time_scope']} {check['period']}".strip()
            else:
                raise ValueError('Unrecognized frozen requirement; no guessing is permitted')
            facts.append({'requirement_id': f'requirement-{index}', 'metric': metric, 'period': period})
        request = StudyRequest(case_id=case['case_id'], question=case['question'], group_id=case['group_id'],
                               context_ids=[c['context_id'] for c in packet['source_scopes'][case['group_id']]],
                               requested_facts=facts)
        output.append(request.model_dump(exclude_none=True))
    return output


def assemble_packet(pool, coordinator, allocation, selector, *, expected_digest=HELD):
    """Reproduce the existing first-feasible reservation, never search another pool."""
    if (pool['seed'] != 1729 or coordinator['seed'] != 1729 or allocation['seed'] != 1729
            or allocation['held_evaluation_selection_sha256'] != expected_digest
            or pool['coordinator_freeze_sha256'] != allocation['coordinator_freeze_sha256']):
        raise ValueError('Reservation metadata differs from the freeze')
    result = selector(pool['cases'], coordinator['roles'])
    if result is None:
        raise ValueError('The frozen reservation cannot be reproduced; do not reselect')
    development, cases = result
    if digest([c['case_id'] for c in development]) != allocation['development_selection_sha256']:
        raise ValueError('Development reservation changed')
    ids = [c['case_id'] for c in cases]
    if digest(ids) != expected_digest:
        raise ValueError('Held evaluation digest mismatch; no packet may be exposed')
    groups = {c['group_id'] for c in cases}
    if ({c['group_id'] for c in development} & groups
            or {f for c in development for f in c['fact_ids']} & {f for c in cases for f in c['fact_ids']}):
        raise ValueError('Roles share groups or underlying facts')
    pool_cases = {c['case_id']: c for c in pool['cases']}
    if any(pool_cases.get(c['case_id']) != c for c in cases):
        raise ValueError('Materialized records differ from the exact frozen pool')
    packet = {'seed': 1729, 'partition': 'evaluation', 'evaluation_selection_sha256': expected_digest,
              'source_scopes': {g: pool['source_scopes'][g] for g in sorted(groups)}, 'cases': list(cases)}
    requests = ordered_requests(packet)
    evaluation.validate_packet(packet, requests, expected_digest=expected_digest)
    return packet, requests


def blind_materials(packet, requests, salt):
    crosswalk = {c['case_id']: 'Q-' + digest([salt, c['case_id']])[:16] for c in packet['cases']}
    if len(set(crosswalk.values())) != 26:
        raise ValueError('Opaque-ID collision')
    projected = []
    for case, request in zip(packet['cases'], requests, strict=True):
        facts = [{**fact, 'unit': req.get('unit', '') if isinstance(req, dict) else ''}
                 for fact, req in zip(request['requested_facts'], case['requirements'], strict=True)]
        projected.append({'id': crosswalk[case['case_id']], 'question': case['question'], 'requirements': facts,
                          'excerpts': [{'table': c['table'], 'paragraphs': c.get('paragraphs', [])}
                                       for c in packet['source_scopes'][case['group_id']]]})
    bundle = digest(sorted(projected, key=lambda c: c['id']))
    templates, sheets = {}, {}
    for role in ROLES:
        rows = sorted(projected, key=lambda c: digest([1729, role + '-blind-order', c['id']]))
        template = {'schema': 'v1-blind-template-v1', 'role': role, 'source_bundle_sha256': bundle, 'cases': rows}
        sheet = {'schema': 'v1-blind-return-v1', 'template_sha256': digest(template), 'annotator_id': '',
                 'independent': False, 'cases': [
                     {'id': c['id'], 'label': '', 'reason': '', 'source_anchor': '', 'requirements': [
                         {'requirement_id': f['requirement_id'], 'status': '', 'value': '', 'unit': f['unit'],
                          'source_anchor': '', 'absence_terms': [], 'full_scope_checked': False}
                         for f in c['requirements']]} for c in rows]}
        templates[role], sheets[role] = template, sheet
    return crosswalk, templates, sheets


def review_html(template, sheet):
    """Embed only the blinded view/blank return, never coordinator data."""
    parts = ['<!doctype html><meta charset="utf-8"><title>Independent source review</title>',
             '<style>body{font:17px/1.5 system-ui;max-width:1100px;margin:2em auto;padding:1em}',
             'table{border-collapse:collapse}td,th{border:1px solid #999;padding:.4em}',
             'textarea,input{font:inherit;max-width:100%}textarea{display:block;width:95%;min-height:3em}',
             'article{border-top:2px solid #888;margin-top:2em;padding-top:1em}label{display:block;margin:.5em 0}</style>',
             '<h1>Independent source review</h1><p>Use only the supplied excerpts. Read instructions.md first. ',
             'No other labels or model outputs are included. Cell coordinates are one-based, including headers.</p>',
             '<p>Save downloads labels.json; place that file in your own role folder. Pause the timer before locking.</p>',
             '<label>Annotator ID (a nickname is enough) <input id="annotator"></label>',
             '<label><input id="independent" type="checkbox"> I worked independently without other labels or system outputs.</label>',
             '<button onclick="save()">Save labels.json</button>']
    for c in template['cases']:
        parts.append(f'<article data-id="{escape(c["id"], quote=True)}"><h2>{escape(c["id"])}</h2><p>{escape(c["question"])}</p>')
        for i, ex in enumerate(c['excerpts'], 1):
            width = max(map(len, ex['table']), default=0)
            parts.append(f'<h3>Excerpt {i}</h3><table><tr><th>Row</th>' + ''.join(f'<th>C{k}</th>' for k in range(1, width + 1)) + '</tr>')
            for row, cells in enumerate(ex['table'], 1):
                parts.append(f'<tr><th>R{row}</th>' + ''.join(f'<td>{escape(v)}</td>' for v in cells) + '</tr>')
            parts.append('</table>')
            for n, paragraph in enumerate(ex['paragraphs'], 1):
                parts.append(f'<p><b>Excerpt {i}, P{n}</b> {escape(paragraph)}</p>')
        for fact in c['requirements']:
            parts.append(f'<fieldset data-requirement="{escape(fact["requirement_id"], quote=True)}"><legend>{escape(fact["requirement_id"])}</legend>')
            parts.append(f'<p>{escape(fact["metric"])}; period: {escape(str(fact.get("period", fact.get("year", ""))))}; requested unit: {escape(fact["unit"])}</p>')
            parts.append('<label>Status <select name="status"><option value=""></option><option>supported</option><option>missing</option><option>unsure</option></select></label>')
            for name, label in [('value', 'Exact source value (supported only)'), ('unit', 'Source unit'),
                                ('source_anchor', 'Source address or full checked scope'), ('absence_terms', 'Absence search terms, separated by semicolons (missing only)')]:
                parts.append(f'<label>{label}<input name="{name}"></label>')
            parts.append('<label><input name="full_scope_checked" type="checkbox"> For missing: I scanned every supplied table and paragraph.</label></fieldset>')
        parts.append('<label>Question label <select name="case_label"><option value=""></option><option>full</option><option>partial</option><option>missing</option><option>unsure</option></select></label>')
        parts.append('<label>One-line reason<textarea name="case_reason"></textarea></label><label>Supporting addresses / checked scope<textarea name="case_source_anchor"></textarea></label></article>')
    # Escape '<' in JSON so source text cannot terminate an inline script.
    blank = json.dumps(sheet, ensure_ascii=True).replace('<', '\\u003c')
    parts.append('<script>const initial=' + blank + ';\n' + r'''
const key='v1-review-'+initial.template_sha256;
function collect(){const x=JSON.parse(JSON.stringify(initial));x.annotator_id=document.querySelector('#annotator').value;
x.independent=document.querySelector('#independent').checked;
x.cases=[...document.querySelectorAll('article')].map(a=>({id:a.dataset.id,label:a.querySelector('[name=case_label]').value,
reason:a.querySelector('[name=case_reason]').value,source_anchor:a.querySelector('[name=case_source_anchor]').value,
requirements:[...a.querySelectorAll('fieldset')].map(f=>({requirement_id:f.dataset.requirement,status:f.querySelector('[name=status]').value,
value:f.querySelector('[name=value]').value,unit:f.querySelector('[name=unit]').value,source_anchor:f.querySelector('[name=source_anchor]').value,
absence_terms:f.querySelector('[name=absence_terms]').value.split(';').map(s=>s.trim()).filter(Boolean),full_scope_checked:f.querySelector('[name=full_scope_checked]').checked}))}));return x;}
function restore(x){if(x.template_sha256!==initial.template_sha256)return;
document.querySelector('#annotator').value=x.annotator_id||'';document.querySelector('#independent').checked=!!x.independent;
document.querySelectorAll('article').forEach((a,i)=>{let c=x.cases[i];if(!c||c.id!==a.dataset.id)return;
['label','reason','source_anchor'].forEach(k=>a.querySelector('[name=case_'+k+']').value=c[k]);
a.querySelectorAll('fieldset').forEach((f,j)=>{let r=c.requirements[j];['status','value','unit','source_anchor'].forEach(k=>f.querySelector('[name='+k+']').value=r[k]);
f.querySelector('[name=absence_terms]').value=r.absence_terms.join('; ');f.querySelector('[name=full_scope_checked]').checked=r.full_scope_checked;});});}
try{const saved=localStorage.getItem(key);if(saved)restore(JSON.parse(saved));}catch(e){}
document.addEventListener('input',()=>{try{localStorage.setItem(key,JSON.stringify(collect()));}catch(e){}});
function save(){const x=collect();const blob=new Blob([JSON.stringify(x,null,2)+'\n'],{type:'application/json'});
const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='labels.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
</script>''')
    return '\n'.join(parts).encode('utf-8')


def materialize_bundle(pool, coordinator, allocation, selector, output, *, expected_digest=HELD, salt=None):
    packet, requests = assemble_packet(pool, coordinator, allocation, selector, expected_digest=expected_digest)
    crosswalk, templates, sheets = blind_materials(packet, requests, salt or secrets.token_hex(32))
    output = checked_output(output)
    output.mkdir(parents=True, exist_ok=False)  # Never overwrite a prior packet/session.
    (output / 'coordinator').mkdir()
    base.write_new(output / 'evaluation-packet.json', packet)
    base.write_new(output / 'ordered-requests.json', requests)
    base.write_new(output / 'coordinator/opaque-id-crosswalk.json', crosswalk)
    readonly = ['evaluation-packet.json', 'ordered-requests.json', 'coordinator/opaque-id-crosswalk.json']
    for role in ROLES:
        folder = output / role;folder.mkdir()
        base.write_new(folder / 'template.json', templates[role])
        base.write_new(folder / 'labels-template.json', sheets[role])
        base.write_new(folder / 'labels.json', sheets[role])
        (folder / 'review.html').write_bytes(review_html(templates[role], sheets[role]))
        (folder / 'instructions.md').write_bytes(GUIDE.read_bytes())
        (folder / 'glossary.md').write_bytes(GLOSSARY.read_bytes())
        readonly.extend(f'{role}/{name}' for name in ('template.json', 'labels-template.json', 'review.html', 'instructions.md', 'glossary.md'))
    files = {name: base.file_hash(output / name) for name in readonly}
    receipt = {'schema': 'v1-packet-materialization-v1', 'selection_sha256': expected_digest, 'cases': 26,
               'source_bundle_sha256': templates['author']['source_bundle_sha256'], 'seed': 1729,
               'source_only_pool_sha256': allocation['source_only_pool_sha256'],
               'allocation_sha256': digest(allocation), 'files': files, 'created_utc': base.now()}
    receipt['sha256'] = digest(receipt)
    base.write_new(output / 'materialization-receipt.json', receipt)
    return {'cases': 26, 'selection_sha256': expected_digest,
            'materialization_receipt_sha256': base.file_hash(output / 'materialization-receipt.json'),
            'inference_authorized': False}


def verify_bundle(folder):
    folder = checked_output(folder)
    receipt = base.read(folder / 'materialization-receipt.json')
    if receipt['sha256'] != digest({k: v for k, v in receipt.items() if k != 'sha256'}):
        raise ValueError('Materialization receipt digest mismatch')
    for name, expected in receipt['files'].items():
        path = folder / name
        if not path.resolve().is_relative_to(folder) or base.file_hash(path) != expected:
            raise ValueError('Read-only packet/template changed')
    return folder, receipt


def validate_return(sheet, template):
    if (set(sheet) != {'schema', 'template_sha256', 'annotator_id', 'independent', 'cases'}
            or sheet['schema'] != 'v1-blind-return-v1' or sheet['template_sha256'] != digest(template)
            or not isinstance(sheet['annotator_id'], str) or not sheet['annotator_id'].strip()
            or sheet['independent'] is not True or not isinstance(sheet['cases'], list)
            or len(sheet['cases']) != 26):
        raise ValueError('Complete, independently attributed, template-bound return required')
    for row, original in zip(sheet['cases'], template['cases'], strict=True):
        if (set(row) != {'id', 'label', 'reason', 'source_anchor', 'requirements'} or row['id'] != original['id']
                or row['label'] not in CASE_LABELS
                or any(not isinstance(row[k], str) or not row[k].strip() for k in ('reason', 'source_anchor'))
                or not isinstance(row['requirements'], list) or len(row['requirements']) != 2):
            raise ValueError('Invalid case label, roster, reason or source scope')
        statuses = []
        for fact, expected in zip(row['requirements'], original['requirements'], strict=True):
            if (set(fact) != {'requirement_id', 'status', 'value', 'unit', 'source_anchor', 'absence_terms', 'full_scope_checked'}
                    or fact['requirement_id'] != expected['requirement_id'] or fact['status'] not in FACT_LABELS
                    or any(not isinstance(fact[k], str) for k in ('value', 'unit', 'source_anchor'))
                    or not fact['source_anchor'].strip() or type(fact['full_scope_checked']) is not bool
                    or not isinstance(fact['absence_terms'], list)
                    or any(not isinstance(t, str) or not t.strip() for t in fact['absence_terms'])):
                raise ValueError('Invalid requirement fields or source locator')
            if fact['status'] == 'supported' and (not fact['value'].strip() or not fact['unit'].strip()):
                raise ValueError('Supported requires exact source value and unit')
            if fact['status'] == 'missing' and (fact['value'].strip() or not fact['absence_terms'] or not fact['full_scope_checked']):
                raise ValueError('Missing requires blank value, terms and complete-scope scan')
            statuses.append(fact['status'])
        expected = 'unsure' if 'unsure' in statuses else ('missing', 'partial', 'full')[statuses.count('supported')]
        if row['label'] != expected:
            raise ValueError('Question label disagrees with the two requirement judgments')
    return sheet


def lock_return(folder, role):
    folder, receipt = verify_bundle(folder)
    if role not in ROLES:
        raise ValueError('Unknown annotator role')
    role_folder = folder / role
    clock = role_folder / 'time.json'
    if clock.exists() and base.read(clock).get('active_since'):
        raise ValueError('Pause the active timer before locking')
    raw = (role_folder / 'labels.json').read_bytes()
    template = base.read(role_folder / 'template.json')
    sheet = validate_return(json.loads(raw.decode('utf-8-sig')), template)
    lock = {'schema': 'v1-blind-lock-v1', 'role': role, 'labels_sha256': sha256(raw).hexdigest(),
            'template_sha256': digest(template), 'source_bundle_sha256': receipt['source_bundle_sha256'],
            'materialization_receipt_sha256': base.file_hash(folder / 'materialization-receipt.json'),
            'status': 'provisional, independently returned; not adjudicated', 'cases': 26, 'saved_utf8': raw.decode('utf-8-sig')}
    # Preserve exact bytes, including a possible UTF-8 BOM, separately from decoded JSON.
    lock['saved_hex'] = raw.hex()
    lock['sha256'] = digest(lock)
    base.write_new(role_folder / 'labels-lock.json', lock)
    return {k: lock[k] for k in ('role', 'labels_sha256', 'cases', 'status')}


def verified_return(folder, role):
    record = base.read(folder / role / 'labels-lock.json')
    if record['sha256'] != digest({k: v for k, v in record.items() if k != 'sha256'}) or record['role'] != role:
        raise ValueError('Label lock digest or role mismatch')
    raw = bytes.fromhex(record['saved_hex'])
    if (sha256(raw).hexdigest() != record['labels_sha256'] or (folder / role / 'labels.json').read_bytes() != raw
            or record['materialization_receipt_sha256'] != base.file_hash(folder / 'materialization-receipt.json')):
        raise ValueError('Saved label bytes or materialization link changed')
    template = base.read(folder / role / 'template.json')
    return validate_return(json.loads(raw.decode('utf-8-sig')), template)


def agreement(folder):
    folder, receipt = verify_bundle(folder)
    a, b = (verified_return(folder, role) for role in ROLES)
    if a['annotator_id'] == b['annotator_id']:
        raise ValueError('Two different independent human annotators are required')
    left, right = ({r['id']: r for r in sheet['cases']} for sheet in (a, b))
    if set(left) != set(right) or len(left) != 26:
        raise ValueError('Agreement requires exactly the same 26 opaque IDs')
    # Legacy function names an absent-answer category "abstain"; this is only a serialization alias.
    encode = {'full': 'full', 'partial': 'partial', 'missing': 'abstain', 'unsure': 'not_adjudicable'}
    result = cohen_kappa({k: encode[v['label']] for k, v in left.items()},
                         {k: encode[v['label']] for k, v in right.items()})
    decode = {v: k for k, v in encode.items()}
    result['labels'] = list(encode)
    result['confusion'] = {decode[k]: {decode[j]: n for j, n in row.items()} for k, row in result['confusion'].items()}
    req_disagreements = []
    for key in sorted(left):
        first = {r['requirement_id']: r['status'] for r in left[key]['requirements']}
        second = {r['requirement_id']: r['status'] for r in right[key]['requirements']}
        if set(first) != set(second):
            raise ValueError('Requirement rosters differ')
        req_disagreements.extend({'id': key, 'requirement_id': rid} for rid in first if first[rid] != second[rid])
    result.update(stage='pre-adjudication', source_bundle_sha256=receipt['source_bundle_sha256'],
                  requirement_pairs=52, requirement_disagreements=req_disagreements,
                  independence='Declared by two humans, not established by software',
                  label_aliases={'missing': 'legacy abstain', 'unsure': 'legacy not_adjudicable'},
                  lock_hashes={role: base.file_hash(folder / role / 'labels-lock.json') for role in ROLES})
    base.write_new(folder / 'pre-adjudication-agreement.json', result)
    return {k: result[k] for k in ('paired_items', 'observed_agreement', 'expected_agreement', 'kappa', 'undefined_reason', 'stage')}


def timer(folder, role, action, *, prior_unlogged_hours=None, now=None):
    folder, _ = verify_bundle(folder)
    if role not in ROLES or action not in {'start', 'pause', 'status'}:
        raise ValueError('Invalid timer action/role')
    now = now or datetime.now(timezone.utc)
    path = folder / role / 'time.json'
    if path.exists():
        state = base.read(path)
        if prior_unlogged_hours is not None:
            raise ValueError('Prior time is already fixed; do not overwrite it')
    else:
        confirmed = 0.0
        if role == 'author':
            previous = base.read(SELECTION / 'frozen-session/confirmation-time.json')
            if previous['active']:
                raise ValueError('Pause the confirmation timer first')
            confirmed = sum(i['seconds'] for i in previous['completed'])
            dev_timer = SELECTION / 'development-labeling/labeling-time.json'
            if dev_timer.exists():
                dev = base.read(dev_timer)
                if dev['active_since']:
                    raise ValueError('Pause development labeling first')
                confirmed += dev['completed_seconds']
        if role == 'author' and prior_unlogged_hours is None and action == 'start':
            raise ValueError('Supply --prior-unlogged-hours for untracked development labeling and other prior study work; never assume zero')
        if prior_unlogged_hours is not None and (type(prior_unlogged_hours) not in (int, float)
                or not 0 <= prior_unlogged_hours <= 1000):
            raise ValueError('Prior unlogged hours must be a finite nonnegative number')
        state = {'prior_seconds': confirmed + (prior_unlogged_hours or 0) * 3600,
                 'completed_seconds': 0.0, 'active_since': None, 'sessions': [],
                 'prior_unlogged_time_confirmed': role != 'author' or prior_unlogged_hours is not None}
    active = state['active_since']
    elapsed = (now - datetime.fromisoformat(active)).total_seconds() if active else 0
    if elapsed < 0:
        raise ValueError('Clock moved backwards')
    total = state['prior_seconds'] + state['completed_seconds'] + elapsed
    if action == 'start':
        if active or total >= 9 * 3600:
            raise ValueError('Timer already active or cumulative nine-hour cap reached')
        state['active_since'] = now.isoformat()
    elif action == 'pause':
        if not active:
            raise ValueError('No active interval')
        state['sessions'].append({'start': active, 'end': now.isoformat(), 'seconds': elapsed})
        state['completed_seconds'] += elapsed
        state['active_since'] = None
    if action != 'status':
        base.update(path, state)
    return {'role': role, 'active': bool(state['active_since']), 'cumulative_hours': round(total / 3600, 4),
            'nine_hour_cap_reached': total >= 9 * 3600,
            'prior_unlogged_time_confirmed': state['prior_unlogged_time_confirmed'],
            'note': 'Stop work at the cap; this timer reports time and blocks new starts, but cannot stop a person working.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    p = sub.add_parser('materialize');p.add_argument('--approved-materialization', action='store_true')
    for action in ('validate', 'lock'):
        p = sub.add_parser(action);p.add_argument('--role', choices=ROLES, required=True)
    sub.add_parser('agreement');sub.add_parser('requests')
    p = sub.add_parser('timer');p.add_argument('--role', choices=ROLES, required=True)
    p.add_argument('--action', dest='timer_action', choices=('start', 'pause', 'status'), required=True)
    p.add_argument('--prior-unlogged-hours', type=float)
    args = parser.parse_args()
    if args.action == 'materialize' and not args.approved_materialization:
        parser.error('Separate explicit approval is required before materializing evaluation data')
    try:
        verify_tooling()
        if args.action == 'materialize':
            pool, coordinator, allocation, selector = production_inputs()
            result = materialize_bundle(pool, coordinator, allocation, selector, OUTPUT)
        elif args.action == 'timer':
            result = timer(OUTPUT, args.role, args.timer_action, prior_unlogged_hours=args.prior_unlogged_hours)
        elif args.action == 'agreement':
            result = agreement(OUTPUT)
        elif args.action == 'lock':
            result = lock_return(OUTPUT, args.role)
        elif args.action == 'validate':
            folder, _ = verify_bundle(OUTPUT)
            validate_return(base.read(folder / args.role / 'labels.json'), base.read(folder / args.role / 'template.json'))
            result = {'valid': True, 'cases': 26, 'role': args.role}
        else:
            folder, _ = verify_bundle(OUTPUT)
            rebuilt = ordered_requests(base.read(folder / 'evaluation-packet.json'))
            if canonical(rebuilt) != (folder / 'ordered-requests.json').read_bytes():
                raise ValueError('Ordered requests differ from their original mechanical decomposition')
            result = {'requests': 26, 'requirements': 52, 'sha256': base.file_hash(folder / 'ordered-requests.json')}
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, OSError, KeyError, TypeError, AssertionError) as exc:
        parser.exit(2, f'Packet tooling stopped; preserve private records: {exc}\n')


if __name__ == '__main__':
    main()
