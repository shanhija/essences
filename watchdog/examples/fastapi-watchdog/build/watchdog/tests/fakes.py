"""Fakes for the slow / costly / non-deterministic roles (§14): model, agent, sandbox, code host,
log store, notifier. The datastore is real (SQLite in a temp file)."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from watchdog.codehost import CodeHost, PullRequest, PushRejected
from watchdog.config import Config, Rule
from watchdog.llm import CliAuth, Usage
from watchdog.metrics import Metrics
from watchdog.models import AgentRun, LogLine
from watchdog.pipeline import Deps, Watchdog
from watchdog.redact import Redactor
from watchdog.store import Store
from watchdog.triage import TriageModel, validate_groupings


class Clock:
    def __init__(self, t: float = 1_800_000_000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class FakeLogStore:
    def __init__(self) -> None:
        self.lines: list[LogLine] = []
        self.fail = False

    def fetch(self, rule, since, until):
        if self.fail:
            from watchdog.logstore import TransientError
            raise TransientError("down")
        return [LogLine(l.ts, l.text, dict(l.labels)) for l in self.lines if since < l.ts <= until]


class FakeTriage(TriageModel):
    """Returns canned raw tool output (a function of the candidates/actives), validated for real."""

    def __init__(self, responder) -> None:
        self.responder = responder
        self.calls: list[tuple[list, list]] = []

    @property
    def model(self):
        return "fake-triage"

    def cluster(self, candidates, actives):
        self.calls.append((candidates, actives))
        raw = self.responder(candidates, actives)
        gs, dropped = validate_groupings(raw, {c.id for c in candidates}, {a.id for a in actives})
        return gs, dropped, Usage(10, 5)


class FakeAgent:
    model = "fake-agent"

    def __init__(self, run: AgentRun | None = None, edit=None) -> None:
        self.run = run or AgentRun(exit_code=0, narrative="fixed it", turns=3)
        self.edit = edit          # callable(sandbox) to "edit files"
        self.prompts: list[str] = []

    def attempt(self, prompt, sandbox):
        self.prompts.append(prompt)
        if self.edit:
            self.edit(sandbox)
        return self.run


@dataclass
class FakeSandbox:
    diff: str = ""
    smoke: tuple[bool, str] = (True, "3 passed")
    files: list[str] = field(default_factory=lambda: ["app/main.py", "app/tests/test_main.py"])
    base_sha: str = "base000"
    materialized: bool = False
    cleaned: bool = False
    smoke_runs: int = 0

    def materialize(self, auth=None):
        self.materialized = True

    def tracked_files(self):
        return self.files

    def finalize(self):
        return self.diff, "fix: handle missing key" if self.diff else ""

    def run_smoke(self, command, timeout):
        self.smoke_runs += 1
        return self.smoke

    def cleanup(self):
        self.cleaned = True


class FakeCodeHost(CodeHost):
    name = "fake"
    enabled = True

    def __init__(self) -> None:
        self.branches: dict[str, str] = {}
        self.prs: list[dict] = []
        self.comments: list[tuple[int, str]] = []
        self.pushes: list[tuple[str, str | None]] = []
        self.fail_list = False
        self.n = 0

    def read_branch(self, branch):
        return self.branches.get(branch)

    def push_diff(self, *, diff, base_sha, branch, expected_sha, message):
        if self.branches.get(branch) != expected_sha:
            raise PushRejected("moved")
        self.n += 1
        sha = f"sha{self.n:04d}"
        self.branches[branch] = sha
        self.pushes.append((branch, expected_sha))
        self._diffs = getattr(self, "_diffs", {})
        self._diffs[branch] = diff
        return sha

    def open_pr(self, *, branch, title, body):
        for p in self.prs:
            if p["head"] == branch and p["state"] == "open":
                return PullRequest(p["number"], p["url"], p["title"], branch, "integration")
        n = len(self.prs) + 1
        self.prs.append({"number": n, "url": f"https://code/pr/{n}", "title": title, "head": branch,
                         "state": "open", "diff": getattr(self, "_diffs", {}).get(branch, "")})
        return PullRequest(n, f"https://code/pr/{n}", title, branch, "integration")

    def add_pr(self, head, diff, title="existing"):
        n = len(self.prs) + 1
        self.prs.append({"number": n, "url": f"https://code/pr/{n}", "title": title, "head": head,
                         "state": "open", "diff": diff})
        return n

    def comment(self, pr, text):
        self.comments.append((pr.number, text))

    def list_open_bot_prs(self, prefix, limit):
        if self.fail_list:
            raise RuntimeError("code host down")
        return [PullRequest(p["number"], p["url"], p["title"], p["head"], "integration")
                for p in self.prs if p["state"] == "open" and p["head"].startswith(prefix)][:limit]

    def get_pr_diff(self, pr):
        return next(p["diff"] for p in self.prs if p["number"] == pr.number)

    def pr_is_open(self, url):
        return any(p["url"] == url and p["state"] == "open" for p in self.prs)


class FakeAdjudicator:
    model = "fake-adj"

    def __init__(self, verdict="unrelated") -> None:
        self.verdict = verdict
        self.calls = 0

    def call(self, **kw):
        self.calls += 1
        if self.verdict == "boom":
            raise RuntimeError("model down")
        return {"verdict": self.verdict, "reason": "because"}, Usage()


class FakeNotifier:
    def __init__(self) -> None:
        self.sent = []
        self.fail = False

    def send(self, report):
        if self.fail:
            return False, "smtp down"
        self.sent.append(report)
        return True, None


class SyncExecutor:
    """Runs fix attempts inline so functional tests are deterministic."""

    def submit(self, fn, *a):
        from concurrent.futures import Future
        f = Future()
        try:
            f.set_result(fn(*a))
        except Exception as e:  # noqa: BLE001
            f.set_exception(e)
        return f

    def shutdown(self, **kw):
        pass


RULE = Rule("kvstore", '{service="kvstore"}')


def make(tmp_path, *, responder=None, agent=None, sandbox=None, host=None, adjudicator=None, **cfg_over):
    cfg = Config(rules=[RULE], data_dir=tmp_path, source_dir=tmp_path)
    for k, v in cfg_over.items():
        setattr(cfg, k, v)
    clock = Clock()
    sandboxes: list[FakeSandbox] = []

    def factory():
        sb = sandbox() if callable(sandbox) else FakeSandbox()
        sandboxes.append(sb)
        return sb
    deps = Deps(store=Store(tmp_path / "db.sqlite3"), logstore=FakeLogStore(),
                triage=FakeTriage(responder or (lambda c, a: {"groupings": []})),
                agent=agent or FakeAgent(), codehost=host or FakeCodeHost(), notifier=FakeNotifier(),
                metrics=Metrics(), sandbox_factory=factory, adjudicator=adjudicator or FakeAdjudicator(),
                auth=CliAuth(), redactor=Redactor())
    wd = Watchdog(cfg, deps, clock=clock)
    wd.executor = SyncExecutor()
    wd.sandboxes = sandboxes
    return wd, clock


def new_incident(ids, slug="missing-key-500", severity="high", confidence="high", noop=False,
                 files=("app/main.py",)):
    return {"line_ids": list(ids), "existing_incident_id": None, "slug": slug, "severity": severity,
            "confidence": confidence, "root_cause": "get_item indexes STORE without checking the key",
            "affected_files": list(files), "summary": "GET of a missing key returns 500",
            "is_known_noop": noop, "noop_reason": "expected" if noop else None}


def everything_new(**kw):
    return lambda cands, actives: {"groupings": [new_incident([c.id for c in cands], **kw)]} if cands else \
        {"groupings": []}


def link_all_or_new(**kw):
    def responder(cands, actives):
        if actives:
            return {"groupings": [{"line_ids": [c.id for c in cands], "existing_incident_id": actives[0].id}]}
        return {"groupings": [new_incident([c.id for c in cands], **kw)]}
    return responder


TRACE = ("{ts} ERROR kvstore unhandled error on GET /items/{key}\nTraceback (most recent call last):\n"
         '  File "/srv/app/main.py", line 77, in get_item\n    return {{"key": key, "value": STORE[key]}}\n'
         "KeyError: '{key}'")


def err(ts, key="order-99"):
    return LogLine(ts, TRACE.format(ts="2026-12-01 10:00:00,123", key=key),
                   {"service": "kvstore", "level": "ERROR"})


def counts(store, sql):
    return store._q(sql)[0][0]


__all__ = ["Counter"]
