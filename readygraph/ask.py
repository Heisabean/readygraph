"""Optional: ask the graph a question in plain English.

Claude writes one read-only Cypher query from the live schema, ReadyGraph runs
it on Relate, and Claude answers from the rows. Needs `pip install anthropic`
and ANTHROPIC_API_KEY. The model is READYGRAPH_MODEL (default below).
"""
from __future__ import annotations

import json
import os
import re

from .store import Store

DEFAULT_MODEL = "claude-sonnet-5-5"
WRITE_WORDS = re.compile(r"\b(CREATE|MERGE|SET|DELETE|DETACH|REMOVE|DROP|LOAD|FOREACH)\b", re.IGNORECASE)

GRAPH_GUIDE = """\
Graph (Relate, openCypher):
(:Hackathon {id, name, deadline, deadline_epoch, contest_start})
(:Hackathon)-[:REQUIRES]->(:Requirement {id, key, title, severity, fix})
(:Requirement)-[:DEPENDS_ON]->(:Requirement)
(:Hackathon)-[:JUDGED_BY]->(:Criterion {id, name, points})-[:REWARDS {share}]->(:Requirement)
(:Hackathon)-[:CLASHES_WITH {hours}]->(:Hackathon)
(:Project {id, root, github})-[:ENTERS]->(:Hackathon)
(:Project)-[:CHECKED {status, note, at}]->(:Requirement)   status: met|missing|violated|manual
(:Project)-[:HAS]->(:Artifact {kind, path, detail})-[:SATISFIES]->(:Requirement)
(:Project)-[:HAS]->(:Finding {kind, path, detail})-[:VIOLATES]->(:Requirement)
"""


def _client():
    try:
        import anthropic
    except ImportError as exc:  # pragma: no cover - depends on the extra
        raise SystemExit("`ask` needs the anthropic package: pip install 'readygraph[ask]'") from exc
    return anthropic.Anthropic()


def _text(client, system: str, prompt: str) -> str:
    resp = client.messages.create(
        model=os.environ.get("READYGRAPH_MODEL", DEFAULT_MODEL),
        max_tokens=1500,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":
        raise SystemExit("The model declined this question.")
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def to_cypher(client, store: Store, question: str) -> str:
    schema = store.schema()
    system = (
        "You translate questions about hackathon submission readiness into ONE read-only "
        "openCypher query. Reply with the query only, no prose, no code fence. Never write data.\n\n"
        + GRAPH_GUIDE + f"\nLabels in use: {schema['labels']}\nRelationship types: {schema['relationships']}"
    )
    query = _text(client, system, question)
    query = re.sub(r"^```\w*\s*|\s*```$", "", query).strip()
    if WRITE_WORDS.search(query):
        raise SystemExit(f"Refusing to run a query that writes:\n{query}")
    return query


def ask(store: Store, question: str) -> dict:
    client = _client()
    query = to_cypher(client, store, question)
    rows = store.q(query)
    answer = _text(
        client,
        "Answer the question in two or three plain sentences using only these query results. "
        "If the rows are empty, say nothing matched.",
        f"Question: {question}\nCypher: {query}\nRows: {json.dumps(rows[:50], default=str)}",
    )
    return {"question": question, "cypher": query, "rows": rows, "answer": answer}
