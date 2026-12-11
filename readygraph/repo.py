"""Read-only facts about a project folder: files, README, git history, GitHub."""
from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".mypy_cache"}
TEXT_SUFFIXES = {
    ".py", ".js", ".mjs", ".ts", ".tsx", ".rs", ".go", ".java", ".sh", ".toml", ".json",
    ".yaml", ".yml", ".md", ".txt", ".cfg", ".ini", ".env", ".html", ".css", ".ipynb",
}
MAX_TEXT_BYTES = 400_000


@dataclass
class Repo:
    root: Path
    github: str | None = None  # "owner/name", optional
    _github_cache: dict | None = field(default=None, repr=False)

    @cached_property
    def files(self) -> list[Path]:
        """Tracked files if this is a git repo, otherwise every file outside SKIP_DIRS."""
        try:
            out = subprocess.run(
                ["git", "-C", str(self.root), "ls-files", "-z"],
                capture_output=True, check=True, text=True,
            ).stdout
            paths = [self.root / p for p in out.split("\0") if p]
            if paths:
                return [p for p in paths if p.is_file()]
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass
        found = []
        for p in self.root.rglob("*"):
            if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(self.root).parts):
                found.append(p)
        return found

    def rel(self, p: Path) -> str:
        return p.relative_to(self.root).as_posix()

    def text_files(self) -> list[Path]:
        out = []
        for p in self.files:
            if (p.suffix.lower() in TEXT_SUFFIXES or p.name.startswith(".env")) and p.stat().st_size <= MAX_TEXT_BYTES:
                out.append(p)
        return out

    def read(self, p: Path) -> str:
        try:
            return p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    @cached_property
    def readme(self) -> tuple[str, str]:
        """(relative path, text) of the top-level README, or ("", "")."""
        for name in ("README.md", "README.MD", "Readme.md", "README.rst", "README.txt", "README"):
            p = self.root / name
            if p.is_file():
                return name, self.read(p)
        return "", ""

    @cached_property
    def first_commit(self) -> datetime | None:
        try:
            out = subprocess.run(
                ["git", "-C", str(self.root), "log", "--reverse", "--format=%cI"],
                capture_output=True, check=True, text=True,
            ).stdout.split()
        except (subprocess.CalledProcessError, FileNotFoundError):
            return None
        return datetime.fromisoformat(out[0]) if out else None

    def github_info(self) -> dict | None:
        """Public metadata for the repo, or None when it is private, missing or unknown.

        Uses the unauthenticated GitHub API on purpose: if a stranger can't see the
        repo, neither can a judge.
        """
        if not self.github:
            return None
        if self._github_cache is not None:
            return self._github_cache or None
        req = urllib.request.Request(
            f"https://api.github.com/repos/{self.github}",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "readygraph"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                self._github_cache = json.load(resp)
        except (urllib.error.URLError, TimeoutError, ValueError):
            self._github_cache = {}
        return self._github_cache or None
