"""Token-free integration: real git, a real sandbox running the exact smoke command, the real
CAS push against a bare remote, and boot invariants. No model, no network."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from watchdog import config as cfgmod
from watchdog.codehost import GitCodeHost, PushRejected
from watchdog.dedup import DedupDecision, deliver
from watchdog.sandbox import Sandbox

APP_ROOT = Path(__file__).resolve().parents[2]          # contexts/fastapi
pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="git required")


def sh(*args, cwd=None):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def make_remote(tmp: Path) -> str:
    """A bare 'origin' holding the app on main + integration."""
    src = tmp / "seed"
    shutil.copytree(APP_ROOT / "app", src / "app", ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("requirements.txt", "Dockerfile", "README.md"):
        shutil.copy(APP_ROOT / f, src / f)
    sh("git", "init", "-q", "-b", "main", cwd=src)
    sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A", cwd=src)
    sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init", cwd=src)
    sh("git", "branch", "integration", cwd=src)
    bare = tmp / "origin.git"
    sh("git", "clone", "-q", "--bare", str(src), str(bare))
    return str(bare)


def test_sandbox_smoke_path_from_source_dir(tmp_path):
    """The exact smoke command runs in a fresh sandbox with no extra setup (green for agent == gate)."""
    sb = Sandbox(root_dir=tmp_path / "sb", source_repo_url=None, source_dir=APP_ROOT, production_branch="main",
                 sandbox_user=None)
    sb.materialize()
    try:
        assert "app/main.py" in sb.tracked_files()
        assert not any(f.startswith((".venv", "watchdog-data")) for f in sb.tracked_files())
        ok, out = sb.run_smoke(f"{sys.executable} -m pytest app/tests -q -p no:cacheprovider", 300)
        assert ok, out
        # an edit + tooling junk: only the source change lands in the diff
        (sb.repo / "app" / "main.py").write_text((sb.repo / "app" / "main.py").read_text() + "\n# x\n")
        (sb.repo / ".claude").mkdir()
        (sb.repo / ".claude" / "settings.json").write_text("{}")
        (sb.repo / "app" / "__pycache__").mkdir(exist_ok=True)
        (sb.repo / "app" / "__pycache__" / "junk.pyc").write_bytes(b"x")
        diff, _ = sb.finalize()
        assert "app/main.py" in diff and ".claude" not in diff and ".pyc" not in diff
    finally:
        sb.cleanup()
    assert not (tmp_path / "sb").exists() or not any((tmp_path / "sb").iterdir())


def test_sandbox_clone_and_git_codehost_cas(tmp_path):
    remote = make_remote(tmp_path)
    sb = Sandbox(root_dir=tmp_path / "sb", source_repo_url=remote, source_dir=None, production_branch="main",
                 sandbox_user=None)
    sb.materialize()
    try:
        assert sh("git", "remote", cwd=sb.repo) == ""          # no route back to origin from the sandbox
        p = sb.repo / "app" / "main.py"
        p.write_text(p.read_text().replace('return {"key": key, "value": STORE[key]}',
                                           'return {"key": key, "value": STORE.get(key)}'))
        sh("git", "commit", "-qam", "kvstore: tolerate missing keys", cwd=sb.repo)
        diff, msg = sb.finalize()
        assert msg == "kvstore: tolerate missing keys" and "STORE.get(key)" in diff
        host = GitCodeHost(remote, tmp_path / "prs", "main", "integration")
        branch = "bot/missing-key-500-abcdef01"
        dl = deliver(host=host, decision=DedupDecision("new"), diff=diff, base_sha=sb.base_sha, branch=branch,
                     expected_sha=None, title="t", body="b", message=msg, brief="")
        assert dl.pr_url and host.read_branch(branch) == dl.bot_branch_sha
        assert "STORE.get(key)" in host.get_pr_diff(host.list_open_bot_prs("bot/", 10)[0])
        # our own re-run: CAS against the stored sha succeeds
        dl2 = deliver(host=host, decision=DedupDecision("new"), diff=diff.replace("STORE.get(key)", "STORE.get(key, None)"),
                      base_sha=sb.base_sha, branch=branch, expected_sha=dl.bot_branch_sha, title="t", body="b",
                      message=msg, brief="")
        assert dl2.bot_branch_sha != dl.bot_branch_sha and dl2.pr_url == dl.pr_url
        # a human pushes to the branch: we refuse to overwrite
        human = tmp_path / "human"
        sh("git", "clone", "-q", "--branch", branch, remote, str(human))
        (human / "NOTE").write_text("mine")
        sh("git", "add", "NOTE", cwd=human)
        sh("git", "-c", "user.name=h", "-c", "user.email=h@h", "commit", "-qm", "human", cwd=human)
        sh("git", "push", "-q", "origin", branch, cwd=human)
        with pytest.raises(PushRejected):
            deliver(host=host, decision=DedupDecision("new"), diff=diff, base_sha=sb.base_sha, branch=branch,
                    expected_sha=dl2.bot_branch_sha, title="t", body="b", message=msg, brief="")
        # and the push primitive itself also refuses on a stale lease
        with pytest.raises(PushRejected):
            host.push_diff(diff=diff, base_sha=sb.base_sha, branch=branch, expected_sha=dl2.bot_branch_sha,
                           message=msg)
        assert host.read_branch(branch) == sh("git", "rev-parse", "HEAD", cwd=human)
    finally:
        sb.cleanup()


def _env(**kw):
    base = {k: v for k, v in os.environ.items() if not (k.startswith("WATCHDOG_") or k in
                                                        ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"))}
    base.update(kw)
    return base


def test_boot_invariants(monkeypatch, tmp_path):
    def load(**env):
        monkeypatch.setattr(os, "environ", _env(**env))
        c = cfgmod.load()
        cfgmod.validate(c, check_binaries=False)
        return c
    good = dict(ANTHROPIC_API_KEY="k", WATCHDOG_SOURCE_DIR=str(tmp_path))
    load(**good)
    with pytest.raises(cfgmod.ConfigError, match="needs ANTHROPIC_API_KEY"):
        load(WATCHDOG_TRIAGE_BACKEND="anthropic", WATCHDOG_SOURCE_DIR=str(tmp_path))
    with pytest.raises(cfgmod.ConfigError, match="AUTO_PR=true needs a code host"):
        load(**good, WATCHDOG_AUTO_PR="true")
    with pytest.raises(cfgmod.ConfigError, match="CODE_HOST_TOKEN"):
        load(**good, WATCHDOG_AUTO_PR="true", WATCHDOG_CODE_HOST="github")
    with pytest.raises(cfgmod.ConfigError, match="public repository"):
        load(**good, WATCHDOG_AUTO_PR="true", WATCHDOG_CODE_HOST="git", WATCHDOG_GIT_REMOTE_URL="/x",
             WATCHDOG_REPO_IS_PUBLIC="1")
    with pytest.raises(cfgmod.ConfigError, match="SOURCE_REPO_URL"):
        load(ANTHROPIC_API_KEY="k")
    c = load(**good, WATCHDOG_RULES='{"a": "{x=\\"1\\"}", "b": "{y=\\"2\\"}"}')
    assert [r.name for r in c.rules] == ["a", "b"]
