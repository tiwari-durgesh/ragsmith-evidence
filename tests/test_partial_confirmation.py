from datetime import datetime, timedelta, timezone
import json

import pytest

from app.research import partial_confirmation as pc
from app.research.selection import priority
from scripts.tatqa_excerpt_ingestion import digest


def inventory():
    groups, candidates = [], []
    counts = [(2, 2, 1), (2, 1, 1), (2, 1, 1), (2, 2, 0),
              (2, 2, 1), (2, 2, 1), (2, 1, 1), (2, 1, 1), (2, 1, 1), (2, 2, 0)]
    for i, row in enumerate(counts):
        uid = f"synthetic-{i}"; gid = "excerpt-group-" + digest([uid])
        groups.append({"group_id": gid, "members": [uid], "excluded": False})
        for s, n in zip(("full", "partial", "missing"), row):
            for j in range(n):
                d = f"internal-{i}-{s}-{j}"
                c = {"draft_id": d, "group_id": gid, "stratum": s,
                     "fact_ids": [d + ":1", d + ":2"], "source_status": (
                         "first_pass_partial" if s == "partial" else "source_screened_capacity")}
                if s == "partial":
                    c["review"] = {"question": f"Synthetic draft {i}.{j} <literal>?",
                                   "requirements": ["Fact A", "Fact B"], "keywords": ["synthetic keyword"],
                                   "contexts": [{"context_id": uid, "table": [["Header", "Cell"]],
                                                 "paragraphs": ["Complete synthetic prose."]}]}
                candidates.append(c)
    return {"groups": groups, "candidates": candidates}


def test_reservation_requires_joint_capacity_and_returns_only_partials():
    x = inventory(); r = pc.reserve(x["groups"], x["candidates"])
    d, e = (r["roles"][name] for name in ("development", "evaluation"))
    assert len(d["groups"]) == 4 and len(e["groups"]) == 6
    assert not set(d["groups"]) & set(e["groups"])
    assert len(d["nominations"]) == 6 and len(e["nominations"]) == 9
    assert all("-partial-" in i for i in d["nominations"] + e["nominations"])
    assert r["roles"] == pc.reserve(x["groups"][::-1], x["candidates"][::-1])["roles"]
    # Raw candidate counts still suffice; the same underlying missing fact
    # across those rows makes the joint reservation impossible.
    for c in x["candidates"]:
        if c["stratum"] == "missing":
            c["fact_ids"][0] = "synthetic-reused-absence"
    with pytest.raises(pc.GateClosed, match="No joint reservation"):
        pc.reserve(x["groups"], x["candidates"])


def test_packet_is_blind_source_ordered_and_never_written_on_failed_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(pc, "private_path", lambda p: p)
    x = inventory(); out = tmp_path / "private"
    assert pc.prepare(x, out) == 12
    frozen = json.loads((out / "coordinator-reservation.json").read_bytes())
    assert (out / "coordinator-reservation.sha256").read_text().strip() == digest(frozen)
    packet = (out / "session-1/review.html").read_text(encoding="utf-8")
    assert "development" not in packet and "evaluation" not in packet and "internal-" not in packet
    assert "&lt;literal&gt;" in packet and "Complete synthetic prose." in packet
    ids = [r.split(",")[0] for r in (out / "session-1/results.csv").read_text().splitlines()[1:]]
    ranked = sorted((c for c in x["candidates"] if c["stratum"] == "partial"), key=lambda c: (
        priority("source-screen", c["group_id"]), priority("source-screen", c["draft_id"])))
    assert [frozen["blind_ids"][i] for i in ids] == [c["draft_id"] for c in ranked[:12]]
    x["candidates"] = [c for c in x["candidates"] if c["stratum"] != "missing"]
    with pytest.raises(pc.GateClosed):
        pc.prepare(x, tmp_path / "blocked")
    assert not (tmp_path / "blocked").exists()


def test_timer_counts_active_hours_and_enforces_both_caps():
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    state, _ = pc.track({"completed": [], "active": None}, "start", 1, t)
    state, report = pc.track(state, "pause", None, t + timedelta(hours=2))
    assert report["total_hours"] == 2
    with pytest.raises(ValueError, match="cap"):
        pc.track(state, "start", 1, t + timedelta(hours=3))
    state, _ = pc.track(state, "start", 2, t + timedelta(hours=10))
    _, report = pc.track(state, "status", None, t + timedelta(hours=12))
    assert report["total_hours"] == 4 and report["stop_now"] is True
