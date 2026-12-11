# Demo video script (target 1:45, limit 2:00)

Record the terminal at a large font size. Run everything from the repo root after `pip install -e .`.
Speak the lines in quotes; everything else is what is on screen.

| Time | On screen | Say |
|---|---|---|
| 0:00-0:12 | README title, then the "Why a graph" diagram | "Hackathon entries get rejected for things that have nothing to do with the idea: a private repo, a missing tag, a video behind a login. ReadyGraph checks that, using a Relate graph." |
| 0:12-0:30 | `readygraph init` then `readygraph --store examples/demo.rl schema` | "The rules and judging criteria become a graph. Requirements depend on each other, and each criterion rewards several requirements." |
| 0:30-0:55 | Make a scratch folder with only `main.py` and a fake key in `config.py`, then `readygraph scan /tmp/demo-entry` and `readygraph report /tmp/demo-entry --tz Asia/Seoul` | "Here's a rushed entry. ReadyGraph finds the committed key, flags it as a violation and puts it first. Items that wait on others are marked blocked." |
| 0:55-1:15 | `readygraph demo --tz Asia/Seoul`, scroll to Fix first and Judging criteria | "Now ReadyGraph checking itself. Fix first is a variable-length path query: the demo link unlocks two other requirements. Points backed shows how much of each criterion a judge can already see." |
| 1:15-1:30 | `readygraph --store examples/demo.rl cypher "MATCH (p:Project)-[c:CHECKED]->(r:Requirement) WHERE c.status <> 'met' RETURN r.key, c.status"` | "It's all plain Cypher on an embedded Relate file, committed with the repo, so you can open the same graph." |
| 1:30-1:45 | Optional, only if a key is set: `readygraph ask "Which criterion has the most points still open?" --show-query` | "With an API key, you can ask in plain English. Claude writes a read-only query, Relate runs it." |
| 1:45-1:55 | README Quick start | "One pip install, one file, no server. ReadyGraph." |

Commands for the scratch entry at 0:30:

```bash
mkdir -p /tmp/demo-entry && cd /tmp/demo-entry && git init -q
echo "print('hi')" > main.py
python -c "print('KEY = \"sk-ant-' + 'x'*40 + '\"')" > config.py
cd - && readygraph scan /tmp/demo-entry && readygraph report /tmp/demo-entry --tz Asia/Seoul
```

Before uploading: trim to 2:00 or less, upload to YouTube as Unlisted (or Public), open it in a private window to confirm it plays without signing in, then put the link in README.md (replace "_link added after recording_") and on Devpost.
