"""Invented source-only packet/annotation fixtures. No real pool or model access."""

import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

import pytest

from scripts import v1_evaluation_packets as tool
from tests.test_v1_evaluation_wrapper import invented_packet


@pytest.fixture
def fixture(monkeypatch, tmp_path):
    monkeypatch.setattr(tool, 'ROOT', tmp_path)
    monkeypatch.setattr(tool.base, 'private_path', lambda p: Path(p).resolve())
    selection = tmp_path / 'data/evaluation/generated/partial-confirmation'
    monkeypatch.setattr(tool, 'SELECTION', selection)
    timer = selection / 'frozen-session/confirmation-time.json'
    timer.parent.mkdir(parents=True)
    timer.write_bytes(tool.canonical({'active': None, 'completed': [{'seconds': 1800}]}))
    packet, raw, expected = invented_packet()
    for c, r in zip(packet['cases'], raw, strict=True):
        c['requirements'] = [{'metric': f['metric'], 'period': '2025', 'unit': 'USD'} for f in r['requested_facts']]
        c['source_checks'] = [{'metric': f['metric'], 'period': '2025', 'time_scope': '',
                               'anchor': 'REVIEWED_ANCHOR_SECRET', 'raw_value_fragment': 'REVIEWED_VALUE_SECRET'}
                              for f in r['requested_facts']]
    dev = [{'case_id': 'invented-dev', 'group_id': 'invented-dev-group', 'fact_ids': ['invented-dev-fact']}]
    coordinator = {'seed': 1729, 'roles': {'development': {}, 'evaluation': {}}}
    allocation = {'seed': 1729, 'held_evaluation_selection_sha256': expected,
                  'development_selection_sha256': tool.digest(['invented-dev']),
                  'coordinator_freeze_sha256': tool.digest('invented-coordinator'),
                  'source_only_pool_sha256': tool.digest('invented-pool')}
    pool = {'seed': 1729, 'coordinator_freeze_sha256': allocation['coordinator_freeze_sha256'],
            'cases': [*dev, *packet['cases']], 'source_scopes': packet['source_scopes']}
    def selector(candidates, roles):
        assert candidates == pool['cases'] and roles == coordinator['roles']
        return dev, packet['cases']
    output = tmp_path / 'data/evaluation/generated/v1-evaluation-inputs'
    monkeypatch.setattr(tool, 'OUTPUT', output)
    return {'pool': pool, 'coordinator': coordinator, 'allocation': allocation, 'selector': selector,
            'output': output, 'expected_digest': expected, 'salt': 'invented-private-salt'}


def materialized(fixture):
    tool.materialize_bundle(**fixture)
    return fixture['output']


def completed(folder, role, *, label='missing', actor=None, bom=False):
    path = folder / role / 'labels.json'
    sheet = tool.base.read(path)
    sheet['annotator_id'] = actor or 'invented-' + role
    sheet['independent'] = True
    for row in sheet['cases']:
        row.update(label=label, reason='Invented independent reason', source_anchor='Excerpt 1, all rows and paragraphs')
        for n, fact in enumerate(row['requirements']):
            supported = label == 'full' or (label == 'partial' and n == 0)
            fact.update(status='supported' if supported else 'unsure' if label == 'unsure' else 'missing',
                        value='7' if supported else '', unit='USD', source_anchor='Excerpt 1, R2 C2' if supported else 'Entire excerpt',
                        absence_terms=[] if supported else ['Revenue', '2025'], full_scope_checked=not supported)
    raw = tool.canonical(sheet)
    path.write_bytes((b'\xef\xbb\xbf' if bom else b'') + raw)
    return sheet


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob('*') if p.is_file()}


def test_materialization_reproduces_invented_digest_and_all_requests(fixture):
    result = tool.materialize_bundle(**fixture)
    folder = fixture['output'];packet = tool.base.read(folder / 'evaluation-packet.json')
    requests = tool.base.read(folder / 'ordered-requests.json')
    assert result['selection_sha256'] == fixture['expected_digest']
    assert len(requests) == 26 and all(len(r['requested_facts']) == 2 for r in requests)
    assert [r['case_id'] for r in requests] == [c['case_id'] for c in packet['cases']]
    assert requests == tool.ordered_requests(packet)
    tool.verify_bundle(folder)


@pytest.mark.parametrize('fault', ['held_digest', 'development_digest', 'metadata', 'fact_reuse', 'group_cap', 'changed_record'])
def test_materialization_failures_never_create_packet(fixture, fault):
    f = fixture
    if fault == 'held_digest':f['allocation']['held_evaluation_selection_sha256'] = '0' * 64
    elif fault == 'development_digest':f['allocation']['development_selection_sha256'] = '0' * 64
    elif fault == 'metadata':f['pool']['seed'] = 33
    elif fault == 'fact_reuse':f['pool']['cases'][1]['fact_ids'] = f['pool']['cases'][2]['fact_ids']
    elif fault == 'group_cap':f['pool']['cases'][6]['group_id'] = f['pool']['cases'][1]['group_id']
    else:
        original = f['selector']
        def changed(candidates, roles):
            dev, cases = original(candidates, roles)
            rows = copy.deepcopy(cases);rows[0]['question'] = 'Altered invented question'
            return dev, rows
        f['selector'] = changed
    with pytest.raises(ValueError):tool.materialize_bundle(**f)
    assert not f['output'].exists()


def test_existing_packet_never_overwritten(fixture):
    folder = materialized(fixture);before = snapshot(folder)
    with pytest.raises(FileExistsError):tool.materialize_bundle(**fixture)
    assert snapshot(folder) == before


def test_blind_views_have_only_opaque_ids_no_labels_anchors_or_private_metadata(fixture):
    folder = materialized(fixture)
    crosswalk = tool.base.read(folder / 'coordinator/opaque-id-crosswalk.json')
    for role in tool.ROLES:
        template = tool.base.read(folder / role / 'template.json')
        html = (folder / role / 'review.html').read_text(encoding='utf-8')
        text = json.dumps(template) + html
        for original in crosswalk:
            assert original not in text
        for forbidden in ['REVIEWED_ANCHOR_SECRET', 'REVIEWED_VALUE_SECRET', 'stratum', 'fact_ids', 'group_id', 'source_checks']:
            assert forbidden not in text
        assert all(c['id'].startswith('Q-') for c in template['cases'])
        sheet = tool.base.read(folder / role / 'labels.json')
        assert all(c['label'] == '' and c['source_anchor'] == '' for c in sheet['cases'])
        assert all(f['status'] == '' and f['value'] == '' for c in sheet['cases'] for f in c['requirements'])
        assert 'source_bundle_sha256' in template
    a, b = (tool.base.read(folder / role / 'template.json') for role in tool.ROLES)
    assert a['source_bundle_sha256'] == b['source_bundle_sha256']
    assert [c['id'] for c in a['cases']] != [c['id'] for c in b['cases']]
    assert (folder / 'reviewer/glossary.md').read_bytes() == tool.GLOSSARY.read_bytes()


def test_html_escapes_source_and_protects_inline_json(fixture):
    fixture['pool']['source_scopes']['invented-group-0'][0]['paragraphs'] = ['</script><script>invented_attack()</script>']
    folder = materialized(fixture)
    html = (folder / 'author/review.html').read_text(encoding='utf-8')
    assert '&lt;/script&gt;' in html
    assert '</script><script>invented_attack' not in html
    assert "JSON.stringify(x,null,2)+'\\\\n'" not in html
    assert "JSON.stringify(x,null,2)+'\\n'" in html


def test_case_and_requirement_form_addresses_cannot_collide(fixture):
    from bs4 import BeautifulSoup
    folder = materialized(fixture)
    soup = BeautifulSoup((folder / 'author/review.html').read_bytes(), 'html.parser')
    for article in soup.select('article'):
        for field in ('case_label', 'case_reason', 'case_source_anchor'):
            assert len(article.select(f'[name={field}]')) == 1
        assert len(article.select('fieldset [name=source_anchor]')) == 2


def test_generated_form_javascript_collect_restore_and_json_download(fixture):
    import shutil
    import subprocess
    from bs4 import BeautifulSoup
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node is needed only for offline generated-form JavaScript verification')
    folder = materialized(fixture)
    soup = BeautifulSoup((folder / 'author/review.html').read_bytes(), 'html.parser')
    source = soup.find('script').string
    program = r'''
const vm=require('vm');let downloaded='';
const source=JSON.parse(require('fs').readFileSync(0,'utf8'));
const initial=JSON.parse(source.split('\n')[0].slice('const initial='.length,-1));
function nodeFor(values,dataset,children=[]){return {dataset,values,querySelector(s){let name=s.match(/name=([^\]]+)/)[1];return values[name];},querySelectorAll(){return children;}};}
const articles=initial.cases.map(c=>nodeFor({case_label:{value:'full'},case_reason:{value:'Invented reason'},case_source_anchor:{value:'CASE-ADDRESS'}},
{id:c.id},c.requirements.map((r,i)=>nodeFor({status:{value:'supported'},value:{value:'7'},unit:{value:'USD'},source_anchor:{value:'FACT-'+i},absence_terms:{value:''},full_scope_checked:{checked:false}},{requirement:r.requirement_id}))));
const header={annotator:{value:'invented-actor'},independent:{checked:true}};
const box={document:{querySelector:s=>header[s.slice(1)],querySelectorAll:()=>articles,addEventListener(){},createElement:()=>({click(){}})},
localStorage:{getItem:()=>null,setItem(){}},Blob:class{constructor(parts){downloaded=parts.join('');}},URL:{createObjectURL:()=>'',revokeObjectURL(){}},setTimeout:f=>f()};
vm.runInNewContext(source,box);let rows=box.collect();
if(rows.cases.length!==26||rows.cases[0].source_anchor!=='CASE-ADDRESS'||rows.cases[0].requirements[0].source_anchor!=='FACT-0')throw Error('collect crossed fields');
rows.cases[0].source_anchor='RESTORED-CASE';box.restore(rows);box.save();let saved=JSON.parse(downloaded);
if(saved.cases[0].source_anchor!=='RESTORED-CASE'||saved.cases[0].requirements[0].source_anchor!=='FACT-0'||!downloaded.endsWith('\n'))throw Error('restore/save failed');
console.log('offline invented-form JavaScript passed');
'''
    result = subprocess.run([node, '-e', program], input=json.dumps(source), text=True, capture_output=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert 'passed' in result.stdout


def test_builder_keeps_exact_dates_quarters_and_string_requirement_mapping(fixture):
    pool = fixture['pool'];rows = pool['cases'][1:]
    rows[0]['requirements'][0]['period'] = '2025-12-31'
    rows[0]['requirements'][1]['period'] = 'fiscal Q2 2025'
    rows[1]['requirements'][0] = 'Invented authored metric wording'
    rows[1]['source_checks'][0].update(metric='Revenue', time_scope='fiscal', period='2025')
    folder = materialized(fixture)
    requests = tool.base.read(folder / 'ordered-requests.json')
    assert [r['period'] for r in requests[0]['requested_facts']] == ['2025-12-31', 'fiscal Q2 2025']
    assert requests[1]['requested_facts'][0]['period'] == 'fiscal 2025'


def test_ambiguous_decomposition_stops_instead_of_guessing(fixture):
    fixture['pool']['cases'][1]['requirements'][0]['period'] = '2024 or 2025'
    with pytest.raises(ValueError):tool.materialize_bundle(**fixture)
    assert not fixture['output'].exists()


@pytest.mark.parametrize('fault', ['blank', 'null', 'extra', 'duplicate', 'reorder', 'absent_scan', 'contradictory_label', 'no_independence', 'value_missing', 'no_unit'])
def test_label_validator_rejects_invalid_returns(fixture, fault):
    folder = materialized(fixture);sheet = completed(folder, 'author')
    if fault == 'blank':sheet['cases'][0]['reason'] = ''
    elif fault == 'null':sheet['cases'][0]['requirements'][0]['unit'] = None
    elif fault == 'extra':sheet['cases'][0]['assigned_stratum'] = 'missing'
    elif fault == 'duplicate':sheet['cases'][0] = sheet['cases'][1]
    elif fault == 'reorder':sheet['cases'].reverse()
    elif fault == 'absent_scan':sheet['cases'][0]['requirements'][0]['full_scope_checked'] = False
    elif fault == 'contradictory_label':sheet['cases'][0]['label'] = 'full'
    elif fault == 'no_independence':sheet['independent'] = False
    else:
        sheet = completed(folder, 'author', label='full')
        sheet['cases'][0]['requirements'][0]['value' if fault == 'value_missing' else 'unit'] = ''
    with pytest.raises((ValueError, TypeError)):
        tool.validate_return(sheet, tool.base.read(folder / 'author/template.json'))


@pytest.mark.parametrize('label', ['full', 'partial', 'missing', 'unsure'])
def test_lock_preserves_valid_original_return_and_never_overwrites(fixture, label):
    folder = materialized(fixture);completed(folder, 'author', label=label, bom=True)
    before = (folder / 'author/labels.json').read_bytes()
    tool.lock_return(folder, 'author')
    lock = tool.base.read(folder / 'author/labels-lock.json')
    assert bytes.fromhex(lock['saved_hex']) == before and before.startswith(b'\xef\xbb\xbf')
    assert tool.verified_return(folder, 'author')['cases'][0]['label'] == label
    with pytest.raises(FileExistsError):tool.lock_return(folder, 'author')
    assert (folder / 'author/labels.json').read_bytes() == before


def test_active_timer_blocks_lock(fixture):
    folder = materialized(fixture);completed(folder, 'author')
    tool.base.write_new(folder / 'author/time.json', {'active_since': '2025-01-01T00:00:00+00:00'})
    with pytest.raises(ValueError, match='Pause'):tool.lock_return(folder, 'author')


def test_template_tampering_and_post_lock_edit_are_refused(fixture):
    folder = materialized(fixture);completed(folder, 'author')
    tool.lock_return(folder, 'author')
    path = folder / 'author/labels.json';path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError, match='Saved label'):tool.verified_return(folder, 'author')
    (folder / 'reviewer/template.json').write_bytes(b'{}')
    with pytest.raises(ValueError, match='Read-only'):tool.verify_bundle(folder)


def test_agreement_pairs_opaque_ids_despite_different_presentation_order(fixture):
    folder = materialized(fixture)
    for role in tool.ROLES:
        completed(folder, role);tool.lock_return(folder, role)
    original_locks = {role:(folder / role / 'labels-lock.json').read_bytes() for role in tool.ROLES}
    summary = tool.agreement(folder)
    assert summary['paired_items'] == 26 and summary['observed_agreement'] == 1
    assert summary['kappa'] is None and summary['undefined_reason'] == 'expected agreement is one'
    record = tool.base.read(folder / 'pre-adjudication-agreement.json')
    assert record['requirement_pairs'] == 52 and record['requirement_disagreements'] == []
    assert record['labels'] == ['full', 'partial', 'missing', 'unsure']
    assert all((folder / role / 'labels-lock.json').read_bytes() == data for role, data in original_locks.items())
    with pytest.raises(FileExistsError):tool.agreement(folder)


def test_disagreements_are_retained_and_same_annotator_rejected(fixture):
    folder = materialized(fixture)
    completed(folder, 'author', label='full');completed(folder, 'reviewer', label='unsure')
    for role in tool.ROLES:tool.lock_return(folder, role)
    summary = tool.agreement(folder)
    assert summary['observed_agreement'] == 0 and summary['kappa'] == 0
    record = tool.base.read(folder / 'pre-adjudication-agreement.json')
    assert len(record['disagreement_ids']) == 26 and len(record['requirement_disagreements']) == 52


def test_same_annotator_cannot_supply_both_returns(fixture):
    folder = materialized(fixture)
    for role in tool.ROLES:
        completed(folder, role, actor='same-invented-person');tool.lock_return(folder, role)
    with pytest.raises(ValueError, match='different'):tool.agreement(folder)


def test_agreement_cannot_run_before_both_locks(fixture):
    folder = materialized(fixture);completed(folder, 'author');tool.lock_return(folder, 'author')
    with pytest.raises(FileNotFoundError):tool.agreement(folder)


def test_timer_requires_missing_prior_hours_and_status_is_read_only(fixture):
    folder = materialized(fixture);before = snapshot(folder)
    status = tool.timer(folder, 'author', 'status')
    assert not status['prior_unlogged_time_confirmed'] and status['cumulative_hours'] == .5
    assert snapshot(folder) == before
    with pytest.raises(ValueError, match='prior-unlogged-hours'):tool.timer(folder, 'author', 'start')


def test_timer_tracks_sessions_cumulative_cap_and_prior_baseline(fixture):
    folder = materialized(fixture);start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    tool.timer(folder, 'author', 'start', prior_unlogged_hours=7.5, now=start)
    status = tool.timer(folder, 'author', 'pause', now=start + timedelta(hours=1))
    assert status['cumulative_hours'] == 9 and status['nine_hour_cap_reached']
    with pytest.raises(ValueError, match='cap'):tool.timer(folder, 'author', 'start', now=start + timedelta(hours=2))
    with pytest.raises(ValueError, match='already fixed'):tool.timer(folder, 'author', 'start', prior_unlogged_hours=0)
    assert len(tool.base.read(folder / 'author/time.json')['sessions']) == 1


@pytest.mark.parametrize('hours', [-1, float('nan'), float('inf')])
def test_invalid_prior_time_refused(fixture, hours):
    folder = materialized(fixture)
    with pytest.raises(ValueError):tool.timer(folder, 'author', 'start', prior_unlogged_hours=hours)


def test_reviewer_timer_can_start_before_training(fixture):
    folder = materialized(fixture)
    assert tool.timer(folder, 'reviewer', 'start')['active']
    assert tool.timer(folder, 'reviewer', 'pause')['cumulative_hours'] >= 0


def test_cli_materialization_without_approval_reads_no_private_inputs(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['v1_evaluation_packets', 'materialize'])
    monkeypatch.setattr(tool, 'production_inputs', lambda: pytest.fail('Loaded held pool without approval'))
    monkeypatch.setattr(tool, 'verify_tooling', lambda: pytest.fail('Should refuse before work'))
    with pytest.raises(SystemExit) as result:tool.main()
    assert result.value.code == 2
