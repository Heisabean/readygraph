"""Load a hackathon's rules (a TOML file) into the graph.

Graph shape written here:

    (:Hackathon)-[:REQUIRES]->(:Requirement)-[:DEPENDS_ON]->(:Requirement)
    (:Hackathon)-[:JUDGED_BY]->(:Criterion)-[:REWARDS {share}]->(:Requirement)
    (:Hackathon)-[:CLASHES_WITH {hours}]-(:Hackathon)   # deadlines close together
"""
from __future__ import annotations

import json
import tomllib
from datetime import datetime
from pathlib import Path

from .store import Store

CLASH_WINDOW_HOURS = 72


def _epoch(iso: str) -> int:
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def load_rules(store: Store, path: str | Path) -> str:
    """Upsert one rules file. Returns the hackathon id."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    h = data["hackathon"]
    hid = h["id"]
    store.q(
        "MERGE (h:Hackathon {id: $id}) "
        "SET h.name = $name, h.deadline = $deadline, h.deadline_epoch = $epoch, "
        "    h.contest_start = $start, h.start_epoch = $start_epoch, "
        "    h.url_hint = $hint, h.source = $source",
        {
            "id": hid,
            "name": h["name"],
            "deadline": h["deadline"],
            "epoch": _epoch(h["deadline"]),
            "start": h.get("contest_start", ""),
            "start_epoch": _epoch(h["contest_start"]) if h.get("contest_start") else 0,
            "hint": h.get("where_to_submit", ""),
            "source": str(path),
        },
    )
    # Rules files are the source of truth: drop old edges for this hackathon first.
    store.q("MATCH (h:Hackathon {id: $id})-[e:REQUIRES|JUDGED_BY]->() DELETE e", {"id": hid})

    for order, req in enumerate(data.get("requirement", [])):
        rid = f"{hid}:{req['id']}"
        store.q(
            "MATCH (h:Hackathon {id: $hid}) "
            "MERGE (r:Requirement {id: $rid}) "
            "SET r.key = $key, r.title = $title, r.severity = $severity, "
            "    r.check = $check, r.args = $args, r.why = $why, r.fix = $fix, r.order = $order "
            "MERGE (h)-[:REQUIRES]->(r)",
            {
                "hid": hid,
                "rid": rid,
                "key": req["id"],
                "title": req["title"],
                "severity": req.get("severity", "required"),
                "check": req.get("check", "manual"),
                "args": json.dumps(req.get("args", {})),
                "why": req.get("why", ""),
                "fix": req.get("fix", ""),
                "order": order,
            },
        )
        store.q("MATCH (r:Requirement {id: $rid})-[e:DEPENDS_ON]->() DELETE e", {"rid": rid})
        for dep in req.get("depends_on", []):
            store.q(
                "MATCH (r:Requirement {id: $rid}), (d:Requirement {id: $did}) "
                "MERGE (r)-[:DEPENDS_ON]->(d)",
                {"rid": rid, "did": f"{hid}:{dep}"},
            )

    for crit in data.get("criterion", []):
        cid = f"{hid}:{crit['id']}"
        store.q(
            "MATCH (h:Hackathon {id: $hid}) "
            "MERGE (c:Criterion {id: $cid}) SET c.name = $name, c.points = $points "
            "MERGE (h)-[:JUDGED_BY]->(c)",
            {"hid": hid, "cid": cid, "name": crit["name"], "points": crit["points"]},
        )
        store.q("MATCH (c:Criterion {id: $cid})-[e:REWARDS]->() DELETE e", {"cid": cid})
        rewards = crit.get("rewards", [])
        for key in rewards:
            store.q(
                "MATCH (c:Criterion {id: $cid}), (r:Requirement {id: $rid}) "
                "MERGE (c)-[w:REWARDS]->(r) SET w.share = $share",
                {"cid": cid, "rid": f"{hid}:{key}", "share": 1.0 / len(rewards)},
            )

    link_clashes(store)
    return hid


def link_clashes(store: Store, window_hours: int = CLASH_WINDOW_HOURS) -> None:
    """Connect hackathons whose deadlines fall within `window_hours` of each other."""
    store.q("MATCH (:Hackathon)-[e:CLASHES_WITH]->(:Hackathon) DELETE e")
    store.q(
        "MATCH (a:Hackathon), (b:Hackathon) "
        "WHERE a.id < b.id AND abs(a.deadline_epoch - b.deadline_epoch) < $window "
        "MERGE (a)-[c:CLASHES_WITH]->(b) "
        "SET c.hours = abs(a.deadline_epoch - b.deadline_epoch) / 3600.0",
        {"window": window_hours * 3600},
    )
