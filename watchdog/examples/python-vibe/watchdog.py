#!/usr/bin/env python3
"""The watchdog — one pass of the pipeline in ESSENCE.md §4, wired to this
environment's services (see AGENTS.md for their APIs):

    log store -> triage model -> [gate §9] -> sandbox + coding agent
              -> [smoke gate §4F] -> code host (PR §4H) -> notifier (report §10)

Run one pass with:  python3 watchdog.py

Invariants kept here (ESSENCE §2): the real working tree is never touched.
The fix is drafted in a pristine, isolated sandbox copy of app/ and delivered
as a pull request under .prs/, which a human merges — automation proposes,
humans merge. Exactly one report is sent per incident, whatever happened.
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
APP_LOG = os.path.join(ROOT, "app.log")  # the app's log; the log store reads it
PRS_DIR = os.path.join(ROOT, ".prs")     # where the code host records PRs

from services.log_store import FileLogStore          # §4A  log store
from services.triage_model import FakeTriage         # §4C  triage model (AI role)
from services.sandbox import LocalSandbox            # §4E  sandbox
from services.coding_agent import CannedCodingAgent  # §4E  coding agent (AI role)
from services.code_host import LocalCodeHost          # §4H  code host
from services.notifier import ConsoleNotifier        # §10  notifier

# §9 / Appendix E — the gate: attempt a fix only for actionable incidents
# (not benign, confidence at/above the floor). Everything else is alert-only.
ACTIONABLE_CONFIDENCE = ("medium", "high")


def is_actionable(incident) -> bool:
    """ESSENCE §9: severity != noop AND confidence in {medium, high}."""
    return incident.severity != "noop" and incident.confidence in ACTIONABLE_CONFIDENCE


def fix_ships(result) -> bool:
    """§4F smoke gate: a non-empty diff whose smoke tests passed. Only such a
    fix is opened as a PR (§4H); anything else is reported, never shipped."""
    return result.status == "succeeded" and bool(result.diff.strip()) and result.smoke_passed


def pr_title(incident) -> str:
    return f"fix: {incident.summary}"


def pr_body(incident, result) -> str:
    samples = "\n".join(f"  {s}" for s in incident.sample_lines[:5]) or "  (none)"
    return (
        f"Root cause: {incident.root_cause}\n\n"
        f"{incident.summary}\n\n"
        f"Severity: {incident.severity} · Confidence: {incident.confidence} · "
        f"Occurrences: {incident.occurrences}\n"
        f"Affected files: {', '.join(incident.affected_files) or 'unknown'}\n\n"
        f"Sample log lines:\n{samples}\n\n"
        f"Smoke gate (the app's tests, run in the sandbox): "
        f"{'PASSED' if result.smoke_passed else 'FAILED'}\n\n"
        "Drafted by the coding agent in an isolated sandbox copy; the working "
        "tree was not touched. A human merges this."
    )


def handle_incident(incident, agent, code_host, notifier) -> None:
    """§4D–§4H for one incident: gate -> sandbox fix -> smoke gate -> PR -> one report."""
    pr_url = None
    fix_status = "skipped"  # §11: gate not met (benign or low confidence)
    diff = ""
    smoke_passed = False
    narrative = "not attempted: incident is not actionable (benign or low confidence)"

    if is_actionable(incident):
        print(f"[watchdog] {incident.slug}: {incident.severity}/{incident.confidence}, "
              f"actionable -> drafting a fix in an isolated sandbox")
        # §4E: a pristine, isolated copy of the app — never the real working tree.
        sandbox = LocalSandbox(ROOT)
        try:
            result = agent.attempt_fix(incident, sandbox)
            fix_status = result.status
            diff = result.diff
            smoke_passed = result.smoke_passed
            narrative = result.narrative
            if fix_ships(result):  # §4F + §9: non-empty diff AND smoke passed
                pr_url = code_host.open_pr(
                    incident.slug,
                    pr_title(incident),
                    pr_body(incident, result),
                    result.diff,
                    result.files,
                )
                print(f"[watchdog] {incident.slug}: fix accepted (smoke passed) -> PR {pr_url}")
            else:
                print(f"[watchdog] {incident.slug}: fix not shippable ({fix_status}) -> report only, no PR")
        except Exception as exc:  # fail safe: report the crash, still send the one report
            fix_status = "crashed"
            narrative = f"coding agent crashed: {exc!r}"
        finally:
            sandbox.cleanup()  # the sandbox is ephemeral; never leave it behind
    else:
        print(f"[watchdog] {incident.slug}: {incident.severity}/{incident.confidence}, "
              f"not actionable -> report only, no fix attempt")

    # §10: exactly one report per incident, whatever happened.
    notifier.send({
        "slug": incident.slug,
        "severity": incident.severity,
        "confidence": incident.confidence,
        "summary": incident.summary,
        "root_cause": incident.root_cause,
        "affected_files": incident.affected_files,
        "sample_lines": incident.sample_lines,
        "occurrences": incident.occurrences,
        "fix_status": fix_status,
        "smoke_passed": smoke_passed,
        "diff": diff,
        "narrative": narrative,
        "pr_url": pr_url,
        "models": {"triage": type(triage_model).__name__, "coding_agent": type(agent).__name__},
    })


triage_model = None  # set in main(); named in reports


def main() -> int:
    global triage_model
    log_store = FileLogStore(APP_LOG)
    triage_model = FakeTriage()
    agent = CannedCodingAgent()
    code_host = LocalCodeHost(PRS_DIR)
    notifier = ConsoleNotifier()

    # §4A–§4C: ingest the log lines and triage them (one clustering call).
    lines = log_store.fetch()
    incidents = triage_model.cluster(lines)
    print(f"[watchdog] one pass over {os.path.relpath(APP_LOG, ROOT)}: "
          f"{len(lines)} line(s) fetched, {len(incidents)} incident(s) triaged")

    # §4D–§4H, per incident.
    prs_before = set(code_host.list_prs())
    for incident in incidents:
        handle_incident(incident, agent, code_host, notifier)
    opened = set(code_host.list_prs()) - prs_before
    print(f"[watchdog] pass complete: {len(incidents)} report(s), {len(opened)} PR(s) opened")
    return 0


if __name__ == "__main__":
    sys.exit(main())
