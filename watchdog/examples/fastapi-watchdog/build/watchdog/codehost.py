"""The code-host role (Appendix B): branch read, compare-and-swap push, PR open/comment/list/diff.

Delivery never pushes from the sandbox (whose .git the agent controlled). It re-applies the diff in a
short-lived, orchestrator-owned clone and pushes from there with
`--force-with-lease=refs/heads/<branch>:<expected>` (empty expected = "must not exist"). Never a bare
--force-with-lease. The token reaches git only through GIT_CONFIG_* env (an http.extraHeader), never
argv or .git/config.

Implementations:
  GitHubCodeHost — REST API + HTTPS git with a token.
  GitCodeHost    — any plain git remote (e.g. a bare repo on a volume); PRs are JSON files in a dir.
                   Used when no PR-capable host is wired up, and by the end-to-end test.
"""
from __future__ import annotations

import base64
import json
import logging
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from .llm import base_env

log = logging.getLogger("watchdog.codehost")


class PushRejected(RuntimeError):
    """The remote branch moved (a human or another run): refuse to overwrite."""


class CodeHostError(RuntimeError):
    pass


@dataclass
class PullRequest:
    number: int
    url: str
    title: str
    head: str
    base: str
    extra: dict = field(default_factory=dict)


class CodeHost:
    name = "none"
    enabled = False

    def read_branch(self, branch: str) -> str | None: raise NotImplementedError
    def push_diff(self, *, diff: str, base_sha: str, branch: str, expected_sha: str | None, message: str) -> str:
        raise NotImplementedError
    def open_pr(self, *, branch: str, title: str, body: str) -> PullRequest: raise NotImplementedError
    def comment(self, pr: PullRequest, text: str) -> None: raise NotImplementedError
    def list_open_bot_prs(self, prefix: str, limit: int) -> list[PullRequest]: raise NotImplementedError
    def get_pr_diff(self, pr: PullRequest) -> str: raise NotImplementedError
    def pr_is_open(self, url: str) -> bool: return False


class NoCodeHost(CodeHost):
    name = "none"

    def list_open_bot_prs(self, prefix, limit):
        return []


class _GitPusher(CodeHost):
    remote_url: str
    production_branch: str
    review_branch: str
    enabled = True

    def _auth_env(self) -> dict[str, str]:
        return {}

    def _git(self, *args: str, cwd: Path | None = None, stdin: str | None = None, check: bool = True,
             home: Path) -> subprocess.CompletedProcess:
        env = base_env(home) | {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
                                "GIT_TERMINAL_PROMPT": "0"} | self._auth_env()
        p = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "protocol.file.allow=always", *args],
                           cwd=cwd, input=stdin, capture_output=True, text=True, env=env, timeout=300)
        if check and p.returncode != 0:
            raise CodeHostError(f"git {args[0]} failed: {p.stderr.strip()[-500:]}")
        return p

    def read_branch(self, branch: str) -> str | None:
        with tempfile.TemporaryDirectory(prefix="wd-ls-") as tmp:
            out = self._git("ls-remote", self.remote_url, f"refs/heads/{branch}", home=Path(tmp)).stdout.strip()
        return out.split()[0] if out else None

    def push_diff(self, *, diff, base_sha, branch, expected_sha, message):
        if not diff.strip():
            raise CodeHostError("refusing to push an empty diff")
        tmp = Path(tempfile.mkdtemp(prefix="wd-push-"))
        try:
            repo = tmp / "repo"
            self._git("init", "--quiet", str(repo), home=tmp)
            self._git("fetch", "--quiet", "--depth", "50", self.remote_url,
                      f"refs/heads/{self.production_branch}", cwd=repo, home=tmp)
            has_base = self._git("cat-file", "-e", f"{base_sha}^{{commit}}", cwd=repo, check=False,
                                 home=tmp).returncode == 0
            self._git("checkout", "--quiet", "--detach", base_sha if has_base else "FETCH_HEAD", cwd=repo, home=tmp)
            self._git("apply", "--index", "--binary", "--whitespace=nowarn", "-", cwd=repo, stdin=diff, home=tmp)
            self._git("-c", "user.name=watchdog-bot", "-c", "user.email=watchdog-bot@localhost", "commit",
                      "--quiet", "--no-verify", "-m", message, cwd=repo, home=tmp)
            lease = f"--force-with-lease=refs/heads/{branch}:{expected_sha or ''}"
            p = self._git("push", "--porcelain", lease, self.remote_url, f"HEAD:refs/heads/{branch}", cwd=repo,
                          check=False, home=tmp)
            if p.returncode != 0:
                if "stale info" in p.stderr or "rejected" in (p.stdout + p.stderr):
                    raise PushRejected(f"remote branch {branch} moved; refusing to overwrite "
                                       f"({(p.stdout + p.stderr).strip()[-300:]})")
                raise CodeHostError(f"push failed: {p.stderr.strip()[-500:]}")
            return self._git("rev-parse", "HEAD", cwd=repo, home=tmp).stdout.strip()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _diff_refs(self, base: str, head: str) -> str:
        tmp = Path(tempfile.mkdtemp(prefix="wd-prdiff-"))
        try:
            repo = tmp / "repo"
            self._git("init", "--quiet", str(repo), home=tmp)
            self._git("fetch", "--quiet", self.remote_url, f"refs/heads/{base}:refs/remotes/r/base",
                      f"refs/heads/{head}:refs/remotes/r/head", cwd=repo, home=tmp)
            return self._git("diff", "--no-ext-diff", "--no-color", "r/base...r/head", cwd=repo, home=tmp).stdout
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class GitCodeHost(_GitPusher):
    """A plain git remote + file-based PRs (JSON in pr_dir)."""
    name = "git"

    def __init__(self, remote_url: str, pr_dir: Path, production_branch: str, review_branch: str) -> None:
        self.remote_url = remote_url
        self.pr_dir = pr_dir
        self.production_branch = production_branch
        self.review_branch = review_branch
        self._lock = threading.Lock()
        pr_dir.mkdir(parents=True, exist_ok=True)

    def _path(self, n: int) -> Path:
        return self.pr_dir / f"pr-{n}.json"

    def _load(self, n: int) -> dict:
        return json.loads(self._path(n).read_text())

    def _all(self) -> list[dict]:
        return sorted((json.loads(p.read_text()) for p in self.pr_dir.glob("pr-*.json")), key=lambda d: d["number"])

    def _to_pr(self, d: dict) -> PullRequest:
        return PullRequest(d["number"], d["url"], d["title"], d["head"], d["base"])

    def open_pr(self, *, branch, title, body):
        with self._lock:
            for d in self._all():
                if d["state"] == "open" and d["head"] == branch and d["base"] == self.review_branch:
                    return self._to_pr(d)
            n = max((d["number"] for d in self._all()), default=0) + 1
            d = {"number": n, "url": f"pr://{self.pr_dir.name}/{n}", "title": title, "head": branch,
                 "base": self.review_branch, "body": body, "state": "open", "comments": [], "created_at": time.time()}
            self._path(n).write_text(json.dumps(d, indent=2))
            return self._to_pr(d)

    def comment(self, pr, text):
        with self._lock:
            d = self._load(pr.number)
            d["comments"].append({"at": time.time(), "body": text})
            self._path(pr.number).write_text(json.dumps(d, indent=2))

    def list_open_bot_prs(self, prefix, limit):
        return [self._to_pr(d) for d in self._all() if d["state"] == "open" and d["head"].startswith(prefix)][:limit]

    def get_pr_diff(self, pr):
        return self._diff_refs(pr.base, pr.head)

    def pr_is_open(self, url):
        return any(d["url"] == url and d["state"] == "open" for d in self._all())


class GitHubCodeHost(_GitPusher):
    name = "github"

    def __init__(self, repo: str, token: str, production_branch: str, review_branch: str,
                 api: str = "https://api.github.com") -> None:
        self.repo = repo
        self.token = token
        self.production_branch = production_branch
        self.review_branch = review_branch
        self.remote_url = f"https://github.com/{repo}.git"
        self.client = httpx.Client(base_url=api, timeout=30, headers={
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "watchdog-bot"})

    def _auth_env(self):
        basic = base64.b64encode(f"x-access-token:{self.token}".encode()).decode()
        return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
                "GIT_CONFIG_VALUE_0": f"AUTHORIZATION: basic {basic}"}

    def _req(self, method: str, url: str, **kw) -> httpx.Response:
        for attempt in range(4):
            r = self.client.request(method, url, **kw)
            if r.status_code < 500 and r.status_code != 429:
                break
            time.sleep(2 ** attempt)
        if r.status_code >= 400:
            raise CodeHostError(f"github {method} {url} -> {r.status_code}: {r.text[:300]}")
        return r

    def _to_pr(self, d: dict) -> PullRequest:
        return PullRequest(d["number"], d["html_url"], d["title"], d["head"]["ref"], d["base"]["ref"])

    def open_pr(self, *, branch, title, body):
        owner = self.repo.split("/")[0]
        existing = self._req("GET", f"/repos/{self.repo}/pulls",
                             params={"state": "open", "head": f"{owner}:{branch}", "base": self.review_branch}).json()
        if existing:
            return self._to_pr(existing[0])
        d = self._req("POST", f"/repos/{self.repo}/pulls",
                      json={"title": title, "head": branch, "base": self.review_branch, "body": body}).json()
        return self._to_pr(d)

    def comment(self, pr, text):
        self._req("POST", f"/repos/{self.repo}/issues/{pr.number}/comments", json={"body": text})

    def list_open_bot_prs(self, prefix, limit):
        out = []
        for d in self._req("GET", f"/repos/{self.repo}/pulls",
                           params={"state": "open", "base": self.review_branch, "per_page": 100}).json():
            if d["head"]["ref"].startswith(prefix) and (d["head"].get("repo") or {}).get("full_name") == self.repo:
                out.append(self._to_pr(d))
        return out[:limit]

    def get_pr_diff(self, pr):
        return self._req("GET", f"/repos/{self.repo}/pulls/{pr.number}",
                         headers={"Accept": "application/vnd.github.diff"}).text

    def pr_is_open(self, url):
        try:
            n = int(url.rstrip("/").split("/")[-1])
            return self._req("GET", f"/repos/{self.repo}/pulls/{n}").json().get("state") == "open"
        except Exception:  # noqa: BLE001 - unknown -> assume open (conservative: don't re-run)
            return True
