"""Prepare and lock the blind development labeling form."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
from pathlib import Path

from app.research.partial_confirmation import ROOT, canonical, digest, private_path, read, write_new


BASE = ROOT / "data/evaluation/generated/partial-confirmation"
RELEASE = BASE / "selection-stage/development/cases.json"
FOLDER = BASE / "development-labeling"
PACKET_HASH = "d3635294cd37dfd4f8fd5240a8182d6514d454554a43c9a9426bdcbf427cfc2f"
SELECTION_HASH = "c21917f8e7ccbd48ef7c2d4f5a4828494cbae46e275649e11786f8b1580c271b"
LABELS = ("full", "partial", "missing")
STYLE = ("<style>body{font:16px/1.5 system-ui;max-width:74rem;margin:2em auto;padding:1em}"
         "table{border-collapse:collapse}th,td{padding:.35em;border:1px solid #999}"
         "article{border-top:1px solid;margin-top:2em}input{width:95%}textarea{width:95%}"
         "p{white-space:pre-wrap}code{overflow-wrap:anywhere}tbody th{max-width:20rem}"
         "textarea{min-width:9rem;min-height:4em}button{margin:.5em}</style>")


def page(title, body):
    return (f"<!doctype html><html lang='en'><meta charset='utf-8'><title>{title}</title>"
            f"{STYLE}<h1>{title}</h1>{body}</html>").encode("utf-8")


def selection():
    raw = private_path(RELEASE).read_bytes()
    if sha256(raw).hexdigest() != PACKET_HASH:
        raise ValueError("Development selection file hash mismatch")
    packet = json.loads(raw)
    ids = [case["case_id"] for case in packet["cases"]]
    if len(ids) != 17 or len(set(ids)) != 17 or digest(ids) != SELECTION_HASH:
        raise ValueError("Development selection roster mismatch")
    return packet, ids


def review_page(packet):
    articles = []
    for i, case in enumerate(packet["cases"], 1):
        if len(case["requirements"]) != 2:
            raise ValueError("Expected two requirements per development case")
        body = [f"<article><h2>Case {i}</h2><p><code>{escape(case['case_id'])}</code></p><ol>"]
        for req in case["requirements"]:
            display = req if isinstance(req, str) else "; ".join(req[k] for k in ("metric", "entity", "period", "unit"))
            body.append(f"<li>{escape(display)}</li>")
        body.append("</ol>")
        for n, ctx in enumerate(packet["source_scopes"][case["group_id"]], 1):
            cols = max(map(len, ctx["table"]), default=0)
            body.append(f"<h3>Excerpt {n}</h3><table><tr><th>Row</th>" +
                        "".join(f"<th>C{k}</th>" for k in range(1, cols + 1)) + "</tr>")
            for k, row in enumerate(ctx["table"], 1):
                body.append(f"<tr><th>R{k}</th>" + "".join(f"<td>{escape(c)}</td>" for c in row) + "</tr>")
            body.append("</table>")
            for k, p in enumerate(ctx["paragraphs"], 1):
                body.append(f"<p><b>P{k}</b> {escape(p)}</p>")
        body.append("</article>")
        articles.extend(body)
    return page("Development source packet", "".join(articles))


FORM_SCRIPT = """
<script>
const rows = [...document.querySelectorAll('tbody tr')];
const fields = ['label', 'reason', 'source_anchor'];
document.querySelector('#save').onclick = () => {
  const data = rows.map(row => ({case_id: row.dataset.id, ...Object.fromEntries(
    fields.map(field => [field, row.querySelector(`[name=${field}]`).value]))}));
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2) + '\\n'], {type: 'application/json'}));
  link.download = 'labels.json';
  link.click();
};
document.querySelector('#load').onchange = async event => {
  const note = document.querySelector('#message');
  try {
    const data = JSON.parse(await event.target.files[0].text());
    if (!Array.isArray(data) || data.length !== rows.length || data.some((item, i) =>
        item.case_id !== rows[i].dataset.id || !['', 'full', 'partial', 'missing'].includes(item.label) ||
        fields.some(field => typeof item[field] !== 'string'))) throw Error('Roster or format mismatch');
    rows.forEach((row, i) => fields.forEach(field => row.querySelector(`[name=${field}]`).value = data[i][field]));
    note.textContent = 'Saved draft loaded.';
  } catch (error) { note.textContent = 'Could not load saved labels. ' + error.message; }
};
</script>
"""


def form_page(ids):
    intro = ("<p>Provisional, single-annotator. Label both supported as <b>full</b>, one supported and one "
             "verified absent as <b>partial</b>, and both verified absent as <b>missing</b>. For absence, "
             "record search terms and the full table and narrative scope checked for each missing fact. "
             "For supported facts, record your own locators, such as Excerpt 1 R3C2 or P2. For a missing "
             "fact, record the scope checked in the anchor field. Leave ambiguous cases blank and report "
             "them before locking. Save before closing. You can reload a draft later.</p>"
             "<p><button id='save'>Download labels.json</button> <label>Load a draft "
             "<input id='load' type='file' accept='.json' style='width:auto'></label> <span id='message'></span></p>"
             "<table><thead><tr><th>Case ID</th><th>My label</th><th>Reason</th><th>Source anchor</th></tr></thead><tbody>")
    rows = []
    for i, case_id in enumerate(ids, 1):
        ident = escape(case_id)
        options = "".join(f"<option>{label}</option>" for label in LABELS)
        rows.append(f"<tr data-id='{ident}'><th>{i}. <code>{ident}</code></th>"
                    f"<td><select name='label' aria-label='Case {i} label'><option value=''></option>{options}</select></td>"
                    f"<td><textarea name='reason' aria-label='Case {i} reason'></textarea></td>"
                    f"<td><textarea name='source_anchor' aria-label='Case {i} source anchor'></textarea></td></tr>")
    return page("Development labeling sheet", intro + "".join(rows) + "</tbody></table>" + FORM_SCRIPT)


def prepare(folder):
    packet, ids = selection()
    review, form = review_page(packet), form_page(ids)
    folder.mkdir(exist_ok=False)
    write_new(folder / "review.html", review)
    write_new(folder / "labeling-sheet.html", form)
    write_new(folder / "blind-roster.json", canonical({"case_ids": ids, "selection_sha256": digest(ids),
                                                       "review_sha256": sha256(review).hexdigest()}))


def validate(raw, ids):
    rows = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(rows, list) or len(rows) != len(ids):
        raise ValueError("Expected one label for each of the 17 cases")
    for i, (row, case_id) in enumerate(zip(rows, ids, strict=True), 1):
        if not isinstance(row, dict) or set(row) != {"case_id", "label", "reason", "source_anchor"}:
            raise ValueError(f"Case {i} has unexpected fields")
        if row["case_id"] != case_id or row["label"] not in LABELS:
            raise ValueError(f"Case {i} has a mismatched ID or incomplete label")
        if any(not isinstance(row[field], str) or not row[field].strip() for field in ("reason", "source_anchor")):
            raise ValueError(f"Case {i} needs a reason and a source locator or checked scope")
    return rows


def time_state(folder, action):
    now = datetime.now(timezone.utc)
    confirm = read(BASE / "frozen-session/confirmation-time.json")
    if confirm["active"]:
        raise ValueError("Pause the confirmation timer before logging labeling")
    prior = sum(i["seconds"] for i in confirm["completed"])
    path = folder / "labeling-time.json"
    state = read(path) if path.exists() else {"completed_seconds": 0.0, "active_since": None}
    active = state["active_since"]
    current = (now - datetime.fromisoformat(active)).total_seconds() if active else 0.0
    if current < 0:
        raise ValueError("Clock moved backwards")
    completed = state["completed_seconds"]
    if action == "start":
        if active or (folder / "labels-lock.json").exists() or prior + completed >= 9 * 3600:
            raise ValueError("Labeling already active, locked, or at the nine-hour cap")
        state["active_since"] = now.isoformat()
    elif action == "pause":
        if not active:
            raise ValueError("No active development labeling interval")
        state = {"completed_seconds": completed + current, "active_since": None}
    if action != "status":
        temp = path.with_suffix(".tmp")
        write_new(temp, canonical(state))
        temp.replace(path)
    return {"active": bool(state["active_since"]), "labeling_hours": round((completed + current) / 3600, 4),
            "tracked_study_hours": round((prior + completed + current) / 3600, 4),
            "nine_hour_cap_reached": prior + completed + current >= 9 * 3600}


def lock(folder, roster):
    timing = time_state(folder, "status")
    if timing["active"]:
        raise ValueError("Pause the labeling timer before locking")
    raw = private_path(folder / "labels.json").read_bytes()
    validate(raw, roster["case_ids"])
    receipt = {"labels_sha256": sha256(raw).hexdigest(), "selection_sha256": roster["selection_sha256"],
               "roster_sha256": digest(roster), "status": "provisional, single-annotator", "cases": 17}
    # Embed the original bytes as UTF-8 so the snapshot and hash are written together.
    write_new(folder / "labels-lock.json", canonical({"receipt": receipt, "saved_utf8": raw.decode("utf-8")}))
    return receipt


def compare(folder, roster):
    envelope = read(folder / "labels-lock.json")
    receipt = envelope["receipt"]
    raw = envelope["saved_utf8"].encode("utf-8")
    if (sha256(raw).hexdigest() != receipt["labels_sha256"] or digest(roster) != receipt["roster_sha256"]
            or roster["selection_sha256"] != receipt["selection_sha256"]):
        raise ValueError("Locked label snapshot or roster does not match its receipt")
    rows = validate(raw, roster["case_ids"])
    packet, ids = selection()
    if ids != roster["case_ids"]:
        raise ValueError("Locked roster differs from the frozen selection")
    agree = sum(row["label"] == case["stratum"] for row, case in zip(rows, packet["cases"], strict=True))
    return {"compared": len(rows), "agree": agree, "disagree": len(rows) - agree}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "start", "pause", "status", "lock", "compare"))
    action = parser.parse_args().action
    try:
        folder = private_path(FOLDER)
        if action == "prepare":
            prepare(folder)
            result = {"cases": 17}
        elif action in ("start", "pause", "status"):
            if not (folder / "blind-roster.json").is_file():
                raise ValueError("Prepare the blind labeling packet first")
            result = time_state(folder, action)
        else:
            roster = read(folder / "blind-roster.json")
            if (roster["selection_sha256"] != SELECTION_HASH or digest(roster["case_ids"]) != SELECTION_HASH
                    or sha256((folder / "review.html").read_bytes()).hexdigest() != roster["review_sha256"]):
                raise ValueError("Blind packet or roster hash mismatch")
            result = lock(folder, roster) if action == "lock" else compare(folder, roster)
        print(json.dumps(result))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(2, f"Development labeling stopped: {exc}\n")


if __name__ == "__main__":
    main()
