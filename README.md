# ReadyGraph

ReadyGraph tells you, before the deadline, whether a hackathon project is actually ready to submit. It loads the hackathon's rules and judging criteria into an embedded Relate graph, scans your project folder for evidence (README sections, code that runs Relate, committed keys, git history, public GitHub metadata), and then walks the graph to answer the questions that matter at 2 AM: what is still missing, which fix unlocks the most other items, and how many judging points are not yet backed by anything a judge can see.

It was built for the Relate by Neo4j Hackathon and checks itself against that hackathon's rules.

**Demo video:** https://youtu.be/RKlpWxzdFmI (1:24)

## Why a graph

A submission checklist looks like a flat list, but it is not. "Topic is set" depends on "repo is public". "Video plays without login" depends on "there is a video". A judging criterion is worth 30 points and is backed by four separate requirements. One missing README section can sink two criteria at once. ReadyGraph stores all of that as relationships, so the "fix first" order and the "points at risk" numbers are Cypher queries over connected context rather than hand-written rules.

```
(:Hackathon)-[:REQUIRES]->(:Requirement)-[:DEPENDS_ON]->(:Requirement)
(:Hackathon)-[:JUDGED_BY]->(:Criterion)-[:REWARDS {share}]->(:Requirement)
(:Hackathon)-[:CLASHES_WITH {hours}]->(:Hackathon)
(:Project)-[:ENTERS]->(:Hackathon)
(:Project)-[:CHECKED {status, note, at}]->(:Requirement)
(:Project)-[:HAS]->(:Artifact)-[:SATISFIES]->(:Requirement)
(:Project)-[:HAS]->(:Finding)-[:VIOLATES]->(:Requirement)
```

## Quick start

Needs Python 3.11 or newer. Tested with **relate-db 1.6.0**.

```bash
git clone https://github.com/Heisabean/readygraph
cd readygraph
python -m venv .venv && source .venv/bin/activate
pip install -e .

# Load the bundled Relate hackathon rules, scan this repo, print the report
readygraph demo --tz Asia/Seoul
```

Check your own project:

```bash
readygraph init                                   # bundled Relate hackathon rules
readygraph scan path/to/your-project --github you/your-repo
readygraph report path/to/your-project --tz America/Los_Angeles
readygraph report path/to/your-project --json     # for scripts and CI
readygraph report path/to/your-project --strict   # exit 1 while a required item is open
```

Open the bundled example graph without scanning anything:

```bash
readygraph --store examples/demo.rl schema
readygraph --store examples/demo.rl cypher \
  "MATCH (p:Project)-[c:CHECKED]->(r:Requirement) WHERE c.status <> 'met' RETURN r.title AS open, c.status AS status"
```

Run the tests:

```bash
pip install -e '.[test]' && pytest -q
```

## Storage mode

ReadyGraph uses Relate embedded in the Python process. By default the graph is persisted to a **single file**, `readygraph.rl`, in the current folder. Pick another location with `--store`:

| `--store` value | Relate storage mode |
|---|---|
| `readygraph.rl` (default) or any `*.rl` path | single-file store |
| a directory path | directory store |
| `:memory:` | in-memory, nothing written to disk |

`examples/demo.rl` is a committed single-file store produced by `readygraph --store examples/demo.rl demo`, so judges can inspect a real graph straight away.

## How ReadyGraph uses Relate (capabilities)

| Relate capability | Where it is used |
|---|---|
| Embedded Python API (`relate.connect`, `db.execute`) | `readygraph/store.py` wraps one connection for the whole app |
| Persistent single-file and directory stores | `--store` option, `examples/demo.rl` |
| `MERGE` / `SET` upserts with parameters | rules loading (`rules.py`) and scan results (`scan.py`) are idempotent |
| Relationship properties | `CHECKED {status, note, at}`, `REWARDS {share}`, `CLASHES_WITH {hours}` |
| Variable-length paths (`[:DEPENDS_ON*1..3]`) | "Fix first" ranks open items by how many other requirements depend on them (`report.py`) |
| Aggregation (`sum`, `count(DISTINCT)`, `collect`, `CASE`) | points at risk per judging criterion, blocked-by lists |
| `OPTIONAL MATCH` | requirements that were never checked still show up |
| `DETACH DELETE` | a re-scan replaces the previous evidence cleanly |
| Schema procedure `db.schema.visualization()` | `readygraph schema`, and the live schema handed to the `ask` command |

## Ask in plain English (optional)

```bash
pip install -e '.[ask]'
cp .env.example .env    # then put your key in it, or export the variables
export ANTHROPIC_API_KEY=...            # Anthropic API key
readygraph ask "Which judging criterion has the most points still open?" --show-query
```

- **Provider:** Anthropic (Claude API).
- **Model:** `claude-sonnet-5-5` by default; set `READYGRAPH_MODEL` to change it.
- **Where the key goes:** the `ANTHROPIC_API_KEY` environment variable (see `.env.example`). No key is committed in this repository.
- Claude writes one read-only Cypher query from the live schema. ReadyGraph refuses any query containing a write clause, runs it on Relate, and Claude answers from the returned rows only.

Every other command works offline with no key.

## What the scanner checks

The rules live in `rules/relate-2026.toml`, a plain-language paraphrase of the official rules at https://relate.devpost.com/rules (the official page always wins). Each requirement names a check:

| Check | Looks for |
|---|---|
| `readme_intro`, `readme_setup`, `readme_regex` | README title and description, a setup section with commands, the Relate version, storage mode, capability, AI and third-party disclosures, a demo link |
| `relate_in_code` | Python, Node, Rust or CLI code that actually runs Relate |
| `relate_store` | a committed `.rl` store for judges |
| `no_secrets` | committed `.env` files and common key formats (Anthropic, OpenAI, AWS, Google, GitHub, Slack, private keys) |
| `key_instructions` | if code reads an API key, the README names provider, model and the variable |
| `started_after` | first git commit is after the contest start |
| `github_public`, `github_topic` | the repo is visible without signing in and has the `relate` topic |
| `manual` | things only a person can confirm, like the Devpost entry being submitted |

Add another hackathon by writing a TOML file in the same shape and running `readygraph init your-rules.toml`. Deadlines within 72 hours of each other are linked with `CLASHES_WITH`; `examples/example-graph-jam.toml` is a fictional event included only to show that.

## AI tools used

This project was written with Claude (Anthropic), used through Claude Code, at the author's direction: it drafted the code, the rules file, the tests and this README, and the author reviewed and ran them. The optional `ask` command calls the Claude API at runtime, as described above. The demo video was also assembled with Claude, through Claude Code, from this README and the real terminal output, and its narration is an ElevenLabs text-to-speech voice.

## Built with (third-party tools)

- [Relate](https://pypi.org/project/relate-db/) (`relate-db` 1.6.0), the embedded graph database
- Python 3.11+ standard library (`tomllib`, `zoneinfo`, `argparse`, `urllib`)
- [anthropic](https://pypi.org/project/anthropic/) Python SDK, optional, for `readygraph ask`
- GitHub REST API (public, unauthenticated) for the repo visibility and topic checks
- pytest for tests

## Prior work

None. The repository was started on December 11, 2026, during the contest period.

## License

Apache-2.0, see `LICENSE`.
