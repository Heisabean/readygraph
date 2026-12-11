"""Command line: readygraph init | scan | report | ask | cypher | schema | demo"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import report as report_mod
from .rules import load_rules
from .scan import scan
from .store import DEFAULT_STORE, Store

PKG_ROOT = Path(__file__).resolve().parent.parent
BUNDLED_RULES = PKG_ROOT / "rules" / "relate-2026.toml"


def _store(args) -> Store:
    return Store(args.store)


def cmd_init(args) -> None:
    with _store(args) as s:
        for path in args.rules or [BUNDLED_RULES]:
            hid = load_rules(s, path)
            n = s.one("MATCH (:Hackathon {id: $id})-[:REQUIRES]->(r) RETURN count(r) AS n", {"id": hid})["n"]
            print(f"Loaded {hid}: {n} requirements from {path}")


def cmd_scan(args) -> None:
    with _store(args) as s:
        counts = scan(s, args.hackathon, args.path, name=args.name, github=args.github)
        print("Scanned:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))


def _project_id(args) -> str:
    return args.name or Path(args.path).resolve().name


def cmd_report(args) -> None:
    with _store(args) as s:
        rep = report_mod.build(s, _project_id(args), args.hackathon, tz=args.tz)
    print(json.dumps(rep, indent=2, default=str) if args.json else report_mod.render(rep))
    if args.strict and not rep["ready"]:
        sys.exit(1)


def cmd_ask(args) -> None:
    from .ask import ask
    with _store(args) as s:
        out = ask(s, args.question)
    print(out["answer"])
    if args.show_query:
        print("\n" + out["cypher"])


def cmd_cypher(args) -> None:
    with _store(args) as s:
        for row in s.q(args.query, json.loads(args.params) if args.params else None):
            print(json.dumps(row, default=str))


def cmd_schema(args) -> None:
    with _store(args) as s:
        print(json.dumps(s.schema(), indent=2))


def cmd_demo(args) -> None:
    """Load the bundled rules plus the example rules, scan this repo, print the report."""
    args.rules = [BUNDLED_RULES, *sorted((PKG_ROOT / "examples").glob("*.toml"))]
    cmd_init(args)
    args.path, args.name, args.github = str(PKG_ROOT), args.name, args.github
    cmd_scan(args)
    args.json, args.strict = False, False
    print()
    cmd_report(args)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="readygraph", description="Submission readiness as a Relate graph.")
    p.add_argument("--store", default=DEFAULT_STORE, help="Relate store: a .rl file, a directory or :memory:")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("init", help="load hackathon rules into the graph")
    a.add_argument("rules", nargs="*", type=Path, help="rules TOML files (default: bundled Relate rules)")
    a.set_defaults(fn=cmd_init)

    for name, fn, helptext in (("scan", cmd_scan, "check a project folder"),
                               ("report", cmd_report, "show what is ready and what to fix first"),
                               ("demo", cmd_demo, "scan this repo against the bundled rules")):
        a = sub.add_parser(name, help=helptext)
        if name != "demo":
            a.add_argument("path", nargs="?", default=".", help="project folder (default: .)")
        a.add_argument("--hackathon", default="relate-2026")
        a.add_argument("--name", help="project id in the graph (default: folder name)")
        a.add_argument("--github", help="owner/name, to check the repo is public and tagged")
        if name in ("report", "demo"):
            a.add_argument("--tz", default="UTC", help="time zone for the deadline, e.g. Asia/Seoul")
        if name == "report":
            a.add_argument("--json", action="store_true")
            a.add_argument("--strict", action="store_true", help="exit 1 if a required item is open")
        a.set_defaults(fn=fn)

    a = sub.add_parser("ask", help="ask a question in plain English (needs ANTHROPIC_API_KEY)")
    a.add_argument("question")
    a.add_argument("--show-query", action="store_true")
    a.set_defaults(fn=cmd_ask)

    a = sub.add_parser("cypher", help="run a Cypher query against the store")
    a.add_argument("query")
    a.add_argument("--params", help="JSON object of parameters")
    a.set_defaults(fn=cmd_cypher)

    a = sub.add_parser("schema", help="labels and relationship types in the store")
    a.set_defaults(fn=cmd_schema)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
