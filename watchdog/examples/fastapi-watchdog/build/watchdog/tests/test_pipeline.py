"""Functional tests: the real pipeline + real SQLite, every slow collaborator faked (§14)."""
from watchdog.models import AgentRun, Status
from watchdog.tests.fakes import (RULE, FakeAdjudicator, FakeAgent, FakeCodeHost, FakeSandbox, counts, err,
                                  everything_new, link_all_or_new, make, new_incident)

DIFF = """diff --git a/app/main.py b/app/main.py
--- a/app/main.py
+++ b/app/main.py
@@ -1,1 +1,3 @@
-    return {"key": key, "value": STORE[key]}
+    if key not in STORE:
+        raise HTTPException(status_code=404)
+    return {"key": key, "value": STORE[key]}
"""


def poll(wd, clock, lines, advance=60):
    wd.d.logstore.lines.extend(lines)
    since = clock.t - advance
    wd.poll(RULE, since, clock.t)


def test_cluster_create_fix_report(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new(), sandbox=lambda: FakeSandbox(diff=DIFF))
    poll(wd, clock, [err(clock.t - 30, "order-99"), err(clock.t - 20, "user-7"), err(clock.t - 10, "order-99")])
    s = wd.s
    assert counts(s, "SELECT COUNT(*) FROM incidents") == 1
    inc = s.get_incident(1)
    assert inc["status"] == Status.SUCCEEDED and inc["occurrences"] == 3
    assert inc["pr_skip_reason"].startswith("auto-PR is off")
    assert inc["bot_branch"].startswith("bot/missing-key-500-")
    # exactly one report, with the diff attached
    assert len(wd.d.notifier.sent) == 1
    rep = wd.d.notifier.sent[0]
    assert "succeeded" in rep.subject and "raise HTTPException" in rep.body
    # the patcher prompt carried the incident inline + the shared smoke command
    p = wd.d.agent.prompts[0]
    assert "<INCIDENT_DATA>" in p and "KeyError" in p and wd.cfg.smoke_command in p and "app/main.py" in p
    assert counts(s, "SELECT COUNT(*) FROM log_lines WHERE last_clustered IS NULL") == 0
    assert wd.sandboxes[0].cleaned


def test_no_candidates_no_model_call(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new())
    poll(wd, clock, [])
    assert wd.d.triage.calls == []


def test_recurrence_fast_path_skips_model(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new(), sandbox=lambda: FakeSandbox(diff=DIFF))
    poll(wd, clock, [err(clock.t - 10)])
    clock.t += 120
    poll(wd, clock, [err(clock.t - 10), err(clock.t - 5)])
    assert len(wd.d.triage.calls) == 1
    assert wd.s.get_incident(1)["occurrences"] == 3
    assert counts(wd.s, "SELECT COUNT(*) FROM incidents") == 1
    assert len(wd.d.notifier.sent) == 1          # a recurrence is not news


def test_link_to_active_incident_across_polls(tmp_path):
    wd, clock = make(tmp_path, responder=link_all_or_new(), sandbox=lambda: FakeSandbox(diff=DIFF))
    poll(wd, clock, [err(clock.t - 10, "a-1")])
    clock.t += 120
    # a differently-shaped line (different fingerprint) the model links to the active incident
    from watchdog.models import LogLine
    poll(wd, clock, [LogLine(clock.t - 5, "ERROR kvstore KeyError: 'zzz' while reading STORE", {})])
    assert counts(wd.s, "SELECT COUNT(*) FROM incidents") == 1
    assert wd.d.triage.calls[1][1][0].id == 1   # the active incident was surfaced in the prompt
    assert wd.m.get("incidents_linked") == 1


def test_link_target_aged_out_falls_through_to_new(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new(), sandbox=lambda: FakeSandbox(diff=DIFF))
    poll(wd, clock, [err(clock.t - 10)])
    from watchdog.models import Grouping
    from watchdog.store import Store  # noqa: F401
    clock.t += 2 * 3600                                   # incident #1 is dormant now
    wd.d.logstore.lines.append(err(clock.t - 5))
    wd.s.ingest(RULE.name, [err(clock.t - 5)], wd.cfg.time_bucket_s)
    cands = wd.s.candidates(RULE.name, 200)
    assert cands, "a dormant incident's line is a candidate again"
    # the model (with a stale snapshot) links to #1 anyway
    wd.dispatch(RULE, [Grouping(line_ids=[c.id for c in cands], existing_incident_id=1)], cands, clock.t)
    assert counts(wd.s, "SELECT COUNT(*) FROM incidents") == 2
    inc2 = wd.s.get_incident(2)
    assert inc2["slug"] == "missing-key-500" and inc2["status"] == Status.NOT_ATTEMPTED  # fix already drafted <24h
    assert len(wd.d.notifier.sent) == 2           # re-emergence is a fresh ticket + report


def test_safety_net_merges_race(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new(), sandbox=lambda: FakeSandbox(diff=DIFF))
    poll(wd, clock, [err(clock.t - 10)])
    # second poll: model fails to link and says "new" for the same symptom (a re-ingested bucket row)
    from watchdog.models import Grouping
    wd.s.ingest(RULE.name, [err(clock.t - 1)], wd.cfg.time_bucket_s)
    wd.s._x("UPDATE log_lines SET incident_id = NULL")   # defeat the fast path to simulate the race
    cands = wd.s.candidates(RULE.name, 200)
    g = Grouping(**{k: v for k, v in new_incident([c.id for c in cands]).items()})
    wd.dispatch(RULE, [g], cands, clock.t)
    assert counts(wd.s, "SELECT COUNT(*) FROM incidents") == 1


def test_benign_and_orphans(tmp_path):
    def responder(cands, actives):
        return {"groupings": [new_incident([cands[0].id], slug="client-disconnect", severity="noop",
                                           confidence="high", noop=True)]}
    wd, clock = make(tmp_path, responder=responder)
    from watchdog.models import LogLine
    poll(wd, clock, [LogLine(clock.t - 9, "WARNING client disconnected early", {}),
                     LogLine(clock.t - 8, "ERROR something unclear", {})])
    inc = wd.s.get_incident(1)
    assert inc["severity"] == "noop" and inc["status"] == Status.SKIPPED
    assert wd.d.notifier.sent == []                                  # benign: no alert
    assert counts(wd.s, "SELECT COUNT(*) FROM known_noop_patterns WHERE muted_at IS NULL") == 1
    assert counts(wd.s, "SELECT COUNT(*) FROM log_lines WHERE orphaned = 1") == 1
    # the orphan recurs in the same bucket: stamped without a model call
    clock.t += 60
    poll(wd, clock, [LogLine(clock.t - 5, "ERROR something unclear", {})])
    assert len(wd.d.triage.calls) == 1
    # a benign verdict suppresses nothing once its incident goes dormant
    clock.t += 2 * 3600
    poll(wd, clock, [LogLine(clock.t - 5, "WARNING client disconnected early", {})])
    assert len(wd.d.triage.calls) == 2


def test_mute_suppresses_without_model(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new(severity="low", confidence="low"))
    poll(wd, clock, [err(clock.t - 10)])
    assert wd.mute(1)
    clock.t += 3 * 3600                                               # long after it went dormant
    poll(wd, clock, [err(clock.t - 10)])
    assert len(wd.d.triage.calls) == 1
    assert counts(wd.s, "SELECT COUNT(*) FROM log_lines WHERE noop_pattern IS NOT NULL") >= 1


def test_low_confidence_is_alert_only(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new(confidence="low"))
    poll(wd, clock, [err(clock.t - 10)])
    assert wd.s.get_incident(1)["status"] == Status.SKIPPED
    assert wd.sandboxes == [] and len(wd.d.notifier.sent) == 1


def test_llm_budget_skip_retries_later(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new(), sandbox=lambda: FakeSandbox(diff=DIFF), llm_hourly=0)
    poll(wd, clock, [err(clock.t - 10)])
    assert wd.d.triage.calls == [] and wd.m.get("llm_budget_skips", rule="kvstore") == 1
    assert any("budget" in r.subject for r in wd.d.notifier.sent)         # alerted
    wd.cfg.llm_hourly = 10
    clock.t += 60
    poll(wd, clock, [])                                                    # quiet window: still retried
    assert len(wd.d.triage.calls) == 1 and counts(wd.s, "SELECT COUNT(*) FROM incidents") == 1


def test_circuit_breaker(tmp_path):
    wd, clock = make(tmp_path, responder=lambda c, a: {"groupings": [
        new_incident([x.id], slug=f"bug-{x.id}") for x in c]}, circuit_breaker_per_hour=2,
        sandbox=lambda: FakeSandbox(diff=DIFF))
    from watchdog.models import LogLine
    poll(wd, clock, [LogLine(clock.t - 10 + i, f"ERROR distinct failure kind {chr(65 + i)}", {}) for i in range(4)])
    statuses = [wd.s.get_incident(i)["status"] for i in range(1, 5)]
    assert statuses.count(Status.NOT_ATTEMPTED) >= 1
    assert any("Circuit breaker" in r.subject for r in wd.d.notifier.sent)


def test_replay_is_idempotent(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new(), sandbox=lambda: FakeSandbox(diff=DIFF))
    lines = [err(clock.t - 30), err(clock.t - 20, "x-1")]
    poll(wd, clock, lines)
    wd.poll(RULE, clock.t - 60, clock.t)                                   # replay the same window
    assert counts(wd.s, "SELECT COUNT(*) FROM incidents") == 1
    assert len(wd.d.triage.calls) == 1 and len(wd.d.notifier.sent) == 1


def test_redaction_before_store_prompt_report(tmp_path):
    from watchdog.models import LogLine
    secret_line = "ERROR login failed for alice@example.com with Authorization: Bearer abcdefghijklmnop123"
    wd, clock = make(tmp_path, responder=everything_new(severity="medium", confidence="medium"),
                     sandbox=lambda: FakeSandbox(diff=DIFF))
    poll(wd, clock, [LogLine(clock.t - 5, secret_line, {"user": "alice@example.com"})])
    stored = " ".join(str(tuple(r)) for r in wd.s._q("SELECT * FROM log_lines"))
    stored += " ".join(str(tuple(r)) for r in wd.s._q("SELECT * FROM incidents"))
    prompt_in = str(wd.d.triage.calls[0][0])
    report = wd.d.notifier.sent[0].body
    for blob in (stored, prompt_in, report, wd.d.agent.prompts[0]):
        assert "alice@example.com" not in blob and "abcdefghijklmnop123" not in blob


# --- sandbox-result interpretation (§14) -----------------------------------------------------------
def run_fix(tmp_path, *, diff="", smoke=(True, "ok"), run=None, files=("app/main.py",)):
    wd, clock = make(tmp_path, responder=everything_new(files=files),
                     agent=FakeAgent(run or AgentRun(exit_code=0, narrative="done", turns=2)),
                     sandbox=lambda: FakeSandbox(diff=diff, smoke=smoke))
    poll(wd, clock, [err(clock.t - 5)])
    return wd, wd.s.get_incident(1)


def test_result_succeeded(tmp_path):
    _, inc = run_fix(tmp_path, diff=DIFF)
    assert inc["status"] == Status.SUCCEEDED and inc["smoke_result"] == "passed"


def test_result_smoke_failed(tmp_path):
    wd, inc = run_fix(tmp_path, diff=DIFF, smoke=(False, "1 failed"))
    assert inc["status"] == Status.SMOKE_FAILED and "1 failed" in wd.d.notifier.sent[0].body


def test_result_deferred(tmp_path):
    wd, inc = run_fix(tmp_path, run=AgentRun(exit_code=0, narrative="Too big: needs a schema migration."))
    assert inc["status"] == Status.DEFERRED and wd.sandboxes[0].smoke_runs == 0
    assert "schema migration" in wd.d.notifier.sent[0].body


def test_result_diff_empty(tmp_path):
    _, inc = run_fix(tmp_path, run=AgentRun(exit_code=0, narrative=""))
    assert inc["status"] == Status.DIFF_EMPTY


def test_result_crashed_timeout_turns(tmp_path):
    _, inc = run_fix(tmp_path / "a", run=AgentRun(exit_code=1))
    assert inc["status"] == Status.CRASHED
    _, inc = run_fix(tmp_path / "b", diff=DIFF, run=AgentRun(exit_code=-9, hit_wall_clock=True))
    assert inc["status"] == Status.TIMED_OUT
    _, inc = run_fix(tmp_path / "c", diff=DIFF, run=AgentRun(exit_code=1, hit_turn_budget=True))
    assert inc["status"] == Status.TURNS_EXHAUSTED


def test_result_scope_violation(tmp_path):
    wide = DIFF.replace("app/main.py", "lib/elsewhere.py")
    wd, inc = run_fix(tmp_path, diff=wide)
    assert inc["status"] == Status.SCOPE_VIOLATION and "outside the allowed scope" in inc["scope_reason"]
    assert wd.m.get("scope_creep_events") == 1


# --- restart safety ---------------------------------------------------------------------------------
def test_restart_abandons_running_and_reports_once(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new(confidence="low"))
    poll(wd, clock, [err(clock.t - 5)])
    wd.s.set_status(1, Status.RUNNING, report_sent_at=None)
    wd.d.notifier.sent.clear()
    wd.startup()
    wd.startup()
    assert wd.s.get_incident(1)["status"] == Status.ABANDONED
    assert len(wd.d.notifier.sent) == 1 and "abandoned" in wd.d.notifier.sent[0].subject


def test_resume_logic(tmp_path):
    wd, clock = make(tmp_path, max_backfill_s=7200, cold_backfill_s=0)
    assert wd.resume_point(RULE, clock.t) == clock.t                     # cold start: now
    wd.s.save_resume(RULE.name, clock.t - 600)
    assert wd.resume_point(RULE, clock.t) == clock.t - 600               # warm: bridge
    wd.s.save_resume(RULE.name, clock.t - 86400)
    assert wd.resume_point(RULE, clock.t) == clock.t - 7200              # capped
    wd2, c2 = make(tmp_path / "x", cold_backfill_s=3600)
    assert wd2.resume_point(RULE, c2.t) == c2.t - 3600                    # cold with backfill


def test_report_delivery_failure_is_recorded(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new(confidence="low"))
    wd.d.notifier.fail = True
    poll(wd, clock, [err(clock.t - 5)])
    inc = wd.s.get_incident(1)
    assert inc["report_sent_at"] is None and inc["delivery_failure_reason"] == "smtp down"


def test_manual_rerun_bypasses_gate(tmp_path):
    wd, clock = make(tmp_path, responder=everything_new(confidence="low"), sandbox=lambda: FakeSandbox(diff=DIFF))
    poll(wd, clock, [err(clock.t - 5)])
    assert wd.s.get_incident(1)["status"] == Status.SKIPPED
    ok, _ = wd.rerun(1)
    assert ok and wd.s.get_incident(1)["status"] == Status.SUCCEEDED
    assert len(wd.d.notifier.sent) == 2


# --- PR delivery + remedy dedup (§4G/H, §6.3) -------------------------------------------------------
def pr_setup(tmp_path, host=None, verdict="unrelated"):
    host = host or FakeCodeHost()
    wd, clock = make(tmp_path, responder=everything_new(), sandbox=lambda: FakeSandbox(diff=DIFF), host=host,
                     adjudicator=FakeAdjudicator(verdict), auto_pr=True)
    return wd, clock, host


def test_pr_opened_new(tmp_path):
    wd, clock, host = pr_setup(tmp_path)
    poll(wd, clock, [err(clock.t - 5)])
    inc = wd.s.get_incident(1)
    assert inc["pr_url"] == "https://code/pr/1" and inc["dedup_action"] == "new"
    assert host.pushes == [(inc["bot_branch"], None)] and inc["bot_branch_sha"] == "sha0001"
    assert "https://code/pr/1" in wd.d.notifier.sent[0].body


def test_pr_duplicate_by_hash(tmp_path):
    host = FakeCodeHost()
    host.add_pr("bot/other-fix-12345678", DIFF.replace("    ", "  "))            # same fix, reindented
    wd, clock, _ = pr_setup(tmp_path, host)
    poll(wd, clock, [err(clock.t - 5)])
    inc = wd.s.get_incident(1)
    assert inc["dedup_action"] == "duplicate" and inc["pr_url"] == "https://code/pr/1"
    assert host.pushes == [] and len(host.prs) == 1 and host.comments
    assert wd.d.adjudicator.calls == 0


def test_pr_supersede_posts_brief_no_force_push(tmp_path):
    host = FakeCodeHost()
    host.add_pr("bot/older-fix-12345678", DIFF.replace("404", "400"))
    wd, clock, _ = pr_setup(tmp_path, host, verdict="supersedes")
    poll(wd, clock, [err(clock.t - 5)])
    inc = wd.s.get_incident(1)
    assert inc["dedup_action"] == "supersede" and inc["pr_url"] == "https://code/pr/1"
    assert len(host.prs) == 1 and "Merge brief" in host.comments[0][1]
    assert "bot/older-fix-12345678" not in host.branches                        # old branch untouched


def test_pr_complementary_cross_links(tmp_path):
    host = FakeCodeHost()
    host.add_pr("bot/other-bug-12345678", DIFF.replace("404", "400"))
    wd, clock, _ = pr_setup(tmp_path, host, verdict="complementary")
    poll(wd, clock, [err(clock.t - 5)])
    inc = wd.s.get_incident(1)
    assert inc["dedup_action"] == "complementary" and inc["pr_url"] == "https://code/pr/2"
    assert {c[0] for c in host.comments} == {1, 2}


def test_pr_dedup_fails_open(tmp_path):
    host = FakeCodeHost()
    host.add_pr("bot/other-bug-12345678", DIFF.replace("404", "400"))
    wd, clock, _ = pr_setup(tmp_path, host, verdict="boom")
    poll(wd, clock, [err(clock.t - 5)])
    assert wd.s.get_incident(1)["pr_url"] == "https://code/pr/2"
    host2 = FakeCodeHost()
    host2.fail_list = True
    wd2, c2, _ = pr_setup(tmp_path / "b", host2)
    poll(wd2, c2, [err(c2.t - 5)])
    assert wd2.s.get_incident(1)["pr_url"] == "https://code/pr/1"


def test_refuses_to_overwrite_moved_branch(tmp_path):
    from watchdog.fingerprint import bot_branch, incident_fingerprint, line_fingerprint
    host = FakeCodeHost()
    ifp = incident_fingerprint([line_fingerprint(err(0).text)])
    host.branches[bot_branch("missing-key-500", ifp)] = "human-commit"
    wd, clock, _ = pr_setup(tmp_path, host)
    poll(wd, clock, [err(clock.t - 5)])
    inc = wd.s.get_incident(1)
    assert inc["status"] == Status.SUCCEEDED and inc["pr_url"] is None
    assert "not overwriting" in inc["pr_skip_reason"] and inc["diff"]
    assert host.branches[inc["bot_branch"]] == "human-commit"


def test_cas_update_of_own_branch(tmp_path):
    wd, clock, host = pr_setup(tmp_path)
    poll(wd, clock, [err(clock.t - 5)])
    host.prs[0]["state"] = "closed"
    ok, _ = wd.rerun(1)
    inc = wd.s.get_incident(1)
    assert ok and host.pushes[-1] == (inc["bot_branch"], "sha0001") and inc["bot_branch_sha"] == "sha0002"
