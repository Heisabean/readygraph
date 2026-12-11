# Devpost submission text

Paste each part into the matching Devpost field.

**Project name:** ReadyGraph

**Tagline (short):** Know whether your hackathon entry is ready to submit, as a Relate graph.

**Links:**
- GitHub: https://github.com/Heisabean/readygraph
- Demo video: https://youtu.be/RKlpWxzdFmI

## Inspiration

Every hackathon ends the same way: a checklist in one tab, the rules page in another, a README that is half done, and a gut feeling about whether the entry is complete. Entries get disqualified for things that have nothing to do with the idea: a private repo, a missing topic tag, a video behind a login, an API key left in a commit. A checklist is the wrong shape for this. The items depend on each other, and each judging criterion is backed by several of them. That is a graph.

## What it does

ReadyGraph loads a hackathon's rules and judging criteria into an embedded Relate graph, scans your project folder for evidence, and reports:

- which requirements are met, missing, violated or still need a human to confirm
- which items are blocked by another open item (a topic tag waits on a public repo; "video plays without login" waits on a video)
- what to fix first, ranked by how many other requirements depend on it
- how many judging points are backed by evidence a judge can see, per criterion
- other hackathon deadlines that fall close to this one

The scanner checks the README (description, setup commands, Relate version, storage mode, capability, AI and third-party disclosures, demo link), whether code actually runs Relate, whether keys or `.env` files are committed, whether the first commit falls inside the contest period, and, with `--github`, whether the repo is public and tagged. An optional `ask` command lets you question the graph in plain English: Claude writes one read-only Cypher query from the live schema, ReadyGraph runs it on Relate and answers from the rows.

ReadyGraph checks itself against the Relate hackathon rules, and its own report is in the demo.

## How we built it

- Python package, about 1,000 lines including tests, built on `relate-db` 1.6.0 in embedded mode with a single-file `.rl` store (directory and in-memory stores also work through `--store`).
- Rules are a TOML file that becomes `(:Hackathon)-[:REQUIRES]->(:Requirement)-[:DEPENDS_ON]->(:Requirement)` and `(:Criterion)-[:REWARDS {share}]->(:Requirement)`.
- Each scan writes `(:Project)-[:CHECKED {status, note, at}]->(:Requirement)` plus `Artifact` and `Finding` nodes as evidence, replacing the previous scan with `DETACH DELETE`.
- The report is Cypher: variable-length `DEPENDS_ON*1..3` paths for the fix-first order, weighted sums over `REWARDS` for points at risk, `OPTIONAL MATCH` so unchecked items still appear.
- A committed `examples/demo.rl` lets judges open the graph without running a scan.

## Challenges we ran into

Turning prose rules into checks that are honest about what a folder can prove. Some items, like "the video plays without login" or "the Devpost entry is submitted", can't be verified from code, so ReadyGraph marks them as "confirm by hand" rather than guessing.

## Accomplishments that we're proud of

The tool found its own missing items before submission: the demo link, the public repo and the topic tag.

## What we learned

Relate's embedded mode makes a graph as easy to ship as SQLite: one file, no server, real Cypher with variable-length paths and aggregation.

## What's next

Rules files for more hackathons, a GitHub Action that runs `readygraph report --strict` on every push, and checks that read the Devpost page itself.

## Built with

python, relate, cypher, anthropic, claude, github-api, toml

## AI tools used

The code, rules file, tests and docs were written with Claude (Anthropic), used through Claude Code, at the author's direction; the author reviewed and ran them. The optional `ask` command calls the Claude API at runtime. The demo video was also assembled with Claude, through Claude Code, from the README and the real terminal output, and its narration is an ElevenLabs text-to-speech voice.

## Relate capabilities used

Embedded Python API, single-file and directory stores, MERGE/SET upserts with parameters, relationship properties, variable-length paths, aggregation (sum, count DISTINCT, collect, CASE), OPTIONAL MATCH, DETACH DELETE, and `db.schema.visualization()`.
