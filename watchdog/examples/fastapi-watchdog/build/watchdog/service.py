"""The resident service (Appendix I): wire roles from config, fail fast, loop forever.

HTTP (internal ops port):
  GET  /healthz                    liveness (process up, loop ticking)
  GET  /readyz                     readiness: every rule polled successfully recently
  GET  /metrics                    Prometheus counters + gauges
  GET  /incidents[?limit=N]        recent incidents (JSON, no diffs/logs)
  GET  /incidents/<id>             one incident (JSON, incl. diff + narrative)
  POST /incidents/<id>/mute        operator mute of that incident's fingerprint
  POST /incidents/<id>/rerun       manual re-run of the fix (bypasses the gate)
  POST /backfill?hours=N           replay the last N hours (single-flighted)
POSTs need `Authorization: Bearer $WATCHDOG_ADMIN_TOKEN` when that is set.
"""
from __future__ import annotations

import json
import logging
import os
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import config as config_mod
from .agent import ClaudeCodeAgent
from .agent_vibe import VibeAgent
from .codehost import CodeHost, GitCodeHost, GitHubCodeHost, NoCodeHost
from .config import Config
from .llm import AnthropicAPI, ClaudeCLI, CliAuth, StructuredLLM
from .logstore import LokiLogStore, TransientError
from .metrics import Metrics
from .notify import FileNotifier, Notifier, SmtpNotifier, render_digest
from .pipeline import Deps, Watchdog
from .redact import Redactor
from .sandbox import Sandbox
from .store import Store, row_dict
from .triage import TriageModel

log = logging.getLogger("watchdog")

DEFAULT_SERVICE_CONTEXT = ("kvstore — a small FastAPI key/value HTTP service (app/main.py; tests in app/tests). "
                   "Errors are logged by an HTTP middleware with full Python tracebacks.")


def build_agent(cfg: Config, auth: CliAuth):
    """The coding-agent strategy, chosen by WATCHDOG_AGENT_BACKEND (default: claude-code)."""
    if cfg.agent_backend == "vibe":
        return VibeAgent(api_key=cfg.mistral_api_key or "", model=cfg.vibe_model, max_turns=cfg.agent_max_turns,
                         timeout_s=cfg.agent_timeout_s, bin=cfg.vibe_bin, api_base=cfg.vibe_api_base)
    return ClaudeCodeAgent(auth, model=cfg.agent_model, max_turns=cfg.agent_max_turns,
                           timeout_s=cfg.agent_timeout_s, bin=cfg.claude_bin)


def build(cfg: Config) -> Watchdog:
    auth = CliAuth(api_key=cfg.anthropic_api_key, oauth_token=cfg.claude_oauth_token,
                   credentials_file=cfg.claude_credentials)
    llm: StructuredLLM
    if cfg.triage_backend == "anthropic":
        llm = AnthropicAPI(cfg.anthropic_api_key or "", cfg.triage_model)
    else:
        llm = ClaudeCLI(auth, cfg.triage_model, bin=cfg.claude_bin)
    host: CodeHost
    if cfg.code_host == "github":
        host = GitHubCodeHost(cfg.github_repo or "", cfg.code_host_token or "", cfg.production_branch,
                              cfg.review_branch, cfg.github_api)
    elif cfg.code_host == "git":
        host = GitCodeHost(cfg.git_remote_url or cfg.source_repo_url or "", cfg.prs_dir, cfg.production_branch,
                           cfg.review_branch)
    else:
        host = NoCodeHost()
    notifier: Notifier
    if cfg.notifier == "smtp":
        notifier = SmtpNotifier(cfg.smtp_host or "", cfg.smtp_port, cfg.smtp_user, cfg.smtp_password,
                                cfg.smtp_starttls, cfg.mail_from or "", cfg.mail_to or "")
    else:
        notifier = FileNotifier(cfg.reports_dir)
    clone_env = host._auth_env() if isinstance(host, GitHubCodeHost) and cfg.source_repo_url and \
        "github.com" in cfg.source_repo_url else {}
    store = Store(cfg.db_path)
    deps = Deps(
        store=store, logstore=LokiLogStore(cfg.loki_url),
        triage=TriageModel(llm, os.environ.get("WATCHDOG_SERVICE_CONTEXT") or DEFAULT_SERVICE_CONTEXT, cfg.line_cap_head, cfg.line_cap_tail),
        agent=build_agent(cfg, auth),
        codehost=host, notifier=notifier, metrics=Metrics(),
        sandbox_factory=lambda: Sandbox(root_dir=cfg.sandboxes_dir, source_repo_url=cfg.source_repo_url,
                                        source_dir=cfg.source_dir, production_branch=cfg.production_branch,
                                        sandbox_user=cfg.sandbox_user, clone_env=clone_env),
        adjudicator=llm, auth=auth, redactor=Redactor(cfg.redact_patterns))
    return Watchdog(cfg, deps)


class Service:
    def __init__(self, cfg: Config, wd: Watchdog) -> None:
        self.cfg = cfg
        self.wd = wd
        self.cursors: dict[str, float] = {}
        self.stop = threading.Event()
        self.last_tick = time.time()
        self.next_gauges = 0.0

    # --- periodic jobs (§7) --------------------------------------------------------------------
    def periodic(self) -> None:
        now = time.time()
        s, m = self.wd.s, self.wd.m
        if now >= self.next_gauges:
            for k, v in s.gauges(now, self.cfg.active_window_s).items():
                m.set(k, v)
            for rule, ts in s.last_success().items():
                if ts:
                    m.set("last_successful_poll_timestamp", ts, rule=rule)
            for kind in ("llm", "fix"):
                h, d = s.budget_used(kind, now)
                m.set("budget_used", h, kind=kind, window="hour")
                m.set("budget_used", d, kind=kind, window="day")
            self.next_gauges = now + 30
        day = time.strftime("%Y-%m-%d", time.gmtime(now))
        hour = time.gmtime(now).tm_hour
        if hour >= self.cfg.digest_hour_utc and s.meta_get("digest:noop") != day:
            rows = [row_dict(r) for r in s.noop_incidents_since(now - 86400)]
            rep = render_digest("noop", day, rows)
            if rep is None or self.wd.d.notifier.send(rep)[0]:
                s.meta_set("digest:noop", day)
        if (hour * 60 + time.gmtime(now).tm_min) >= self.cfg.digest_hour_utc * 60 + 30 \
                and s.meta_get("digest:backlog") != day:
            rows = [row_dict(r) for r in s.backlog(now, self.cfg.active_window_s)]
            rep = render_digest("backlog", day, rows)
            if rep is None or self.wd.d.notifier.send(rep)[0]:
                s.meta_set("digest:backlog", day)
        if s.meta_get("retention") != day:
            n_lines, n_inc = s.retention_sweep(now - self.cfg.retention_days * 86400, now)
            log.info("retention sweep: %d log lines deleted, %d incidents' content expired", n_lines, n_inc)
            s.meta_set("retention", day)

    # --- main loop -------------------------------------------------------------------------------
    def run(self) -> None:
        now = time.time()
        self.wd.startup()
        for rule in self.cfg.rules:
            self.cursors[rule.name] = self.wd.resume_point(rule, now)
            log.info("rule %s: resuming from %s", rule.name, time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                           time.gmtime(self.cursors[rule.name])))
        backoff = 0
        while not self.stop.is_set():
            self.last_tick = time.time()
            failed = False
            for rule in self.cfg.rules:
                if self.stop.is_set():
                    break
                until = time.time() - self.cfg.poll_lag_s
                since = self.cursors[rule.name]
                if until <= since:
                    continue
                try:
                    n = self.wd.poll(rule, since, until)
                except TransientError as e:
                    failed = True
                    self.wd.m.inc("poll_errors", rule=rule.name, kind="transient")
                    log.warning("poll %s failed (transient, cursor not advanced): %s", rule.name, e)
                    continue
                except Exception:  # noqa: BLE001 - a bad poll must never kill the process
                    failed = True
                    self.wd.m.inc("poll_errors", rule=rule.name, kind="error")
                    log.exception("poll %s failed (cursor not advanced)", rule.name)
                    continue
                self.cursors[rule.name] = until
                self.wd.s.save_resume(rule.name, until, success_at=time.time())
                self.wd.m.inc("polls", rule=rule.name)
                if n:
                    log.info("rule %s: %d lines in window", rule.name, n)
            try:
                self.periodic()
            except Exception:  # noqa: BLE001
                log.exception("periodic jobs failed")
            backoff = min(backoff + 1, 5) if failed else 0
            self.stop.wait(self.cfg.poll_interval_s * (2 ** backoff if failed else 1))
        log.info("stopping: waiting up to %ss for in-flight fix attempts", self.cfg.stop_grace_s)
        self.wd.shutdown(self.cfg.stop_grace_s)

    def ready(self) -> tuple[bool, dict]:
        last = self.wd.s.last_success()
        limit = time.time() - max(5 * self.cfg.poll_interval_s, 300)
        detail = {r.name: last.get(r.name) for r in self.cfg.rules}
        return all(v and v >= limit for v in detail.values()), detail


def make_http(svc: Service) -> ThreadingHTTPServer:
    wd = svc.wd
    cfg = svc.cfg

    class H(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # quiet
            log.debug("http: " + fmt, *args)

        def _send(self, code: int, body, ctype: str = "application/json") -> None:
            data = (json.dumps(body, default=str, indent=1) if ctype == "application/json" else body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            parts = [p for p in u.path.split("/") if p]
            if u.path == "/healthz":
                alive = time.time() - svc.last_tick < cfg.poll_interval_s * 40 + 600
                return self._send(200 if alive else 503, {"ok": alive})
            if u.path == "/readyz":
                ok, detail = svc.ready()
                return self._send(200 if ok else 503, {"ready": ok, "last_successful_poll": detail})
            if u.path == "/metrics":
                return self._send(200, wd.m.render(), "text/plain; version=0.0.4")
            if parts[:1] == ["incidents"] and len(parts) == 1:
                limit = int(parse_qs(u.query).get("limit", ["50"])[0])
                rows = []
                for r in wd.s.recent_incidents(limit):
                    d = row_dict(r)
                    for k in ("diff", "agent_log", "smoke_output", "narrative", "sample_lines"):
                        d.pop(k, None)
                    rows.append(d)
                return self._send(200, rows)
            if parts[:1] == ["incidents"] and len(parts) == 2 and parts[1].isdigit():
                d = row_dict(wd.s.get_incident(int(parts[1])))
                return self._send(200 if d else 404, d or {"error": "not found"})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if cfg.admin_token and self.headers.get("Authorization") != f"Bearer {cfg.admin_token}":
                return self._send(401, {"error": "unauthorized"})
            u = urlparse(self.path)
            parts = [p for p in u.path.split("/") if p]
            if len(parts) == 3 and parts[0] == "incidents" and parts[1].isdigit():
                iid = int(parts[1])
                if parts[2] == "mute":
                    ok = wd.mute(iid)
                    return self._send(200 if ok else 404, {"muted": ok})
                if parts[2] == "rerun":
                    ok, msg = wd.rerun(iid)
                    return self._send(200 if ok else 409, {"ok": ok, "message": msg})
            if parts == ["backfill"]:
                hours = float(parse_qs(u.query).get("hours", ["1"])[0])
                hours = min(hours, cfg.max_backfill_s / 3600)
                ok, msg = wd.backfill(hours)
                return self._send(200 if ok else 409, {"ok": ok, "message": msg})
            self._send(404, {"error": "not found"})

    return ThreadingHTTPServer((cfg.http_host, cfg.http_port), H)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        cfg = config_mod.load()
        config_mod.validate(cfg)
    except config_mod.ConfigError as e:
        log.critical("%s", e)
        return 2
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    cfg.data_dir.chmod(0o700)
    log.info("watchdog starting: rules=%s triage=%s/%s agent=%s/%s auto_pr=%s code_host=%s notifier=%s",
             [r.name for r in cfg.rules], cfg.triage_backend, cfg.triage_model, cfg.agent_backend,
             cfg.vibe_model if cfg.agent_backend == "vibe" else cfg.agent_model, cfg.auto_pr,
             cfg.code_host, cfg.notifier)
    if not cfg.sandbox_user:
        log.warning("WATCHDOG_SANDBOX_USER is not set: the coding agent runs as the service user and can read "
                    "the service's data. Fine for local dev, not for a deployment.")
    wd = build(cfg)
    svc = Service(cfg, wd)
    httpd = make_http(svc)
    threading.Thread(target=httpd.serve_forever, daemon=True, name="http").start()
    log.info("ops HTTP on %s:%s", cfg.http_host, cfg.http_port)

    def on_signal(signum, _frame):
        log.info("signal %s: stopping", signum)
        svc.stop.set()
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    svc.run()
    httpd.shutdown()
    return 0
