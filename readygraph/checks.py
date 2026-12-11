"""Deterministic checks. Each one looks at a Repo and returns a Result.

Statuses:
  met       evidence found
  missing   looked and found nothing
  violated  found something that breaks the rule (e.g. a committed key)
  manual    can't be verified from the folder; a person has to confirm it
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

from .repo import Repo


@dataclass
class Evidence:
    kind: str     # file | readme | git | github | code
    path: str
    detail: str = ""


@dataclass
class Result:
    status: str
    note: str
    evidence: list[Evidence] = field(default_factory=list)
    findings: list[Evidence] = field(default_factory=list)


CHECKS: dict[str, Callable[[Repo, dict], Result]] = {}


def check(name: str):
    def wrap(fn):
        CHECKS[name] = fn
        return fn
    return wrap


def _readme_match(repo: Repo, pattern: str, what: str) -> Result:
    path, text = repo.readme
    if not path:
        return Result("missing", "No README at the top of the project.")
    m = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    if m:
        line = text[: m.start()].count("\n") + 1
        return Result("met", f"{what} found in {path} line {line}.",
                      [Evidence("readme", path, f"line {line}: {m.group(0).strip()[:80]}")])
    return Result("missing", f"{path} has no {what}.")


@check("manual")
def _manual(repo: Repo, args: dict) -> Result:
    return Result("manual", args.get("ask", "Confirm this by hand."))


@check("file_exists")
def _file_exists(repo: Repo, args: dict) -> Result:
    names = [n.lower() for n in args["any_of"]]
    hits = [p for p in repo.files if repo.rel(p).lower() in names or p.name.lower() in names]
    if hits:
        return Result("met", f"Found {repo.rel(hits[0])}.", [Evidence("file", repo.rel(hits[0]))])
    return Result("missing", f"None of {', '.join(args['any_of'])} is in the project.")


@check("readme_regex")
def _readme_regex(repo: Repo, args: dict) -> Result:
    return _readme_match(repo, args["pattern"], args.get("what", "matching text"))


@check("readme_intro")
def _readme_intro(repo: Repo, args: dict) -> Result:
    path, text = repo.readme
    if not path:
        return Result("missing", "No README at the top of the project.")
    title = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    paras = [b for b in re.split(r"\n\s*\n", text) if b.strip() and not b.lstrip().startswith(("#", "```", "|", "<", "!["))]
    if title and paras and len(paras[0].split()) >= 12:
        return Result("met", f"Title '{title.group(1).strip()}' and an opening description.",
                      [Evidence("readme", path, title.group(1).strip())])
    return Result("missing", "README needs a title and an opening paragraph that says what it does and why.")


@check("readme_setup")
def _readme_setup(repo: Repo, args: dict) -> Result:
    path, text = repo.readme
    if not path:
        return Result("missing", "No README at the top of the project.")
    head = re.search(r"^#{1,4}\s*.*(setup|install|quick ?start|getting started|run it|how to run).*$",
                     text, re.IGNORECASE | re.MULTILINE)
    if not head:
        return Result("missing", "README has no Setup / Install / Quick start section.")
    after = text[head.end():]
    if "```" not in after.split("\n#", 1)[0] and "```" not in after[:2000]:
        return Result("missing", f"'{head.group(0).strip()}' has no commands in a code block.")
    return Result("met", f"Section '{head.group(0).strip('# ').strip()}' with commands.",
                  [Evidence("readme", path, head.group(0).strip())])


@check("relate_in_code")
def _relate_in_code(repo: Repo, args: dict) -> Result:
    patterns = [
        (r"^\s*(import relate\b|from relate\b)", "Python"),
        (r"""require\(['"]@relate/relate(-wasm)?['"]\)|from ['"]@relate/relate(-wasm)?['"]""", "Node"),
        (r"\buse relate::", "Rust"),
        (r"(^|\s)relate\s+(-d|serve|--database)\b", "CLI"),
    ]
    evidence = []
    for p in repo.text_files():
        if p.suffix.lower() == ".md":
            continue
        text = repo.read(p)
        for pat, lang in patterns:
            m = re.search(pat, text, re.MULTILINE)
            if m:
                line = text[: m.start()].count("\n") + 1
                evidence.append(Evidence("code", repo.rel(p), f"{lang} line {line}"))
                break
    if evidence:
        return Result("met", f"Relate used in {len(evidence)} file(s).", evidence[:20])
    return Result("missing", "No code imports or runs Relate.")


@check("relate_store")
def _relate_store(repo: Repo, args: dict) -> Result:
    hits = [p for p in repo.files if p.suffix == ".rl" or p.name in ("graph.json",) or p.suffix == ".parquet"]
    if hits:
        return Result("met", f"Store committed: {repo.rel(hits[0])}.", [Evidence("file", repo.rel(h)) for h in hits[:5]])
    return Result("missing", "No Relate store (.rl file or store directory) is committed for judges to open.")


SECRET_PATTERNS = [
    (r"sk-ant-[A-Za-z0-9_\-]{20,}", "Anthropic key"),
    (r"\bsk-(proj-)?[A-Za-z0-9]{32,}", "OpenAI-style key"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS access key"),
    (r"\bAIza[0-9A-Za-z_\-]{35}\b", "Google API key"),
    (r"\bgh[pousr]_[A-Za-z0-9]{36,}\b", "GitHub token"),
    (r"\bxox[abpr]-[A-Za-z0-9\-]{10,}", "Slack token"),
    (r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----", "private key"),
]


@check("no_secrets")
def _no_secrets(repo: Repo, args: dict) -> Result:
    findings = []
    for p in repo.files:
        name = repo.rel(p)
        if p.name == ".env" or (p.name.startswith(".env.") and not p.name.endswith((".example", ".sample", ".template"))):
            findings.append(Evidence("file", name, "environment file is committed"))
    for p in repo.text_files():
        text = repo.read(p)
        for pat, label in SECRET_PATTERNS:
            m = re.search(pat, text)
            if m:
                line = text[: m.start()].count("\n") + 1
                findings.append(Evidence("file", repo.rel(p), f"possible {label} on line {line}"))
    if findings:
        return Result("violated", f"{len(findings)} possible secret(s) committed.", findings=findings)
    return Result("met", f"Scanned {len(repo.text_files())} text files; no keys or .env files committed.")


@check("key_instructions")
def _key_instructions(repo: Repo, args: dict) -> Result:
    uses_key = []
    for p in repo.text_files():
        if p.suffix.lower() in (".md", ".txt") or p.name.startswith(".env"):
            continue
        if re.search(r"[A-Z_]*API_KEY|Anthropic\(|OpenAI\(", repo.read(p)):
            uses_key.append(repo.rel(p))
    if not uses_key:
        return Result("met", "No feature needs an API key.")
    path, text = repo.readme
    example = [p for p in repo.files if p.name in (".env.example", ".env.sample", ".env.template")]
    names_model = re.search(r"(model|claude-|gpt-|gemini-)", text, re.IGNORECASE)
    names_where = re.search(r"API_KEY", text)
    if names_model and names_where:
        ev = [Evidence("readme", path, "names provider, model and key variable")]
        ev += [Evidence("file", repo.rel(e)) for e in example]
        return Result("met", "README says which provider and model and where the judge's key goes.", ev)
    return Result("missing", f"{uses_key[0]} needs an API key, but the README doesn't name the model and where to put the key.")


@check("started_after")
def _started_after(repo: Repo, args: dict) -> Result:
    start = datetime.fromisoformat(args["start"].replace("Z", "+00:00"))
    first = repo.first_commit
    if first is None:
        return Result("manual", "No git history; confirm the project started in the contest period.")
    when = first.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if first >= start:
        return Result("met", f"First commit {when}, after the contest started.", [Evidence("git", ".git", f"first commit {when}")])
    return Result("violated", f"First commit {when} is before the contest started; disclose prior work.",
                  findings=[Evidence("git", ".git", f"first commit {when}")])


@check("github_public")
def _github_public(repo: Repo, args: dict) -> Result:
    if not repo.github:
        return Result("manual", "Pass --github owner/name to check that the repo is public.")
    info = repo.github_info()
    if info and not info.get("private", True):
        return Result("met", f"{repo.github} is public.", [Evidence("github", repo.github, "public")])
    return Result("missing", f"{repo.github} isn't visible without signing in (private or not pushed).")


@check("github_topic")
def _github_topic(repo: Repo, args: dict) -> Result:
    topic = args["topic"]
    if not repo.github:
        return Result("manual", f"Pass --github owner/name to check the '{topic}' topic.")
    info = repo.github_info()
    if not info:
        return Result("missing", f"Can't see {repo.github} publicly, so its topics can't be checked.")
    topics = info.get("topics", [])
    if topic in topics:
        return Result("met", f"Topic '{topic}' is set.", [Evidence("github", repo.github, ", ".join(topics))])
    return Result("missing", f"Topic '{topic}' isn't set (topics: {', '.join(topics) or 'none'}).")


def run(name: str, repo: Repo, args: dict) -> Result:
    fn = CHECKS.get(name)
    if fn is None:
        return Result("manual", f"Unknown check '{name}'; confirm by hand.")
    return fn(repo, args)
