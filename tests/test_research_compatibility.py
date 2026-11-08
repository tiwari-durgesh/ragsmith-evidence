"""Synthetic coverage for precise periods and source-bound calibration citations."""

from copy import deepcopy

import pytest

from app.evaluation_runner import Candidate, verify_candidates
from app.research.calibration import calibrate
from app.research.corpus_runner import Excerpt, StudyRequest, build_corpus, prepare_corpus
from app.research.periods import StudyFact
from app.research.requirement_evidence import identity, source_context, source_markers
from scripts.tatqa_excerpt_ingestion import digest


def request(case_id):
    return StudyRequest(case_id=case_id, question="Give the two reported balances.", group_id="invented",
                        context_ids=["fiction"], requested_facts=[
                            StudyFact(requirement_id="quarter", metric="Cash", period="fiscal 2025 Q2"),
                            StudyFact(requirement_id="date", metric="Cash", period="2025-09-30")])


def test_precise_periods_reach_retrieval_and_prompt_without_annual_verification(tmp_path):
    source = Excerpt(context_id="fiction", group_id="invented", table=[["Metric", "2025"], ["Cash", "8"]],
                     paragraphs=["Fiscal 2025 Q2 Cash was 7.", "Cash on 2025-09-30 was 11."])
    corpus = build_corpus([source], tmp_path / "index")

    class CounterOnly:
        def count(self, prompt):
            return len(prompt.split())

    prepared = prepare_corpus(corpus, request("demo"), CounterOnly())
    assert '"period":"fiscal 2025 Q2"' in prepared.packed.prompt
    assert '"period":"2025-09-30"' in prepared.packed.prompt
    assert {item.locator for item in prepared.packed.evidence} >= {"paragraph:0", "paragraph:1"}
    annual = next(item for item in prepared.packed.evidence if item.kind == "table_row")
    candidates = [Candidate(requirement_id=r.requirement_id, value="8", citations=[annual.evidence_id], confidence=.9)
                  for r in prepared.request.requirements]
    policy, _ = verify_candidates(prepared.request, list(prepared.packed.evidence), candidates)
    assert policy["decision"] == "abstain"
    assert all(gap["status"] == "unverified" for gap in policy["gaps"])
    with pytest.raises(ValueError):
        StudyFact(requirement_id="bad", metric="Cash", period="2025-02-29")


def test_prose_gold_requires_exact_locator_version_and_scale():
    context = source_context("invented", {"context_id": "fiction", "table": [["Metric", "Value"]],
                                          "paragraphs": ["The fiscal Q2 balance was $7 million.", "Cash was stable."]})
    doc, version = identity(context)
    cite = {"document_id": doc, "document_version": version, "locator": "paragraph:0"}
    gold = {"requirement_id": "quarter", "status": "supported", "raw_values": ["$7"], "unit": "USD millions",
            "value_markers": source_markers("$7", "USD millions"),
            "anchors": [{"context_id": "fiction", "source_quote": "$7 million", **cite}]}
    absent = {"requirement_id": "date", "status": "missing", "raw_values": [], "anchors": [], "unit": "USD millions",
              "absence_scan": {"terms": ["Cash", "2025-09-30"], "all_rows_and_paragraphs": True,
                               "source_versions": {"fiction": version}}}
    ids = [f"invented-{i}" for i in range(17)]
    cases = [{"case_id": i, "request": request(i).model_dump(), "contexts": [context], "author_label": "partial",
              "labels": [gold, absent]} for i in ids]
    selected = digest(ids)
    evidence = {"schema": "requirement-evidence-v1", "partition": "development", "data_origin": "synthetic",
                "selection_sha256": selected, "cases": cases}
    lock = {"evidence": evidence, "sha256": digest(evidence)}
    predictions = [{"case_id": i, "failed": True, "claims": [{"requirement_id": "quarter", "value": "$7 million",
                    "confidence": .8, "citations": [dict(cite)]}]} for i in ids]
    for idx, (field, bad) in enumerate((("locator", "paragraph:1"), ("document_version", "old"), ("document_id", "other"))):
        predictions[idx]["claims"][0]["citations"][0][field] = bad
    predictions[3]["claims"][0]["value"] = "$7 billion"
    result = calibrate(lock, predictions, development_selection_sha256=selected)
    grid_row = next(trial for trial in result["trials"] if trial["threshold"] == .8)
    assert grid_row["unsafe_questions"] == 4 and grid_row["coverage_fraction"] == [13, 17]
    assert result["threshold"] == "always_abstain"
    changed = deepcopy(lock)
    changed["evidence"]["cases"][0]["author_label"] = "full"
    with pytest.raises(ValueError, match="evidence lock"):
        calibrate(changed, predictions, development_selection_sha256=selected)
