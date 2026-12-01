"""The pipeline (§4): ingest → fast path → candidates → one triage call → dispatch → background fix
in a sandbox → smoke gate + scope check → remedy dedup → deliver + exactly one report."""
from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable

from . import prompts
from .agent import ClaudeCodeAgent
from .codehost import CodeHost, CodeHostError, PushRejected
from .config import Config, Rule
from .dedup import decide, deliver
from .fingerprint import bot_branch, incident_fingerprint
from .llm import CliAuth, LLMError, StructuredLLM
from .logstore import LokiLogStore
from .metrics import Metrics
from .models import (Candidate, Grouping, Status, classify_status, is_actionable, row_get,
                     should_open_pr)
from .notify import Notifier, Report, render_incident
from .redact import Redactor
from .sandbox import Sandbox
from .scope import check_diff, match_suspected
from .store import Store, row_dict
from .triage import TriageModel

log = logging.getLogger("watchdog")


# --- pure dispatch decisions (unit-tested) ---------------------------------------------------

def link_or_create(g: Grouping, *, target_active: bool, safety_net_id: int | None) -> tuple[str, int | None]:
    """→ ("link", incident_id) or ("create", None).
    A link whose target aged out falls through to a new incident (re-emergence = fresh ticket);
    a "new" that matches an active incident's fingerprint is merged by the safety net."""
    if g.is_link:
        if target_active:
            return "link", g.existing_incident_id
        return ("link", safety_net_id) if safety_net_id is not None else ("create", None)
    if safety_net_id is not None:
        return "link", safety_net_id
    return "create", None


def initial_status(g: Grouping, *, muted: bool, confidence_floor: str) -> tuple[str, str | None, bool]:
    """→ (status, reason, send_alert)."""
    if muted:
        return Status.SKIPPED, "fingerprint muted by an operator", False
    if g.is_benign:
        return Status.SKIPPED, f"benign: {g.noop_reason or 'judged noop by triage'}", False
    if not is_actionable(g.severity, g.confidence, confidence_floor):
        return Status.SKIPPED, f"not actionable (severity={g.severity}, confidence={g.confidence}); alert only", True
    return Status.PENDING, None, True


@dataclass
class Deps:
    store: Store
    logstore: LokiLogStore
    triage: TriageModel
    agent: ClaudeCodeAgent
    codehost: CodeHost
    notifier: Notifier
    metrics: Metrics
    sandbox_factory: Callable[[], Sandbox]
    adjudicator: StructuredLLM | None
    auth: CliAuth
    redactor: Redactor


class Watchdog:
    def __init__(self, cfg: Config, deps: Deps, clock: Callable[[], float] = time.time) -> None:
        self.cfg = cfg
        self.d = deps
        self.s = deps.store
        self.m = deps.metrics
        self.clock = clock
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=cfg.max_concurrent_fixes, thread_name_prefix="fix")
        self.futures: set[Future] = set()
        self.stopping = threading.Event()
        self.backfill_lock = threading.Lock()
        self.process_lock = threading.Lock()

    def _lock(self, key: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(key, threading.Lock())

    @property
    def models(self) -> dict[str, str]:
        return {"triage": self.d.triage.model, "coding_agent": self.d.agent.model}

    # --- startup + resume (§12, Appendix I) -------------------------------------------------
    def startup(self) -> None:
        for r in self.s.incidents_with_status(Status.RUNNING):
            log.warning("incident #%s was running when the service stopped; marking abandoned", r["id"])
            self.s.set_status(r["id"], Status.ABANDONED, status_reason="the watchdog stopped during the fix attempt",
                              attempt_finished_at=self.clock())
            self.m.inc("fix_attempts", outcome=Status.ABANDONED)
            self.send_report(r["id"])
        for r in self.s.incidents_with_status(Status.PENDING):
            log.info("relaunching pending incident #%s", r["id"])
            self._submit(r["id"])

    def resume_point(self, rule: Rule, now: float) -> float:
        saved = self.s.load_resume(rule.name)
        if saved is None:                                    # cold start
            since = now - min(self.cfg.cold_backfill_s, self.cfg.max_backfill_s)
        else:                                                # warm restart, capped bridge
            since = max(saved, now - self.cfg.max_backfill_s)
        self.s.save_resume(rule.name, since)
        return since

    # --- one poll window (§4 A–D) -------------------------------------------------------------
    def poll(self, rule: Rule, since: float, until: float) -> int:
        """Raises on failure (the caller must not advance the cursor)."""
        lines = self.d.logstore.fetch(rule, since, until)
        for ln in lines:
            ln.text = self.d.redactor(ln.text)
            ln.labels = self.d.redactor.labels(ln.labels)
        self.s.ingest(rule.name, lines, self.cfg.time_bucket_s)
        self.m.inc("lines_ingested", len(lines), rule=rule.name)
        self.process(rule)
        return len(lines)

    def process(self, rule: Rule) -> None:
        with self.process_lock:
            self._process(rule)

    def _process(self, rule: Rule) -> None:
        now = self.clock()
        fast = self.s.link_recurrences(rule.name, now, self.cfg.active_window_s)
        for k, v in fast.items():
            if v:
                self.m.inc("fast_path_lines", v, kind=k, rule=rule.name)
        candidates = self.s.candidates(rule.name, self.cfg.max_candidates)
        if not candidates:
            return
        if not self.s.try_consume("llm", now, self.cfg.llm_hourly, self.cfg.llm_daily):
            self.m.inc("llm_budget_skips", rule=rule.name)
            log.warning("LLM budget exhausted: %d candidate lines wait for the next poll", len(candidates))
            self._alert_once("budget", "LLM budget exhausted — the watchdog is blind until it refills",
                             f"{len(candidates)} candidate lines are waiting. Raise WATCHDOG_LLM_HOURLY/DAILY "
                             "or investigate the log volume.")
            return
        actives = self.s.active_incidents(now, self.cfg.active_window_s, self.cfg.max_active_incidents,
                                          self.cfg.samples_per_incident)
        try:
            groupings, dropped, usage = self.d.triage.cluster(candidates, actives)
        except LLMError as e:
            self.m.inc("clustering_errors", rule=rule.name)
            log.error("triage call failed; candidates stay pending: %s", e)
            return
        self.m.inc("clustering_calls", rule=rule.name)
        self.m.inc("llm_tokens", usage.tokens_in, direction="in", role="triage")
        self.m.inc("llm_tokens", usage.tokens_out, direction="out", role="triage")
        self.m.inc("llm_cost_usd", usage.cost_usd, role="triage")
        for reason, n in dropped.items():
            self.m.inc("model_hallucinations", n, reason=reason)
            log.warning("dropped %d grouping(s): %s", n, reason)
        self.dispatch(rule, groupings, candidates, now)

    def dispatch(self, rule: Rule, groupings: list[Grouping], candidates: list[Candidate], now: float) -> list[int]:
        by_id = {c.id: c for c in candidates}
        claimed: set[int] = set()
        to_launch: list[int] = []
        for g in groupings:
            lines = [by_id[i] for i in g.line_ids]
            claimed.update(g.line_ids)
            new_occ = sum(c.new_occurrences for c in lines)
            first = min(c.first_seen or c.last_seen for c in lines)
            last = max(c.last_seen for c in lines)
            if g.is_link:
                target = self.s.get_incident(g.existing_incident_id)
                key = target["incident_fingerprint"]
            else:
                target = None
                key = incident_fingerprint(c.line_fingerprint for c in lines)
            with self._lock(key):
                target_active = target is not None and target["last_seen"] >= now - self.cfg.active_window_s
                if g.is_link and not target_active:
                    # Re-emergence: a fresh ticket, carrying the old analysis forward.
                    g = Grouping(line_ids=g.line_ids, existing_incident_id=g.existing_incident_id,
                                 slug=target["slug"], severity=target["severity"], confidence=target["confidence"],
                                 root_cause=target["root_cause"] or "", summary=target["summary"] or "",
                                 affected_files=json.loads(target["affected_files"] or "[]"),
                                 is_known_noop=bool(target["is_known_noop"]), noop_reason=target["noop_reason"])
                    key = incident_fingerprint(c.line_fingerprint for c in lines)
                    self.m.inc("reemergences")
                safety = self.s.find_active_incident(key, now, self.cfg.active_window_s)
                action, iid = link_or_create(g, target_active=target_active, safety_net_id=safety)
                if action == "link":
                    self.s.bump_incident(iid, new_occ, last)
                    self.s.attach_lines(g.line_ids, iid)
                    self.m.inc("incidents_linked")
                    continue
                muted = self.s.is_muted(key)
                status, reason, alert = initial_status(g, muted=muted, confidence_floor=self.cfg.confidence_floor)
                if g.is_benign and g.is_known_noop and not muted:
                    self.s.record_noop(key, g.noop_reason, now, max(1, new_occ))
                samples = [c.text for c in lines[:5]]
                iid = self.s.create_incident(key, g, rule=rule.name, now=now, first_seen=first, last_seen=last,
                                             occurrences=max(1, new_occ), status=status, samples=samples,
                                             triage_model=self.d.triage.model, status_reason=reason)
                self.s.attach_lines(g.line_ids, iid)
                self.m.inc("incidents_created", severity=g.severity)
                log.info("incident #%d created: [%s/%s] %s (%s)", iid, g.severity, g.confidence, g.slug, status)
                if status == Status.PENDING:
                    to_launch.append(iid)
                elif alert:
                    self.m.inc("fix_attempts", outcome=Status.SKIPPED)
                    self.send_report(iid)
        orphans = [c.id for c in candidates if c.id not in claimed]
        if orphans:
            self.s.mark_considered(orphans)
            self.m.inc("orphan_lines", len(orphans))
        for iid in to_launch:
            self.maybe_launch(iid)
        return to_launch

    # --- the gate before a fix attempt (§4D, §8) ------------------------------------------------
    def maybe_launch(self, iid: int, *, manual: bool = False) -> None:
        inc = self.s.get_incident(iid)
        now = self.clock()
        if not manual:
            recent = self.s.incidents_created_since(now - 3600)
            if recent > self.cfg.circuit_breaker_per_hour:
                self.m.inc("circuit_breaker_trips")
                self._alert_once("breaker", f"Circuit breaker open: {recent} incidents in the last hour",
                                 "Fix attempts are suspended (alert-only) until the rate drops. A flood usually "
                                 "means one upstream thing is on fire.")
                return self._not_attempted(iid, f"circuit breaker open ({recent} incidents in the last hour)")
            prior = self.s.prior_fix_for(inc["incident_fingerprint"], iid, now - 86400)
            if prior is not None and (not prior["pr_url"] or self.d.codehost.pr_is_open(prior["pr_url"])
                                      or (prior["attempt_finished_at"] or 0) >= now - 86400):
                where = prior["pr_url"] or f"incident #{prior['id']}'s drafted fix"
                return self._not_attempted(iid, f"this symptom already has a fix in flight: {where}",
                                           pr_url=prior["pr_url"], diff=prior["diff"])
        if not self.s.try_consume("fix", now, self.cfg.fix_hourly, self.cfg.fix_daily):
            self.m.inc("fix_budget_skips")
            return self._not_attempted(iid, "fix-attempt budget exhausted")
        self._submit(iid)

    def _not_attempted(self, iid: int, reason: str, **extra) -> None:
        fields = {"status_reason": reason}
        if extra.get("pr_url"):
            fields["pr_url"] = extra["pr_url"]
        if extra.get("diff"):
            fields["diff"] = extra["diff"]
        self.s.set_status(iid, Status.NOT_ATTEMPTED, **fields)
        self.m.inc("fix_attempts", outcome=Status.NOT_ATTEMPTED)
        log.info("incident #%d not attempted: %s", iid, reason)
        self.send_report(iid)

    def _submit(self, iid: int) -> None:
        if self.stopping.is_set():
            return                                     # stays pending; relaunched on next startup
        fut = self.executor.submit(self._fix_guarded, iid)
        self.futures.add(fut)
        fut.add_done_callback(self.futures.discard)

    # --- (E)–(H) the fix attempt -------------------------------------------------------------------
    def _fix_guarded(self, iid: int) -> None:
        try:
            self._fix(iid)
        except Exception as e:  # noqa: BLE001 - never lose an incident silently
            log.exception("fix attempt for incident #%d failed unexpectedly", iid)
            self.s.set_status(iid, Status.CRASHED, status_reason=f"orchestrator error: {type(e).__name__}: {e}",
                              attempt_finished_at=self.clock())
            self.m.inc("fix_attempts", outcome=Status.CRASHED)
            self.send_report(iid)

    def _fix(self, iid: int) -> None:
        inc = self.s.get_incident(iid)
        if inc is None or inc["status"] != Status.PENDING or self.stopping.is_set():
            return
        cfg = self.cfg
        ifp = inc["incident_fingerprint"]
        branch = self.s.recorded_branch(ifp) or bot_branch(inc["slug"], ifp)
        self.s.set_status(iid, Status.RUNNING, attempt_started_at=self.clock(), agent_model=self.d.agent.model,
                          bot_branch=branch)
        log.info("incident #%d: fix attempt started (branch %s)", iid, branch)
        sb = self.d.sandbox_factory()
        try:
            sb.materialize(getattr(self.d.agent, "sandbox_auth", self.d.auth))
            affected = json.loads(inc["affected_files"] or "[]")
            matched = match_suspected(affected, sb.tracked_files())
            unmatched = [f for f in affected if not match_suspected([f], matched)]
            prompt = prompts.patcher_prompt(
                repo=cfg.repo_name, severity=inc["severity"], root_cause=inc["root_cause"] or "",
                summary=inc["summary"] or "", samples=json.loads(inc["sample_lines"] or "[]")[:5],
                matched_files=matched, unmatched_files=unmatched, smoke=cfg.smoke_command,
                max_lines=cfg.max_fix_lines, max_files=cfg.max_fix_files)
            run = self.d.agent.attempt(prompt, sb)
            diff, commit_msg = sb.finalize()
            smoke_passed, smoke_out = None, ""
            clean_exit = run.exit_code == 0 and not run.hit_turn_budget and not run.hit_wall_clock
            if diff.strip() and clean_exit:
                smoke_passed, smoke_out = sb.run_smoke(cfg.smoke_command, cfg.smoke_timeout_s)
            scope = check_diff(diff, matched, max_lines=cfg.max_fix_lines, max_files=cfg.max_fix_files)
            status = classify_status(exit_code=run.exit_code, hit_turn_budget=run.hit_turn_budget,
                                     hit_wall_clock=run.hit_wall_clock, diff_empty=not diff.strip(),
                                     smoke_passed=smoke_passed, diff_check_ok=scope.ok,
                                     has_narrative=bool(run.narrative.strip()))
            fields = dict(diff=diff or None, narrative=run.narrative or None, agent_log=run.log,
                          smoke_result=None if smoke_passed is None else ("passed" if smoke_passed else "failed"),
                          smoke_output=smoke_out or None, tokens_in=run.tokens_in, tokens_out=run.tokens_out,
                          turns=run.turns, wall_clock_s=round(run.wall_clock_s, 1), cost_usd=run.cost_usd,
                          scope_reason=None if scope.ok or not diff.strip() else scope.reason)
            self.m.inc("llm_cost_usd", run.cost_usd, role="coding_agent")
            self.m.inc("llm_tokens", run.tokens_in, direction="in", role="coding_agent")
            self.m.inc("llm_tokens", run.tokens_out, direction="out", role="coding_agent")
            if status == Status.SCOPE_VIOLATION:
                self.m.inc("scope_creep_events")
                fields["pr_skip_reason"] = "the diff failed the orchestrator's scope check; nothing was pushed"
            elif status == Status.SUCCEEDED:
                fields.update(self._deliver(inc, branch, diff, sb.base_sha or "", commit_msg, run.narrative))
            else:
                fields["pr_skip_reason"] = f"no PR: fix status is {status}"
            self.s.set_status(iid, status, attempt_finished_at=self.clock(), **fields)
            self.m.inc("fix_attempts", outcome=status)
            log.info("incident #%d: fix attempt finished: %s", iid, status)
        finally:
            sb.cleanup()
        self.send_report(iid)

    def _deliver(self, inc, branch: str, diff: str, base_sha: str, commit_msg: str, narrative: str) -> dict:
        cfg = self.cfg
        if not should_open_pr(severity=inc["severity"], confidence=inc["confidence"], status=Status.SUCCEEDED,
                              auto_pr=cfg.auto_pr, confidence_floor=cfg.confidence_floor,
                              pr_min_severity=cfg.pr_min_severity, pr_min_confidence=cfg.pr_min_confidence):
            why = "auto-PR is off" if not cfg.auto_pr else \
                f"below the PR threshold (severity ≥ {cfg.pr_min_severity}, confidence ≥ {cfg.pr_min_confidence})"
            return {"pr_skip_reason": f"{why}; the tested diff is attached to this report"}
        host = self.d.codehost
        summary = inc["summary"] or inc["slug"]
        decision = decide(diff, summary, host, prefix="bot/", base=cfg.review_branch, own_branch=branch,
                          adjudicator=self.d.adjudicator,
                          budget_ok=lambda: self.s.try_consume("llm", self.clock(), cfg.llm_hourly, cfg.llm_daily),
                          on_llm_call=lambda: self.m.inc("adjudication_calls"))
        self.m.inc("dedup_actions", action=decision.action)
        title = f"fix({inc['slug']}): {commit_msg or summary}"[:120]
        body = (f"Automated draft fix from the watchdog for incident #{inc['id']} "
                f"[{inc['severity']}/{inc['confidence']}].\n\n**Summary:** {summary}\n\n"
                f"**Root-cause hypothesis:** {inc['root_cause']}\n\n**Smoke gate:** `{cfg.smoke_command}` passed.\n\n"
                f"### Agent narrative\n\n{narrative}\n\n---\nA human must review and merge this. "
                f"CI on bot branches gets no secrets until approved.")
        brief = f"**Incident #{inc['id']}** — {summary}\n\n```diff\n{diff[:6000]}\n```"
        try:
            dl = deliver(host=host, decision=decision, diff=diff, base_sha=base_sha, branch=branch,
                         expected_sha=self.s.last_pushed_sha(branch), title=title, body=body,
                         message=commit_msg or f"fix: {inc['slug']}", brief=brief)
        except PushRejected as e:
            self.m.inc("push_rejected")
            return {"pr_skip_reason": f"{e}. The diff is preserved in this report.",
                    "dedup_action": decision.action, "dedup_verdict": decision.verdict}
        except (CodeHostError, OSError) as e:
            self.m.inc("delivery_errors")
            log.error("delivery failed for incident #%s: %s", inc["id"], e)
            return {"pr_skip_reason": f"delivery to the code host failed: {e}", "dedup_action": decision.action,
                    "dedup_verdict": decision.verdict}
        if dl.pr_url:
            self.m.inc("prs", action=decision.action)
        out = {"pr_url": dl.pr_url, "pr_skip_reason": dl.pr_skip_reason, "dedup_action": dl.dedup_action,
               "dedup_verdict": decision.verdict}
        if dl.bot_branch_sha:
            out["bot_branch_sha"] = dl.bot_branch_sha
        return out

    # --- reports ----------------------------------------------------------------------------------
    def send_report(self, iid: int) -> None:
        inc = row_dict(self.s.get_incident(iid))
        if inc is None or inc.get("report_sent_at"):
            return
        rep = render_incident(inc, models={"triage": inc.get("triage_model") or self.d.triage.model,
                                           "coding_agent": inc.get("agent_model") or "-"},
                              cap_bytes=self.cfg.attachment_cap_bytes, repo=self.cfg.repo_name)
        ok, why = self.d.notifier.send(rep)
        if ok:
            self.s.set_fields(iid, report_sent_at=self.clock(), delivery_failed_at=None, delivery_failure_reason=None)
            self.m.inc("reports_sent")
        else:
            self.s.set_fields(iid, delivery_failed_at=self.clock(), delivery_failure_reason=why)
            self.m.inc("report_failures")
            log.error("REPORT DELIVERY FAILED for incident #%d: %s", iid, why)

    def _alert_once(self, kind: str, subject: str, body: str) -> None:
        hour = time.strftime("%Y%m%d%H", time.gmtime(self.clock()))
        key = f"alert:{kind}:{hour}"
        if self.s.meta_get(key):
            return
        ok, _ = self.d.notifier.send(Report(f"[watchdog][ALERT] {subject}", f"# {subject}\n\n{body}\n",
                                            f"<watchdog-alert-{kind}-{hour}@watchdog>"))
        if ok:
            self.s.meta_set(key, "1")

    # --- operator actions (§7) ----------------------------------------------------------------------
    def mute(self, iid: int, reason: str = "muted by operator") -> bool:
        inc = self.s.get_incident(iid)
        if inc is None:
            return False
        self.s.mute(inc["incident_fingerprint"], reason, self.clock())
        self.m.inc("mutes")
        return True

    def rerun(self, iid: int) -> tuple[bool, str]:
        inc = self.s.get_incident(iid)
        if inc is None:
            return False, "no such incident"
        if inc["status"] in (Status.PENDING, Status.RUNNING):
            return False, f"incident is {inc['status']}"
        if inc["severity"] == "noop":
            return False, "benign incidents are not fixed"
        self.s.set_status(iid, Status.PENDING, manual_rerun=1, report_sent_at=None, status_reason="manual re-run",
                          pr_url=None, pr_skip_reason=None, dedup_action=None, dedup_verdict=None, diff=None,
                          narrative=None, agent_log=None, smoke_result=None, smoke_output=None, scope_reason=None)
        self.maybe_launch(iid, manual=True)
        return True, "launched"

    def backfill(self, hours: float) -> tuple[bool, str]:
        if not self.backfill_lock.acquire(blocking=False):
            return False, "a backfill is already running"
        try:
            now = self.clock()
            total = 0
            for rule in self.cfg.rules:
                total += self.poll(rule, now - hours * 3600, now - self.cfg.poll_lag_s)
            return True, f"replayed {total} lines"
        finally:
            self.backfill_lock.release()

    def shutdown(self, grace_s: float) -> None:
        self.stopping.set()
        self.executor.shutdown(wait=False, cancel_futures=True)
        deadline = time.monotonic() + grace_s
        for fut in list(self.futures):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                fut.result(timeout=remaining)
            except Exception:  # noqa: BLE001
                pass
