"""Source-only reservation, blinded confirmation packets and active-time logging.

This module cannot materialize a study partition or run a system. Full/missing
rows are screened capacity evidence only; a feasibility witness for them is
never returned or persisted.
"""

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from itertools import combinations
import json
from pathlib import Path
import subprocess

from app.research.selection import SEED, priority
from scripts.tatqa_excerpt_ingestion import canonical, digest


TARGET = {
    "development": (4, {"full": 8, "partial": 6, "missing": 3}),
    "evaluation": (6, {"full": 12, "partial": 9, "missing": 5}),
}
STREAM = {"development": "development", "evaluation": "stage1"}
REPLACEMENT_RULE = {
    "pool": "confirmed pre-frozen reserves from the same role's frozen excerpt groups only",
    "priority": "first jointly feasible replacements in the frozen seed-1729 role order",
    "keep": "confirmed nominations, frozen roles, quotas, five-per-group cap and no fact reuse",
    "unsure": "not confirmed; unresolved items cannot fill a quota",
    "shortfall": "stop if no jointly feasible confirmed replacement exists; no redraw or role swap",
}
SESSION_SECONDS = 2 * 3600
TOTAL_SECONDS = 4 * 3600
ROOT = Path(__file__).resolve().parents[2]


class GateClosed(ValueError):
    """The packet must not be released."""


def audit_upper_bound(rows):
    """Optimistic bound for the frozen audit, not missing-gold certification.

    Count even pairs with two unfilled slots, relax group/partition capacity
    and ignore cross-group collisions. Keep within-group fact reuse forbidden.
    """
    def facts(draft):
        return {tuple(s[k] for k in ("entity", "metric", "time_scope", "period"))
                for s in draft["two_requirements"]}

    states = {0: 0}
    totals = Counter()
    for row in rows:
        pairs = row["all_frozen_pair_dispositions"]
        partials = [facts(x) for x in row["proposed_audit_only_drafts"]]
        unfilled = [facts(x["draft"]) for x in pairs
                    if x["source_disposition"] == "no_direct_supported_fact_in_pair"]
        totals.update(frozen_pairs=len(pairs), proposed_partials=len(partials),
                      both_unfilled=len(unfilled), full_looking=sum(
                          x["source_disposition"] == "both_source_facts_present" for x in pairs))
        local = []
        for p in range(len(partials) + 1):
            for m in range(len(unfilled) + 1):
                if any(len(set().union(*ps, *ms)) == 2 * (p + m)
                       for ps in combinations(partials, p) for ms in combinations(unfilled, m)):
                    local.append((p, m))
        new = {}
        for p, m in states.items():
            for lp, lm in local:
                new[p + lp] = max(new.get(p + lp, 0), m + lm)
        states = new
    bound = max((m for p, m in states.items() if p >= 15), default=0)
    return {**totals, "groups": len(rows), "optimistic_missing_with_15_partials": bound,
            "missing_required": 8, "joint_capacity_certified": False,
            "reservation_written": False, "review_released": False}


def reserve(groups, candidates, *, max_nodes=1_000_000):
    """Return only partial nominations and same-role reserves after a joint check.

    Candidates have stable IDs and fact IDs from the frozen source inventory.
    A capacity status is an input attestation, never inferred from empty slots.
    """
    by_group = {g["group_id"]: g for g in groups}
    members = [u for g in groups for u in g["members"]]
    if (len(by_group) != len(groups) or len(set(members)) != len(members)
            or any(not g["members"] or type(g["excluded"]) is not bool
                   or g["group_id"] != "excerpt-group-" + digest(sorted(g["members"]))
                   for g in groups)):
        raise ValueError("Invalid frozen excerpt graph")
    by_id = {}
    pool = {"partial": [], "full": [], "missing": []}
    for c in candidates:
        i, g, s, facts = (c[k] for k in ("draft_id", "group_id", "stratum", "fact_ids"))
        if (not isinstance(i, str) or not i or i in by_id or g not in by_group
                or s not in pool or not isinstance(facts, list) or len(facts) != 2
                or any(not isinstance(f, str) or not f for f in facts) or facts[0] == facts[1]):
            raise ValueError("Invalid candidate identity, group, or requested facts")
        by_id[i] = c
        expected = "first_pass_partial" if s == "partial" else "source_screened_capacity"
        if c.get("source_status") == expected and not by_group[g]["excluded"]:
            pool[s].append(c)

    if any(len(pool[s]) < sum(q[s] for _, q in TARGET.values()) for s in pool):
        raise GateClosed("Too few source-screened candidates for the combined quotas")
    group_counts = Counter(c["group_id"] for rows in pool.values() for c in rows)
    nodes = 0

    def tick():
        nonlocal nodes
        nodes += 1
        if nodes > max_nodes:
            raise GateClosed("Exact feasibility search limit reached; no reservation certified")

    def ordered(rows, role):
        return sorted(rows, key=lambda c: priority(STREAM[role], c["draft_id"]))

    def role_groups(role, exclude=()):
        size, q = TARGET[role]
        ids = sorted(set(group_counts) - set(exclude), key=lambda g: priority(STREAM[role], g))
        for gs in combinations(ids, size):
            tick()
            if sum(min(5, group_counts[g]) for g in gs) < sum(q.values()):
                continue
            if all(sum(c["group_id"] in gs for c in pool[s]) >= n for s, n in q.items()):
                yield gs

    def nominees(gs, role, used):
        q = TARGET[role][1]["partial"]
        rows = ordered([c for c in pool["partial"] if c["group_id"] in gs], role)
        for part in combinations(rows, q):
            tick()
            facts = {f for c in part for f in c["fact_ids"]}
            if (len(facts) == 2 * q and not facts & used
                    and max(Counter(c["group_id"] for c in part).values()) <= 5):
                yield part, facts

    def capacity(dg, eg, selected, used):
        counts = Counter(c["group_id"] for c in selected)
        jobs = []
        for role, gs in (("development", dg), ("evaluation", eg)):
            for s in ("full", "missing"):
                rows = [c for c in pool[s] if c["group_id"] in gs
                        and not set(c["fact_ids"]) & used]
                need = TARGET[role][1][s]
                if len(rows) < need:
                    return False
                jobs.append((rows, need))
        jobs.sort(key=lambda j: len(j[0]) - j[1])

        def fits(j, start, need):
            tick()
            if need == 0:
                return j + 1 == len(jobs) or fits(j + 1, 0, jobs[j + 1][1])
            rows, _ = jobs[j]
            for k in range(start, len(rows) - need + 1):
                row = rows[k]; g = row["group_id"]; f = set(row["fact_ids"])
                if counts[g] >= 5 or f & used:
                    continue
                counts[g] += 1; used.update(f)
                ok = fits(j, k + 1, need - 1)
                counts[g] -= 1; used.difference_update(f)
                if ok:
                    return True
            return False

        return fits(0, 0, jobs[0][1])

    for dg in role_groups("development"):
        for dp, df in nominees(dg, "development", set()):
            for eg in role_groups("evaluation", dg):
                for ep, ef in nominees(eg, "evaluation", df):
                    if not capacity(dg, eg, dp + ep, df | ef):
                        continue
                    result = {"seed": SEED, "provisional": True, "study_selection": False,
                              "source_inventory_sha256": digest([groups, candidates]),
                              "replacement_rule": REPLACEMENT_RULE, "roles": {}}
                    for role, gs, part in (("development", dg, dp), ("evaluation", eg, ep)):
                        ids = [c["draft_id"] for c in part]
                        result["roles"][role] = {"groups": list(gs), "nominations": ids, "reserves": [
                            c["draft_id"] for c in ordered(pool["partial"], role)
                            if c["group_id"] in gs and c["draft_id"] not in ids]}
                    return result
    raise GateClosed("No joint reservation satisfies the partial, full and missing capacity checks")


CHECKLIST = ("Check that the draft asks for exactly two distinct direct facts. Find one direct "
             "value and its original cell or passage; check entity, units, sign, period and version. "
             "For the other fact, search plausible terms and independently scan every table, "
             "header, note and paragraph below. An unreadable value, missing relevant reference, "
             "explicit zero or version ambiguity is not evidence of absence. Record confirm, "
             "reject or unsure and a one-line reason. Include the supporting anchor and scope checked.")


def private_path(path):
    path = path.resolve()
    allowed = ROOT / "data/evaluation/generated"
    if not path.is_relative_to(allowed) or path == allowed:
        raise ValueError("Private files must stay under data/evaluation/generated/")
    rel = path.relative_to(ROOT).as_posix()
    if (subprocess.run(["git", "check-ignore", "-q", "--", rel], cwd=ROOT).returncode != 0
            or subprocess.check_output(["git", "ls-files", "--", rel], cwd=ROOT)):
        raise ValueError("Private path is not ignored and untracked")
    return path


def write_new(path, data):
    with path.open("xb") as f:
        f.write(data)


def read(path):
    return json.loads(path.read_bytes())


def prepare(inventory, output):
    """Release only session 1, after creating the private coordinator freeze."""
    output = private_path(output)
    frozen = reserve(inventory["groups"], inventory["candidates"])
    by_id = {c["draft_id"]: c for c in inventory["candidates"]}
    members = {g["group_id"]: set(g["members"]) for g in inventory["groups"]}
    ids = {i for r in frozen["roles"].values() for key in ("nominations", "reserves") for i in r[key]}
    ordered = sorted((by_id[i] for i in ids), key=lambda c: (
        priority("source-screen", c["group_id"]), priority("source-screen", c["draft_id"])))
    if len(ordered) > 24:
        raise GateClosed("Review roster does not fit two planned 12-draft sessions")
    rendered = []
    for j, c in enumerate(ordered, 1):
        review = c["review"]
        contexts = review["contexts"]
        keywords = review["keywords"]
        if ({x["context_id"] for x in contexts} != members[c["group_id"]]
                or len(contexts) != len(members[c["group_id"]])
                or len(review["requirements"]) != 2 or not keywords
                or any(not isinstance(s, str) or not s.strip() for s in keywords)):
            raise ValueError("Review packet does not cover the frozen group and two requirements")
        ident = f"R{j:03}"
        part = [f"<article><h2>{ident}</h2><p>{escape(review['question'])}</p><ol>"]
        part += [f"<li>{escape(s)}</li>" for s in review["requirements"]]
        part += [f"</ol><p>{escape(CHECKLIST)}</p><p>Frozen search terms: "
                 + escape(", ".join(keywords)) + ". Inspect hits in context; also scan the full excerpts.</p>"]
        for n, ctx in enumerate(contexts, 1):
            part.append(f"<h3>Excerpt {n}</h3><table>")
            for k, row in enumerate(ctx["table"], 1):
                part.append(f"<tr><th>Row {k}</th>" + "".join(f"<td>{escape(s)}</td>" for s in row) + "</tr>")
            part.append("</table>")
            part += [f"<p><b>Paragraph {k}</b> {escape(s)}</p>" for k, s in enumerate(ctx["paragraphs"], 1)]
        part.append("</article>")
        rendered.append((ident, c["draft_id"], "".join(part)))
    frozen["blind_ids"] = {i: d for i, d, _ in rendered}
    output.mkdir(parents=True, exist_ok=False)
    receipt = canonical(frozen)
    write_new(output / "coordinator-reservation.json", receipt)
    write_new(output / "coordinator-reservation.sha256", (sha256(receipt).hexdigest() + "\n").encode())
    author = output / "session-1"; author.mkdir()
    first = rendered[:12]
    write_new(author / "review.html", ("<!doctype html><html lang='en'><meta charset='utf-8'>"
        "<title>Private partial confirmation</title><style>body{font:16px/1.5 system-ui;max-width:"
        "64rem;margin:2em auto;padding:1em}article{border-top:1px solid}td,th{padding:.35em;"
        "border:1px solid #aaa}table{border-collapse:collapse}p{white-space:pre-wrap}</style>"
        "<h1>Private partial confirmation — session 1</h1><p>Plan about ten minutes per draft, "
        "stop at two active hours, and leave unfinished rows blank. Use results.csv.</p>" +
        "".join(body for _, _, body in first) + "</html>").encode())
    with (author / "results.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.writer(f); writer.writerow(["draft_id", "decision", "reason", "source_anchor"])
        writer.writerows((i, "", "", "") for i, _, _ in first)
    return len(first)


def track(state, action, session, now):
    """Transition the active-time log; pauses do not count toward either cap."""
    state = json.loads(json.dumps(state))
    now = now.astimezone(timezone.utc)
    active = state.get("active")
    totals = Counter({1: 0.0, 2: 0.0})
    for item in state["completed"]:
        totals[item["session"]] += item["seconds"]
    if active:
        delta = (now - datetime.fromisoformat(active["start"])).total_seconds()
        if delta < 0:
            raise ValueError("Clock moved backwards; no time state written")
        totals[active["session"]] += delta
    if action == "start":
        if active or session not in (1, 2) or (session == 2 and not totals[1]) or (session == 1 and totals[2]):
            raise ValueError("Pause first and follow session order")
        if totals[session] >= SESSION_SECONDS or sum(totals.values()) >= TOTAL_SECONDS:
            raise ValueError("Confirmation cap reached; do not resume")
        state["active"] = {"session": session, "start": now.isoformat()}
    elif action == "pause":
        if not active:
            raise ValueError("No active review interval")
        state["completed"].append({**active, "end": now.isoformat(), "seconds": delta})
        state["active"] = None
    summary = {"active_session": (state.get("active") or {}).get("session"),
               "session_hours": {k: round(v / 3600, 4) for k, v in totals.items()},
               "total_hours": round(sum(totals.values()) / 3600, 4),
               "session_cap_reached": {k: v >= SESSION_SECONDS for k, v in totals.items()},
               "confirmation_cap_reached": sum(totals.values()) >= TOTAL_SECONDS,
               "stop_now": sum(totals.values()) >= TOTAL_SECONDS or bool(active and totals[active["session"]] >= SESSION_SECONDS)}
    return state, summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    check = commands.add_parser("audit-bound"); check.add_argument("audit", type=Path)
    check.add_argument("--receipt", type=Path)
    pack = commands.add_parser("prepare"); pack.add_argument("inventory", type=Path); pack.add_argument("output", type=Path)
    timer = commands.add_parser("time"); timer.add_argument("folder", type=Path)
    timer.add_argument("action", choices=("start", "pause", "status")); timer.add_argument("--session", type=int)
    args = p.parse_args()
    try:
        if args.command == "audit-bound":
            raw = private_path(args.audit).read_bytes()
            result = {**audit_upper_bound(json.loads(raw)), "frozen_audit_sha256": sha256(raw).hexdigest()}
            if args.receipt:
                write_new(private_path(args.receipt), canonical(result))
        elif args.command == "prepare":
            count = prepare(read(private_path(args.inventory)), args.output)
            result = {"session_1_drafts": count, "coordinator_roles_private": True}
        else:
            folder = private_path(args.folder)
            if not (folder / "coordinator-reservation.sha256").is_file() or not (folder / "session-1/review.html").is_file():
                raise ValueError("No released confirmation session in this private folder")
            path = folder / "confirmation-time.json"
            state = read(path) if path.exists() else {"completed": [], "active": None}
            state, result = track(state, args.action, args.session, datetime.now(timezone.utc))
            if args.action != "status":
                temp = path.with_suffix(".tmp")
                write_new(temp, canonical(state)); temp.replace(path)
        print(json.dumps(result, indent=2))
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as exc:
        p.exit(2, f"Confirmation tooling stopped: {exc}\n")


if __name__ == "__main__":
    main()
