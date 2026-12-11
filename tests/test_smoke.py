"""End-to-end checks on throwaway projects, using an in-memory Relate store."""
import subprocess
from pathlib import Path

import pytest

from readygraph import report
from readygraph.rules import load_rules
from readygraph.scan import scan
from readygraph.store import Store

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "rules" / "relate-2026.toml"


def _status(rep, key):
    return next(r["status"] for r in rep["requirements"] if r["id"].endswith(":" + key))


@pytest.fixture()
def store():
    s = Store(":memory:")
    load_rules(s, RULES)
    yield s
    s.close()


def test_rules_loaded_as_graph(store):
    n = store.one("MATCH (:Hackathon {id:'relate-2026'})-[:REQUIRES]->(r) RETURN count(r) AS n")["n"]
    assert n == 18
    pts = store.one("MATCH (:Hackathon)-[:JUDGED_BY]->(c:Criterion) RETURN sum(c.points) AS p")["p"]
    assert pts == 100


def test_reload_is_idempotent(store):
    load_rules(store, RULES)
    n = store.one("MATCH (:Hackathon {id:'relate-2026'})-[e:REQUIRES]->() RETURN count(e) AS n")["n"]
    assert n == 18


def test_empty_project_is_not_ready(store, tmp_path):
    (tmp_path / "main.py").write_text("print('hi')\n")
    scan(store, "relate-2026", tmp_path, name="empty")
    rep = report.build(store, "empty", "relate-2026")
    assert not rep["ready"]
    assert _status(rep, "uses_relate") == "missing"
    assert _status(rep, "video_length") == "blocked"


def test_committed_key_is_a_violation(store, tmp_path):
    (tmp_path / "config.py").write_text('KEY = "sk-ant-' + "a" * 40 + '"\n')
    (tmp_path / ".env").write_text("X=1\n")
    scan(store, "relate-2026", tmp_path, name="leaky")
    rep = report.build(store, "leaky", "relate-2026")
    assert _status(rep, "no_secrets") == "violated"
    assert rep["fix_first"][0]["key"] == "no_secrets"
    found = store.q("MATCH (:Finding)-[:VIOLATES]->(r:Requirement) RETURN count(*) AS n")[0]["n"]
    assert found == 2


def test_this_repo_meets_the_documentation_items(store):
    scan(store, "relate-2026", ROOT, name="self")
    rep = report.build(store, "self", "relate-2026")
    for key in ("description", "setup", "relate_version", "storage_mode", "uses_relate",
                "capabilities", "ai_disclosure", "tools_disclosure", "no_secrets",
                "key_instructions", "license"):
        assert _status(rep, key) == "met", key


def test_rescan_replaces_evidence(store, tmp_path):
    (tmp_path / "app.py").write_text("import relate\n")
    scan(store, "relate-2026", tmp_path, name="p")
    first = store.one("MATCH (:Project {id:'p'})-[:HAS]->(x) RETURN count(x) AS n")["n"]
    scan(store, "relate-2026", tmp_path, name="p")
    again = store.one("MATCH (:Project {id:'p'})-[:HAS]->(x) RETURN count(x) AS n")["n"]
    assert first == again > 0


def test_cli_demo_runs(tmp_path):
    out = subprocess.run(
        ["python", "-m", "readygraph", "--store", str(tmp_path / "t.rl"), "demo"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    assert "Fix first" in out and "Relate by Neo4j Hackathon" in out
