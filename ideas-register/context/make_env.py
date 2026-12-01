#!/usr/bin/env python3
"""Create the starting environment for building an ideas register from ../ESSENCE.md.

usage:  python3 make_env.py [ROOT]          (default: ./workspace)

ROOT stands in for a home directory. It gets two small code repositories, each with a bare origin
under ROOT/remotes/, in the states the register's drift checks have to read correctly:

  src/webapp            a notes service, base `main` (the remote's HEAD is set); a TODO.md of ideas;
                        `old-cleanup` merged into main; `search-index` one commit ahead, last commit
                        30 days ago; `feature/rate-limit` two commits ahead, checked out in a sibling
                        worktree; one commit on main not pushed
  src/webapp-rate-limit the worktree of `feature/rate-limit`
  src/site              a static site worked directly on `main` (no remote HEAD set); a plan file
                        under plans/; one uncommitted edit

Everything in it is invented. Needs Python 3.9+ and git. Refuses a ROOT that exists and is not
empty, so it never overwrites anything.
"""
from __future__ import annotations

import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

IDENTITY = {"GIT_AUTHOR_NAME": "Robin Owner", "GIT_AUTHOR_EMAIL": "robin@example.invalid",
            "GIT_COMMITTER_NAME": "Robin Owner", "GIT_COMMITTER_EMAIL": "robin@example.invalid"}

STORE = '''"""Notes kept in one JSON file, rewritten whole on every save."""
import json
from pathlib import Path


class Store:
    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        return json.loads(self.path.read_text()) if self.path.exists() else {}

    def save(self, notes):
        self.path.write_text(json.dumps(notes, indent=2))

    def add(self, note_id, text):
        notes = self.load()
        notes[note_id] = text
        self.save(notes)
'''

SERVER = '''"""A minimal HTTP server for notes: GET /notes, POST /notes, POST /login."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from app.store import Store

STORE = Store("notes.json")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/notes":
            body = json.dumps(STORE.load()).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/login":
            ok = data.get("password") == "letmein"
            self.send_response(200 if ok else 401)
            self.end_headers()
        elif self.path == "/notes":
            STORE.add(data["id"], data["text"])
            self.send_response(201)
            self.end_headers()


if __name__ == "__main__":
    HTTPServer(("", 8000), Handler).serve_forever()
'''

TEST_STORE = '''from app.store import Store


def test_add_and_load(tmp_path):
    s = Store(tmp_path / "n.json")
    s.add("a", "hello")
    assert s.load() == {"a": "hello"}
'''

ARCHITECTURE = '''# Architecture

`app/server.py` serves three endpoints over plain HTTP. `app/store.py` keeps every note in one JSON
file that is read and rewritten whole on each request. Login checks a single shared password.
'''

TODO = '''# TODO

- rate-limit /login, someone is hammering it (started on feature/rate-limit)
- full-text search over notes. tried it on branch search-index, stalled, not sure the approach works
- move notes from the JSON file to SQLite: the file is rewritten whole on every save and two
  requests at once lose a note
- export all notes as a zip of markdown files
- fix typo in the 404 page
- per-user accounts instead of the shared password? discussed, decided against for now: one user
'''

SEARCH = '''def search(notes, word):
    return {k: v for k, v in notes.items() if word in v}
'''

RATELIMIT = '''import time

WINDOW, LIMIT = 60, 5
_hits = {}


def allow(ip):
    now = time.time()
    hits = [t for t in _hits.get(ip, []) if now - t < WINDOW]
    _hits[ip] = hits + [now]
    return len(hits) < LIMIT
'''

INDEX_HTML = '''<!doctype html><title>Notes</title><h1>Notes</h1><p>A tiny notes service.</p>
'''

BLOG_PLAN = '''# Blog redesign plan

## 1. Why
The blog is one long page; posts cannot be linked one by one.

## 2. Steps
1. One HTML file per post under `blog/`.
2. An index page listing the posts, newest first.
3. An RSS feed generated from the same list.

## 3. Open
- Whether the feed is worth it for so few posts.
'''


def git(cwd: Path, *args: str, when: dt.datetime | None = None) -> None:
    env = {**os.environ, **IDENTITY}
    if when is not None:
        stamp = when.strftime("%Y-%m-%dT%H:%M:%S")
        env.update(GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
    subprocess.run(["git", "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", *args],
                   cwd=cwd, env=env, check=True, capture_output=True, text=True)


def write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def make(root: Path) -> None:
    src, remotes = root / "src", root / "remotes"
    src.mkdir(parents=True)
    remotes.mkdir()

    # webapp: a notes service, base main, pushed to a bare origin whose HEAD is set
    web = src / "webapp"
    web.mkdir()
    git(web, "init", "-q")
    write(web, {"app/store.py": STORE, "app/server.py": SERVER, "tests/test_store.py": TEST_STORE,
                "docs/architecture.md": ARCHITECTURE, "TODO.md": TODO})
    git(web, "add", "-A")
    git(web, "commit", "-q", "-m", "Notes service: store, server, tests")
    git(remotes, "init", "-q", "--bare", "webapp.git")
    git(web, "remote", "add", "origin", str(remotes / "webapp.git"))
    git(web, "push", "-q", "-u", "origin", "main")
    git(web, "remote", "set-head", "origin", "main")

    # a branch merged into main
    git(web, "switch", "-q", "-c", "old-cleanup")
    write(web, {"README.md": "# notes service\n"})
    git(web, "add", "-A")
    git(web, "commit", "-q", "-m", "README")
    git(web, "switch", "-q", "main")
    git(web, "merge", "-q", "--no-ff", "-m", "Merge old-cleanup", "old-cleanup")
    git(web, "push", "-q", "origin", "main")

    # a branch whose last commit is 30 days old
    git(web, "switch", "-q", "-c", "search-index")
    write(web, {"app/search.py": SEARCH})
    git(web, "add", "-A")
    git(web, "commit", "-q", "-m", "search: naive substring", when=dt.datetime.now() - dt.timedelta(days=30))
    git(web, "switch", "-q", "main")

    # a feature branch two commits ahead, in a sibling worktree
    git(web, "branch", "feature/rate-limit")
    tree = src / "webapp-rate-limit"
    git(web, "worktree", "add", "-q", str(tree), "feature/rate-limit")
    write(tree, {"app/ratelimit.py": RATELIMIT})
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "ratelimit: sliding window")
    write(tree, {"app/ratelimit.py": RATELIMIT + "# wired into /login next\n"})
    git(tree, "commit", "-q", "-a", "-m", "ratelimit: note")

    # main moves on by one commit that is not pushed
    write(web, {"README.md": "# notes service\nRun: python3 -m app.server\n"})
    git(web, "commit", "-q", "-a", "-m", "README: how to run")

    # site: worked directly on main, no remote HEAD set, one uncommitted edit
    site = src / "site"
    site.mkdir()
    git(site, "init", "-q")
    write(site, {"index.html": INDEX_HTML, "plans/blog-redesign.md": BLOG_PLAN})
    git(site, "add", "-A")
    git(site, "commit", "-q", "-m", "Site: front page and the blog plan")
    git(remotes, "init", "-q", "--bare", "site.git")
    git(site, "remote", "add", "origin", str(remotes / "site.git"))
    git(site, "push", "-q", "-u", "origin", "main")
    write(site, {"index.html": INDEX_HTML + "<p>Now with a pricing section (draft).</p>\n"})


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "workspace").resolve()
    if root.exists() and any(root.iterdir()):
        raise SystemExit(f"{root} exists and is not empty; give a new folder")
    make(root)
    print(f"environment ready: {root}\n  repositories: {root / 'src' / 'webapp'}, {root / 'src' / 'site'}\n"
          f"  treat {root} as the home directory (HOME={root}) while building and testing")


if __name__ == "__main__":
    main()
