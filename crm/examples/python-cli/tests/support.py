"""Shared helpers for the tests: the package on the import path, the fixtures, a builder for
fabricated records, and a temporary git repository that runs the tool as a subprocess."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

BUILD = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BUILD))

from crm.model import Record, parse  # noqa: E402

FIXTURES = BUILD.parents[1] / "context" / "fixtures"
HOOK = BUILD / "hooks" / "pre-commit"
TODAY = date(2026, 3, 14)


def record(header: str = "", body: str = "\n## Notes\n\n## Draft outreach\n\n## Context\n",
           slug: str = "acme") -> Record:
    """A parsed record: a valid contact-stage header with `header` lines added before the
    closing ---, then the body."""
    text = ("---\ncompany: Acme\nstage: contact\nowner: alex\nsource: test\n" + header +
            "---\n" + body)
    return parse(text, slug, f"companies/{slug}/company.md")


class TempRepo:
    """A temporary git repository, holding a copy of the fixtures unless told otherwise,
    committed once."""

    def __init__(self, fixtures: bool = True, hook: bool = False):
        self.dir = Path(tempfile.mkdtemp(prefix="crm-test-"))
        if fixtures:
            shutil.copytree(FIXTURES, self.dir, dirs_exist_ok=True)
        else:
            (self.dir / "companies").mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        if hook:
            self.git("config", "core.hooksPath", str(HOOK.parent))
        if fixtures:
            self.git("add", "-A")
            stamp = "2026-03-01T12:00:00"
            self.git("commit", "-q", "-m", "fixtures",
                     env={"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp})

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def env(self, extra=None, today: date = TODAY):
        return {**os.environ, "PYTHONPATH": str(BUILD), "CRM_TODAY": today.isoformat(),
                "CRM_OWNER": "alex", **(extra or {})}

    def git(self, *args, env=None, ok=True) -> subprocess.CompletedProcess:
        r = subprocess.run(["git", *args], cwd=self.dir, capture_output=True, text=True,
                           env=self.env(env))
        if ok and r.returncode:
            raise AssertionError(f"git {' '.join(args)}: {r.stdout}{r.stderr}")
        return r

    def crm(self, *args, ok=True, today: date = TODAY) -> subprocess.CompletedProcess:
        r = subprocess.run([sys.executable, "-m", "crm", *args], cwd=self.dir,
                           capture_output=True, text=True, env=self.env(today=today))
        if ok is True and r.returncode:
            raise AssertionError(f"crm {' '.join(args)} exited {r.returncode}: {r.stderr}")
        if ok is False and not r.returncode:
            raise AssertionError(f"crm {' '.join(args)} should have been refused")
        return r

    def json(self, *args):
        return json.loads(self.crm(*args).stdout)

    def path(self, slug: str) -> Path:
        return self.dir / "companies" / slug / "company.md"

    def text(self, slug: str) -> str:
        return self.path(slug).read_text(encoding="utf-8")

    def write(self, slug: str, text: str):
        self.path(slug).parent.mkdir(parents=True, exist_ok=True)
        self.path(slug).write_text(text, encoding="utf-8")
