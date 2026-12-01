"""The sandbox role (§4E, Appendix I): a throwaway, isolated, pristine copy of production per attempt.

Shape: a fresh `git clone` of the production branch (or, when there is no git remote, a copy of a
read-only source mount) into a private temp dir inside the watchdog container, whose image carries the
app's full runtime + test deps. Every command that touches the tree after the agent has run — the agent
itself, the smoke gate, and the git commands that compute the diff — runs as the unprivileged
WATCHDOG_SANDBOX_USER (when configured), so whatever the agent planted (hooks, git config, filters)
executes with no more rights than the agent already had. The service's data dir must not be readable
by that user. The code-host token never enters the sandbox: delivery re-applies the diff in a separate
orchestrator-owned clone (codehost.py).
"""
from __future__ import annotations

import logging
import os
import pwd
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .llm import CliAuth, base_env

log = logging.getLogger("watchdog.sandbox")

TOOLING_EXCLUDES = [".claude/", ".claude.json", "__pycache__/", "*.pyc", ".pytest_cache/", ".mypy_cache/",
                    ".ruff_cache/", "node_modules/", ".venv/", ".cache/", ".npm/", ".config/", ".local/", ".vibe/",
                    "CLAUDE.local.md", ".hypothesis/", ".coverage", "htmlcov/"]
PATHSPEC_EXCLUDES = [f":(glob,exclude)**/{p.rstrip('/')}" + ("/**" if p.endswith("/") else "")
                     for p in TOOLING_EXCLUDES]
COPY_IGNORE = shutil.ignore_patterns(".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules",
                                     "*.pyc", ".env", ".env.*", "*.sqlite3", ".mypy_cache", ".ruff_cache",
                                     "watchdog-data", ".claude")

SAFE_GIT = ["-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "diff.external=",
            "-c", "core.pager=cat", "-c", "commit.gpgsign=false", "-c", "credential.helper="]


@dataclass
class RunResult:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool
    wall_s: float


class SandboxError(RuntimeError):
    pass


class Sandbox:
    def __init__(self, *, root_dir: Path, source_repo_url: str | None, source_dir: Path | None,
                 production_branch: str, sandbox_user: str | None, clone_env: dict[str, str] | None = None) -> None:
        self.root_dir = root_dir
        self.source_repo_url = source_repo_url
        self.source_dir = source_dir
        self.production_branch = production_branch
        self.sandbox_user = sandbox_user
        self.clone_env = clone_env or {}
        self.root: Path | None = None
        self.base_sha: str | None = None
        self.owner: tuple[int, int] | None = None
        if sandbox_user:
            pw = pwd.getpwnam(sandbox_user)
            self.owner = (pw.pw_uid, pw.pw_gid)

    @property
    def repo(self) -> Path:
        assert self.root
        return self.root / "repo"

    @property
    def home(self) -> Path:
        assert self.root
        return self.root / "home"

    # --- lifecycle ------------------------------------------------------------------------
    def materialize(self, auth: CliAuth | None = None) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix="attempt-", dir=self.root_dir))
        os.chmod(self.root, 0o700)
        env = self._git_env(self.root) | self.clone_env
        if self.source_repo_url:
            self._orch(["git", *SAFE_GIT, "clone", "--quiet", "--depth", "1", "--single-branch", "--branch",
                        self.production_branch, "--no-tags", self.source_repo_url, str(self.repo)], env=env)
            self._orch(["git", "-C", str(self.repo), "remote", "remove", "origin"], env=env)
        elif self.source_dir:
            shutil.copytree(self.source_dir, self.repo, ignore=COPY_IGNORE, symlinks=True)
            for args in (["init", "--quiet", "-b", self.production_branch], ["add", "-A"],
                         ["-c", "user.name=watchdog", "-c", "user.email=watchdog@localhost", "commit", "--quiet",
                          "--no-verify", "-m", "baseline: production copy"]):
                self._orch(["git", "-C", str(self.repo), *SAFE_GIT, *args], env=env)
        else:
            raise SandboxError("no source configured")
        self.base_sha = self._orch(["git", "-C", str(self.repo), "rev-parse", "HEAD"], env=env).stdout.strip()
        (self.repo / ".git" / "info").mkdir(parents=True, exist_ok=True)
        (self.repo / ".git" / "info" / "exclude").write_text("\n".join(TOOLING_EXCLUDES) + "\n")
        for k, v in (("user.name", "watchdog-bot"), ("user.email", "watchdog-bot@localhost")):
            self._orch(["git", "-C", str(self.repo), "config", k, v], env=env)
        self.home.mkdir()
        if auth:
            auth.seed_home(self.home)
        if self.owner:
            for p in [self.root, *self.root.rglob("*")]:
                os.lchown(p, *self.owner)

    def private_path(self, *parts: str, content: str | None = None, directory: bool = False) -> Path:
        """A file/dir in the attempt's private area (outside the repo, so never in the diff), owned by
        the sandbox user so the agent can use it."""
        assert self.root
        p = self.root.joinpath(*parts)
        if directory:
            p.mkdir(parents=True, exist_ok=True)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content or "")
        if self.owner:
            q = p
            while q != self.root:
                os.lchown(q, *self.owner)
                q = q.parent
        return p

    def cleanup(self) -> None:
        if self.root and self.root.exists():
            shutil.rmtree(self.root, ignore_errors=True)
        self.root = None

    # --- execution --------------------------------------------------------------------------
    def _git_env(self, home: Path) -> dict[str, str]:
        env = base_env(home)
        env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"})
        return env

    def _orch(self, cmd: list[str], *, env: dict[str, str], check: bool = True) -> subprocess.CompletedProcess:
        """Orchestrator-privileged command; only used before the agent has touched the tree."""
        p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=600)
        if check and p.returncode != 0:
            raise SandboxError(f"{' '.join(cmd[:4])}… failed: {p.stderr[-500:]}")
        return p

    def run(self, cmd: list[str], *, env: dict[str, str], timeout: float, stdin: str | None = None) -> RunResult:
        """Run inside the sandbox as the sandbox user, in its own process group (killed on timeout)."""
        kwargs: dict = {}
        if self.owner:
            kwargs.update(user=self.owner[0], group=self.owner[1], extra_groups=[])
        t0 = time.monotonic()
        p = subprocess.Popen(cmd, cwd=self.repo, env=env, stdin=subprocess.PIPE if stdin is not None else
                             subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             start_new_session=True, **kwargs)
        try:
            out, err = p.communicate(input=stdin, timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            out, err = p.communicate()
            timed_out = True
        return RunResult(p.returncode if not timed_out else -9, out or "", err or "", timed_out,
                         time.monotonic() - t0)

    def git(self, *args: str, check: bool = True) -> str:
        r = self.run(["git", *SAFE_GIT, *args], env=self._git_env(self.home), timeout=120)
        if check and r.returncode != 0:
            raise SandboxError(f"git {args[0]} failed: {r.stderr[-500:]}")
        return r.stdout

    def tracked_files(self) -> list[str]:
        return [f for f in self.git("ls-files", "-z").split("\0") if f]

    # --- after the agent ----------------------------------------------------------------------
    def finalize(self) -> tuple[str, str]:
        """Commit anything the agent left uncommitted, then diff base..HEAD over the intended source only
        (tooling artifacts excluded). Returns (diff, commit_message)."""
        self.git("add", "-A", "--", ".", *PATHSPEC_EXCLUDES)
        if self.git("diff", "--cached", "--name-only", "--no-ext-diff").strip():
            self.git("commit", "--quiet", "--no-verify", "-m", "watchdog: changes the agent left uncommitted")
        diff = self.git("diff", "--no-ext-diff", "--no-textconv", "--no-color", "--binary", f"{self.base_sha}",
                        "HEAD", "--", ".", *PATHSPEC_EXCLUDES)
        msg = ""
        if diff.strip():
            subjects = self.git("log", "--reverse", "--format=%s", f"{self.base_sha}..HEAD").splitlines()
            msg = next((s for s in subjects if not s.startswith("watchdog:")), subjects[0] if subjects else "")
        return diff, msg

    def run_smoke(self, command: str, timeout: float) -> tuple[bool, str]:
        """The gate: the exact smoke command, no LLM key in the environment (it runs agent-written code)."""
        env = base_env(self.home)
        r = self.run(["sh", "-c", command], env=env, timeout=timeout)
        out = (r.stdout + ("\n" + r.stderr if r.stderr else "")).strip()
        if r.timed_out:
            return False, f"[smoke command timed out after {timeout:.0f}s]\n{out[-4000:]}"
        return r.returncode == 0, out[-8000:]
