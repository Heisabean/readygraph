"""Thin wrapper around an embedded Relate store.

Everything ReadyGraph knows lives in one Relate graph: hackathons, their
requirements and judging criteria, the projects you scan, the evidence the
scanner found, and each check result as a relationship property.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import relate

DEFAULT_STORE = "readygraph.rl"


class Store:
    """A Relate connection with a small query helper."""

    def __init__(self, path: str | Path = DEFAULT_STORE):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.db = relate.connect(self.path)

    def q(self, cypher: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Run one Cypher statement and return rows as plain dicts."""
        return [dict(row) for row in self.db.execute(cypher, params or {})]

    def one(self, cypher: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        rows = self.q(cypher, params)
        return rows[0] if rows else None

    def schema(self) -> dict[str, list[str]]:
        """Labels and relationship types, for prompts and the `schema` command."""
        viz = self.q("CALL db.schema.visualization()")
        labels: set[str] = set()
        rels: set[str] = set()
        for row in viz:
            for node in row.get("nodes", []):
                labels.update(node.labels)
            for rel in row.get("relationships", []):
                rels.add(rel.type)
        return {"labels": sorted(labels), "relationships": sorted(rels)}

    def close(self) -> None:
        if hasattr(self.db, "close"):
            self.db.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
