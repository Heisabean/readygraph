"""Turn the graph into a readiness report. Every number here comes from a Cypher query."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .store import Store

ICON = {"met": "OK ", "missing": "-- ", "violated": "!! ", "manual": "?? ", "blocked": ".. "}
OPEN = ("missing", "violated", "manual")


def requirement_rows(store: Store, pid: str, hid: str) -> list[dict]:
    """Each requirement with its status, the open requirements it waits on, and points at stake."""
    rows = store.q(
        "MATCH (h:Hackathon {id: $hid})-[:REQUIRES]->(r:Requirement) "
        "OPTIONAL MATCH (p:Project {id: $pid})-[c:CHECKED]->(r) "
        "OPTIONAL MATCH (crit:Criterion)-[w:REWARDS]->(r) "
        "RETURN r.id AS id, r.key AS key, r.order AS ord, r.title AS title, r.severity AS severity, r.fix AS fix, "
        "       coalesce(c.status, 'unscanned') AS status, coalesce(c.note, '') AS note, "
        "       sum(coalesce(crit.points * w.share, 0)) AS points "
        "ORDER BY ord",
        {"hid": hid, "pid": pid},
    )
    waits = store.q(
        "MATCH (p:Project {id: $pid})-[c:CHECKED]->(r:Requirement)-[:DEPENDS_ON]->(d:Requirement), "
        "      (p)-[cd:CHECKED]->(d) "
        "WHERE cd.status <> 'met' "
        "RETURN r.id AS id, collect(d.key) AS waits_on",
        {"pid": pid},
    )
    waits_by_id = {w["id"]: w["waits_on"] for w in waits}
    for row in rows:
        row["waits_on"] = waits_by_id.get(row["id"], [])
        if row["status"] in ("missing", "manual") and row["waits_on"]:
            row["status"] = "blocked"
    return rows


def fix_first(store: Store, pid: str, hid: str, limit: int = 5) -> list[dict]:
    """Open requirements ranked by how much they unlock: dependents (up to 3 hops) and points."""
    return store.q(
        "MATCH (h:Hackathon {id: $hid})-[:REQUIRES]->(r:Requirement)<-[c:CHECKED]-(p:Project {id: $pid}) "
        "WHERE c.status IN $open AND r.severity = 'required' "
        "OPTIONAL MATCH (x:Requirement)-[:DEPENDS_ON*1..3]->(r) "
        "WITH r, c, count(DISTINCT x) AS unlocks "
        "OPTIONAL MATCH (crit:Criterion)-[w:REWARDS]->(r) "
        "WITH r, c, unlocks, sum(coalesce(crit.points * w.share, 0)) AS points "
        "RETURN r.key AS key, r.title AS title, r.fix AS fix, c.status AS status, "
        "       unlocks, round(points * 10) / 10.0 AS points "
        "ORDER BY CASE c.status WHEN 'violated' THEN 0 ELSE 1 END, unlocks DESC, points DESC, r.key "
        "LIMIT $limit",
        {"hid": hid, "pid": pid, "open": list(OPEN), "limit": limit},
    )


def criteria_at_risk(store: Store, pid: str, hid: str) -> list[dict]:
    """Per judging criterion: points backed by met requirements vs. points still open."""
    return store.q(
        "MATCH (h:Hackathon {id: $hid})-[:JUDGED_BY]->(crit:Criterion)-[w:REWARDS]->(r:Requirement) "
        "OPTIONAL MATCH (p:Project {id: $pid})-[c:CHECKED]->(r) "
        "WITH crit, sum(CASE WHEN c.status = 'met' THEN crit.points * w.share ELSE 0 END) AS backed, "
        "     sum(CASE WHEN c.status = 'met' THEN 0 ELSE crit.points * w.share END) AS open "
        "RETURN crit.name AS name, crit.points AS points, "
        "       round(backed * 10) / 10.0 AS backed, round(open * 10) / 10.0 AS open "
        "ORDER BY crit.points DESC",
        {"hid": hid, "pid": pid},
    )


def clashes(store: Store, hid: str) -> list[dict]:
    return store.q(
        "MATCH (h:Hackathon {id: $hid})-[c:CLASHES_WITH]-(o:Hackathon) "
        "RETURN o.name AS name, o.deadline AS deadline, round(c.hours) AS hours ORDER BY c.hours",
        {"hid": hid},
    )


def build(store: Store, pid: str, hid: str, tz: str = "UTC") -> dict:
    hack = store.one(
        "MATCH (h:Hackathon {id: $hid}) RETURN h.name AS name, h.deadline AS deadline, "
        "h.deadline_epoch AS epoch, h.url_hint AS where",
        {"hid": hid},
    )
    if hack is None:
        raise SystemExit(f"Unknown hackathon '{hid}'.")
    deadline = datetime.fromtimestamp(hack["epoch"], tz=timezone.utc)
    left = deadline - datetime.now(timezone.utc)
    rows = requirement_rows(store, pid, hid)
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    required_open = [r for r in rows if r["severity"] == "required" and r["status"] != "met"]
    return {
        "project": pid,
        "hackathon": hack["name"],
        "where_to_submit": hack["where"],
        "deadline_local": deadline.astimezone(ZoneInfo(tz)).strftime("%Y-%m-%d %H:%M ") + tz,
        "hours_left": round(left.total_seconds() / 3600, 1),
        "ready": not required_open,
        "counts": counts,
        "requirements": rows,
        "fix_first": fix_first(store, pid, hid),
        "criteria": criteria_at_risk(store, pid, hid),
        "clashes": clashes(store, hid),
    }


def render(rep: dict) -> str:
    lines = [
        f"ReadyGraph: {rep['project']} -> {rep['hackathon']}",
        f"Deadline {rep['deadline_local']} ({rep['hours_left']} h left). Submit at: {rep['where_to_submit']}",
        "",
        "READY TO SUBMIT" if rep["ready"] else
        f"NOT READY: {sum(1 for r in rep['requirements'] if r['severity'] == 'required' and r['status'] != 'met')} required item(s) open",
        "",
        "Requirements",
    ]
    for r in rep["requirements"]:
        tag = "" if r["severity"] == "required" else f" [{r['severity']}]"
        lines.append(f"  {ICON.get(r['status'], '   ')}{r['title']}{tag}")
        detail = r["note"]
        if r["status"] == "blocked":
            detail = f"waits on: {', '.join(r['waits_on'])}"
        if detail:
            lines.append(f"       {detail}")
    if rep["fix_first"]:
        lines += ["", "Fix first"]
        for i, f in enumerate(rep["fix_first"], 1):
            extra = f", unlocks {f['unlocks']} more" if f["unlocks"] else ""
            lines.append(f"  {i}. {f['title']} ({f['points']} judging pts{extra})")
            if f["fix"]:
                lines.append(f"     {f['fix']}")
    if rep["criteria"]:
        lines += ["", "Judging criteria (points backed by evidence / still open)"]
        for c in rep["criteria"]:
            lines.append(f"  {c['name']:<34} {c['backed']:>5} / {c['open']:<5} of {c['points']}")
    if rep["clashes"]:
        lines += ["", "Deadlines close to this one"]
        for c in rep["clashes"]:
            lines.append(f"  {c['name']}: {c['deadline']} ({c['hours']} h apart)")
    lines += ["", "Legend: OK met, -- missing, !! violated, ?? confirm by hand, .. blocked by another item"]
    return "\n".join(lines)
