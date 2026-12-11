"""Scan a project folder against one hackathon and write the results into the graph.

Graph shape written here:

    (:Project)-[:ENTERS]->(:Hackathon)
    (:Project)-[:CHECKED {status, note, at}]->(:Requirement)
    (:Project)-[:HAS]->(:Artifact)-[:SATISFIES]->(:Requirement)
    (:Project)-[:HAS]->(:Finding)-[:VIOLATES]->(:Requirement)
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import checks
from .repo import Repo
from .store import Store


def scan(store: Store, hackathon_id: str, root: str | Path, name: str | None = None,
         github: str | None = None) -> dict[str, int]:
    """Run every requirement's check for one project. Returns a count per status."""
    root = Path(root).resolve()
    repo = Repo(root=root, github=github)
    pid = name or root.name
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    hack = store.one("MATCH (h:Hackathon {id: $id}) RETURN h.start_epoch AS start, h.contest_start AS start_iso",
                     {"id": hackathon_id})
    if hack is None:
        raise SystemExit(f"Unknown hackathon '{hackathon_id}'. Run `readygraph init` with its rules first.")

    store.q(
        "MERGE (p:Project {id: $pid}) SET p.root = $root, p.github = $github, p.scanned_at = $now "
        "WITH p MATCH (h:Hackathon {id: $hid}) MERGE (p)-[:ENTERS]->(h)",
        {"pid": pid, "root": str(root), "github": github or "", "now": now, "hid": hackathon_id},
    )
    # A scan replaces the previous one for this project and hackathon.
    store.q(
        "MATCH (p:Project {id: $pid})-[c:CHECKED]->(r:Requirement)<-[:REQUIRES]-(:Hackathon {id: $hid}) DELETE c",
        {"pid": pid, "hid": hackathon_id},
    )
    store.q("MATCH (p:Project {id: $pid})-[:HAS]->(x) DETACH DELETE x", {"pid": pid})

    reqs = store.q(
        "MATCH (:Hackathon {id: $hid})-[:REQUIRES]->(r:Requirement) "
        "RETURN r.id AS id, r.key AS key, r.check AS check, r.args AS args ORDER BY r.key",
        {"hid": hackathon_id},
    )
    counts: dict[str, int] = {}
    for req in reqs:
        args = json.loads(req["args"] or "{}")
        if req["check"] == "started_after":
            args.setdefault("start", hack["start_iso"])
        result = checks.run(req["check"], repo, args)
        counts[result.status] = counts.get(result.status, 0) + 1
        store.q(
            "MATCH (p:Project {id: $pid}), (r:Requirement {id: $rid}) "
            "MERGE (p)-[c:CHECKED]->(r) SET c.status = $status, c.note = $note, c.at = $now",
            {"pid": pid, "rid": req["id"], "status": result.status, "note": result.note, "now": now},
        )
        for i, ev in enumerate(result.evidence):
            _attach(store, pid, req["id"], "Artifact", "SATISFIES", f"{pid}:{req['key']}:a{i}", ev)
        for i, ev in enumerate(result.findings):
            _attach(store, pid, req["id"], "Finding", "VIOLATES", f"{pid}:{req['key']}:f{i}", ev)
    return counts


def _attach(store: Store, pid: str, rid: str, label: str, rel: str, nid: str, ev: checks.Evidence) -> None:
    # Labels and relationship types can't be parameters, so they come from a fixed set.
    assert label in ("Artifact", "Finding") and rel in ("SATISFIES", "VIOLATES")
    store.q(
        f"MATCH (p:Project {{id: $pid}}), (r:Requirement {{id: $rid}}) "
        f"CREATE (x:{label} {{id: $nid, kind: $kind, path: $path, detail: $detail}}) "
        f"CREATE (p)-[:HAS]->(x) CREATE (x)-[:{rel}]->(r)",
        {"pid": pid, "rid": rid, "nid": nid, "kind": ev.kind, "path": ev.path, "detail": ev.detail},
    )
