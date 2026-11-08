"""Source-only requirement evidence and integrity checks for development gold."""

from collections import Counter
from hashlib import sha256
import re

from app.research import development_labeling as labeling
from app.research.corpus_runner import Excerpt, StudyRequest
from scripts.tatqa_excerpt_ingestion import canonical, digest, numeric_value


def locator_content(context, locator):
    cell = re.fullmatch(r"table:(.+)/row:(\d+)/column:(\d+)", locator)
    if cell and cell[1] == context["context_id"]:
        return context["table"][int(cell[2])][int(cell[3])], f"R{int(cell[2])+1}C{int(cell[3])+1}"
    paragraph = re.fullmatch(r"paragraph:(\d+)", locator)
    if paragraph:
        return context["paragraphs"][int(paragraph[1])], f"P{int(paragraph[1])+1}"
    raise ValueError("Unrecognized or out-of-scope evidence locator")


def identity(context):
    return ("excerpt-" + digest([context["context_id"], context["source_reference"]])[:24], digest(context))


def source_markers(value, unit):
    markers = set(re.findall(r"[%$€£]", value))
    for marker, pattern in (("$", r"\b(?:dollars?|USD|CAD|AUD)\b"), ("%", r"\bpercent(?:age)?\b"),
                            ("€", r"\b(?:euros?|EUR)\b"), ("£", r"\b(?:pounds?|GBP)\b")):
        if re.search(pattern, unit, re.I):
            markers.add(marker)
    return sorted(markers)


def verify_evidence_lock(envelope):
    evidence = envelope["evidence"]
    if (envelope["sha256"] != digest(evidence) or evidence["schema"] != "requirement-evidence-v1"
            or evidence["partition"] != "development" or evidence["data_origin"] not in {"new-study", "synthetic"}):
        raise ValueError("Invalid development requirement evidence lock")
    cases = evidence["cases"]
    ids = [c["case_id"] for c in cases]
    if len(ids) != len(set(ids)) or digest(ids) != evidence["selection_sha256"]:
        raise ValueError("Evidence roster differs from its selection digest")
    if evidence["data_origin"] == "new-study" and (evidence["selection_sha256"] != labeling.SELECTION_HASH
            or evidence["development_packet_sha256"] != labeling.PACKET_HASH
            or not re.fullmatch(r"[0-9a-f]{64}", evidence["author_labels_sha256"])
            or not re.fullmatch(r"[0-9a-f]{64}", evidence["author_lock_sha256"])):
        raise ValueError("Real development evidence must be bound to the frozen selection and author lock")
    for case in cases:
        request = StudyRequest.model_validate(case["request"])
        labels = case["labels"]
        contexts = {c["context_id"]: c for c in case["contexts"]}
        if (request.case_id != case["case_id"] or len(contexts) != len(case["contexts"])
                or set(contexts) != set(request.context_ids)
                or [r.requirement_id for r in request.requested_facts] != [r["requirement_id"] for r in labels]
                or len(labels) != 2):
            raise ValueError("Evidence scope or requirement roster mismatch")
        count = sum(r["status"] == "supported" for r in labels)
        if case["author_label"] != ("missing", "partial", "full")[count]:
            raise ValueError("Requirement evidence would change the author's locked label")
        for label in labels:
            if not label["unit"].strip():
                raise ValueError("Source unit is required")
            if label["status"] == "supported":
                if len(label["raw_values"]) != 1 or numeric_value(label["raw_values"][0]) is None or not label["anchors"]:
                    raise ValueError("Supported fact requires an exact value and locator")
                if label["value_markers"] != source_markers(label["raw_values"][0], label["unit"]):
                    raise ValueError("Value marker does not match its source unit")
                for anchor in label["anchors"]:
                    context = contexts[anchor["context_id"]]
                    if identity(context) != (anchor["document_id"], anchor["document_version"]):
                        raise ValueError("Evidence source version mismatch")
                    text, _ = locator_content(context, anchor["locator"])
                    quote = anchor["source_quote"]
                    if not quote or text.count(quote) != 1 or label["raw_values"][0] not in quote:
                        raise ValueError("Value is not uniquely located at its reviewed source anchor")
            elif label["status"] == "missing":
                scan = label["absence_scan"]
                if (label["raw_values"] or label["anchors"] or not scan["terms"] or not scan["all_rows_and_paragraphs"]
                        or scan["source_versions"] != {uid: identity(c)[1] for uid, c in contexts.items()}):
                    raise ValueError("Missing fact requires a separate full-scope check")
            else:
                raise ValueError("Unresolved requirement blocks calibration")
    return evidence


def source_context(group_id, ctx):
    return Excerpt(group_id=group_id, **ctx).model_dump(exclude={"group_id"})


def locate(context, source):
    """Resolve existing audit locator syntax without choosing new evidence."""
    anchor, _, quote = source.partition("|")
    uid = context["context_id"]
    cell = re.fullmatch(r"r(\d+)c(\d+)", anchor)
    if cell:
        anchor = f"table:{uid}/row:{cell[1]}/column:{cell[2]}"
    paragraph = re.fullmatch(r"p(\d+)|context:(.+)/paragraph:(\d+)", anchor)
    if paragraph:
        if paragraph[2] and paragraph[2] != uid:
            raise ValueError("Paragraph is outside the declared context")
        anchor = f"paragraph:{paragraph[1] or paragraph[3]}"
    text, display = locator_content(context, anchor)
    return anchor, text, display, quote


def supported_fact(context, source, raw, unit, author):
    locator, text, display, quote = locate(context, source)
    author_locators = {re.sub(r"\s", "", match).upper() for match in
                       re.findall(r"\bR\s*\d+\s*C\s*\d+\b|\bP\s*\d+\b", author["source_anchor"], re.I)}
    if display not in author_locators:
        raise ValueError("Audit locator differs from the author's anchor")
    number = re.match(r"\s*([£€$]?[+\-−]?[\d,.]+%?)\b", raw)
    value = raw.strip() if numeric_value(raw) is not None else (number[1] if number else "")
    # The frozen prose slot may include a unit suffix, but the numeric token stays exact.
    author_numbers = re.findall(r"(?<![\w,.])\$?[+\-−]?\d[\d,]*(?:\.\d+)?", author["reason"])
    if numeric_value(value) is None or not any(numeric_value(n) == numeric_value(value) for n in author_numbers):
        raise ValueError("Source value differs from the author's recorded value")
    quote = quote or (text if locator.startswith("table:") else raw)
    if text.count(quote) != 1 or value not in quote:
        raise ValueError("Source quote is ambiguous at the locked locator")
    document, version = identity(context)
    return {"status": "supported", "raw_values": [value], "unit": unit,
            "value_markers": source_markers(value, unit),
            "anchors": [{"context_id": context["context_id"], "document_id": document,
                         "document_version": version, "locator": locator, "source_quote": quote}]}


def assemble(packet, authors, partial_audits, partial_searches):
    """Combine locked author choices and previously verified source-only checks."""
    cases = []
    for case, author in zip(packet["cases"], authors, strict=True):
        if case["case_id"] != author["case_id"]:
            raise ValueError("Author and source evidence rosters differ")
        group = case["group_id"]
        contexts = [source_context(group, c) for c in packet["source_scopes"][group]]
        if len(contexts) != 1:
            raise ValueError("Multi-excerpt anchor requires an explicit excerpt crosswalk")
        context = contexts[0]
        labels, facts = [], []
        for n, (req, check) in enumerate(zip(case["requirements"], case["source_checks"], strict=True), 1):
            rid = f"requirement-{n}"
            if isinstance(req, str):
                audit = partial_audits[group]
                search = partial_searches[audit["audit_index"]]
                unit = audit["source_units"].split(" (")[0].rstrip(".")
                metric = check["metric"]
                period = f"{check['time_scope']} {check['period']}".strip()
                anchor, raw = check["anchor"], check["raw_value_fragment"]
                scope = audit["full_excerpt_scan"]
                expected_cells = [f"r{r}c{c}" for r, row in enumerate(context["table"]) for c in range(len(row))]
                expected_paragraphs = [f"p{i}" for i in range(len(context["paragraphs"]))]
                if scope["table_cells"] != expected_cells or scope["paragraphs"] != expected_paragraphs:
                    raise ValueError("Partial absence audit does not cover the original excerpt")
                terms, hits = list(search["literal_hit_anchors"]), search["literal_hit_anchors"]
            else:
                unit, metric, period = (req[k] for k in ("unit", "metric", "period"))
                anchor, raw = check.get("anchor"), check.get("value_as_reported")
                terms, hits = check.get("query_terms"), check.get("query_hits")
                if not anchor:
                    scope = {"scope_anchors": check["scope_anchors"], "fields_checked": check["source_fields_checked"]}
                    if (check["disposition"] != "absent" or scope["fields_checked"] !=
                            sum(map(len, context["table"])) + len(context["paragraphs"])):
                        raise ValueError("Missing fact lacks a complete independent source check")
            facts.append({"requirement_id": rid, "metric": metric, "period": period})
            if anchor:
                record = supported_fact(context, anchor, raw, unit, author)
            else:
                record = {"status": "missing", "unit": unit, "raw_values": [], "anchors": [],
                          "absence_scan": {"terms": terms, "literal_hits": hits, "audit_scope": scope,
                                           "source_versions": {c["context_id"]: identity(c)[1] for c in contexts},
                                           "all_rows_and_paragraphs": True,
                                           "author_reason": author["reason"], "author_scope_anchor": author["source_anchor"]}}
            labels.append({"requirement_id": rid, **record})
        request = StudyRequest(case_id=case["case_id"], question=case["question"], group_id=group,
                               context_ids=[c["context_id"] for c in contexts], requested_facts=facts)
        cases.append({"case_id": case["case_id"], "request": request.model_dump(exclude_none=True), "contexts": contexts,
                      "author_label": author["label"], "labels": labels})
    return cases


def main():
    packet, ids = labeling.selection()
    folder = labeling.private_path(labeling.FOLDER)
    lock_path = folder / "labels-lock.json"
    raw_lock = lock_path.read_bytes()
    lock = labeling.read(lock_path)
    raw_labels = lock["saved_utf8"].encode("utf-8")
    label_hash = sha256(raw_labels).hexdigest()
    roster = labeling.read(folder / "blind-roster.json")
    receipt = lock["receipt"]
    if (receipt["labels_sha256"] != label_hash or raw_labels != (folder / "labels.json").read_bytes()
            or receipt["selection_sha256"] != labeling.SELECTION_HASH or receipt["roster_sha256"] != digest(roster)
            or roster["case_ids"] != ids):
        raise ValueError("Author lock or saved labels changed")
    authors = labeling.validate(raw_labels, ids)
    audit_dir = labeling.BASE.parent / "partial-authoring-audit"
    audit_raw = (audit_dir / "group-audit.json").read_bytes()
    search_raw = (audit_dir / "absence-search-log.json").read_bytes()
    audit_hash, search_hash = (sha256(raw).hexdigest() for raw in (audit_raw, search_raw))
    if (audit_hash != "170b0fe2e3d2e1563d8a82afe43374bc9c393bc645c804f9bc3bceaf42651753"
            or search_hash != "182640024b7abc657c5543eca9a87041744ae27e65ba49283465f2e8b33ea699"):
        raise ValueError("Source-only partial audit changed")
    audit, search = (labeling.json.loads(raw) for raw in (audit_raw, search_raw))
    cases = assemble(packet, authors, {r["group_id"]: r for r in audit}, {r["audit_index"]: r for r in search})
    evidence = {"schema": "requirement-evidence-v1", "partition": "development", "data_origin": "new-study",
                "selection_sha256": labeling.SELECTION_HASH, "development_packet_sha256": labeling.PACKET_HASH,
                "author_labels_sha256": label_hash, "author_lock_sha256": sha256(raw_lock).hexdigest(),
                "partial_audit_sha256": audit_hash, "partial_absence_search_sha256": search_hash, "cases": cases}
    envelope = {"evidence": evidence, "sha256": digest(evidence)}
    verify_evidence_lock(envelope)
    payload = canonical(envelope)
    labeling.write_new(folder / "requirement-evidence-lock.json", payload)
    counts = Counter(r["status"] for c in cases for r in c["labels"])
    print({"cases": len(cases), "requirements": dict(counts), "evidence_file_sha256": sha256(payload).hexdigest()})


if __name__ == "__main__":
    main()
