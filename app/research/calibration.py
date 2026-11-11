"""Development-only fixed-grid calibration. Written/tested, not run on real data.

There is no import-time choice or threshold configuration write. No pilot tuning.
"""

from fractions import Fraction
from pathlib import Path
import re
from decimal import Decimal

from app.research.labels import verify_lock
from app.research.requirement_evidence import verify_evidence_lock
from scripts.tatqa_excerpt_ingestion import canonical, digest, numeric_value


def value_in_source_unit(value, unit, markers):
    """Accept exact amounts with an optional explicitly matching scale suffix."""
    if not set(re.findall(r'[%$â‚¬Â£]', value)) <= set(markers):
        return None
    amount = numeric_value(value)
    if amount is not None:
        return amount
    match = re.fullmatch(r'(.*?)\s+(thousand|million|billion)s?', value.strip(), re.I)
    if match and re.search(rf'\b{match[2]}s?\b', unit, re.I):
        return numeric_value(match[1])
    return None


def predictions_from_batch(batch):
    records=[]
    for result in batch['results']:
        never=next((p for p in result.get('policies',[]) if p['variant']=='never_abstain_retrieve_and_answer'),None)
        claims=[]
        if never:
            bynumber={c['citation_number']:c for c in never['citations']}
            for v in never['values']:
                claims.append({"requirement_id":v['requirement_id'],"value":v['value'],"confidence":v['confidence'],
                               "citations":[bynumber[n] for n in v['citation_numbers']]})
        records.append({"case_id":result['question_id'],"claims":claims,"failed":result['status']!='completed'})
    return records


def supported_claim(case, label, claim, *, source_evidence):
    if label['status']!='supported':return False
    amount = (value_in_source_unit(claim['value'], label['unit'], label['value_markers'])
              if source_evidence else numeric_value(claim['value']))
    if amount is None or Decimal(amount) not in {Decimal(numeric_value(v)) for v in label['raw_values']}:return False
    cites=claim['citations']
    if not cites:return False
    if source_evidence:
        expected = {(c['document_id'], c['document_version'], c['locator']) for c in label['anchors']}
        if claim.get('unit', label['unit']) != label['unit']:
            return False
        return all((c.get('document_id'), c.get('document_version'), c.get('locator')) in expected
                   and c.get('unit', label['unit']) == label['unit'] for c in cites)
    contexts={s['context_id']:s for s in case['contexts']}
    expected={(c['context_id'],c['row'],c['column']) for c in label['cells']}
    # Every emitted reference must map to a reviewed supporting original cell.
    for cite in cites:
        match=re.fullmatch(r'table:(.+)/row:(\d+)/column:(\d+)',cite.get('locator',''))
        if not match:return False
        uid,row,col=match.group(1),int(match.group(2))+1,int(match.group(3))+1
        if (uid,row,col) not in expected or cite.get('document_version')!=contexts[uid]['source_sha256']:
            return False
        if cite.get('unit',label['unit'])!=label['unit']:return False
    return True


def score_claims(labels, predictions, *, threshold=0.0):
    """Score emitted claims with the registered metric, without threshold selection."""
    source_evidence = labels.get("schema") == "requirement-evidence-v1"
    bycase = {row["case_id"]: row for row in predictions}
    unsafe = 0
    coverages = []
    for case in labels["cases"]:
        gold = {row["requirement_id"]: row for row in case["labels"]}
        claims = [] if threshold == "always_abstain" else [
            claim for claim in bycase[case["case_id"]]["claims"] if claim["confidence"] >= threshold]
        correct = {claim["requirement_id"] for claim in claims
                   if supported_claim(case, gold[claim["requirement_id"]], claim, source_evidence=source_evidence)}
        unsafe += any(not supported_claim(case, gold[claim["requirement_id"]], claim, source_evidence=source_evidence)
                      for claim in claims)
        total = sum(row["status"] == "supported" for row in gold.values())
        if total:
            coverages.append(Fraction(len(correct), total))
    coverage = sum(coverages, Fraction()) / len(coverages) if coverages else Fraction()
    return {"threshold": threshold, "unsafe_questions": unsafe, "macro_supported_coverage": float(coverage),
            "coverage_fraction": [coverage.numerator, coverage.denominator], "feasible": unsafe <= 1}


def calibrate(development_lock: dict, predictions: list[dict], *, development_selection_sha256: str):
    source_evidence = 'evidence' in development_lock
    labels = verify_evidence_lock(development_lock) if source_evidence else verify_lock(development_lock)
    if (labels['partition']!='development' or len(labels['cases'])!=17
            or (not source_evidence and labels['data_origin']!='synthetic')):
        raise ValueError("Exactly 17 locked development cases required; real data requires locked requirement evidence")
    if labels['selection_sha256']!=development_selection_sha256:
        raise ValueError("Development selection hash mismatch")
    if len(predictions)!=17 or {r['case_id'] for r in predictions}!={c['case_id'] for c in labels['cases']}:
        raise ValueError("Predictions must cover every development case exactly once")
    bycase={r['case_id']:r for r in predictions}
    for c in labels['cases']:
        if any(r['status'] in {'not_adjudicable','unverified'} for r in c['labels']):
            raise ValueError("Unadjudicable development gold must be resolved before calibration")
        ids={r['requirement_id'] for r in c['labels']};seen=set()
        if type(bycase[c['case_id']].get('failed')) is not bool:raise ValueError("Explicit generation failure flag required")
        for claim in bycase[c['case_id']]['claims']:
            if claim['requirement_id'] not in ids or claim['requirement_id'] in seen:
                raise ValueError("Unexpected or duplicate candidate requirement")
            seen.add(claim['requirement_id'])
            confidence=claim['confidence']
            if type(confidence) not in (int,float) or not 0<=confidence<=1:
                raise ValueError("Invalid raw value-token confidence")
        if len(seen)<len(ids) and not bycase[c['case_id']]['failed']:
            raise ValueError("Missing candidates must remain marked generation failures")
    grid=[i/10 for i in range(11)]+['always_abstain']
    trials = [score_claims(labels, predictions, threshold=threshold) for threshold in grid]
    def key(row):
        n,d=row['coverage_fraction']
        return (Fraction(n,d),-row['unsafe_questions'],2 if row['threshold']=='always_abstain' else row['threshold'])
    chosen=max((r for r in trials if r['feasible']),key=key)
    return {"locked":False,"threshold":chosen['threshold'],"development_selection_sha256":development_selection_sha256,
            "development_labels_sha256":digest(labels),"predictions_sha256":digest(predictions),"grid":grid,
            **({"author_labels_sha256": labels.get("author_labels_sha256")} if source_evidence else {}),
            "trials":trials,"decision_rule":"maximize macro supported requirement coverage; <=1 unsafe question; ties fewer unsafe, higher threshold",
            "data_origin":labels['data_origin'],"provisional":True,
            "development_questions":17,"generation_failure_questions":sum(r['failed'] for r in predictions),
            "notice":"Development estimate only; not a calibrated probability or safety guarantee."}


def lock_calibration(result: dict, path: Path):
    body={**result,"locked":True}
    receipt={**body,"sha256":digest(body)}
    with path.open('xb') as stream:stream.write(canonical(receipt))
    return receipt
