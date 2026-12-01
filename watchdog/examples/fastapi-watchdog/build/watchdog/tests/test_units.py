"""Pure units: redaction, status classification, the gate, scope check, model-output validation."""
import pytest

from watchdog.models import Status, classify_status, is_actionable, should_open_pr
from watchdog.redact import Redactor
from watchdog.scope import check_diff, is_test_file, match_suspected
from watchdog.triage import validate_groupings


# --- redaction ---------------------------------------------------------------------------------
def test_redaction():
    r = Redactor()
    line = ("ERROR user alice@example.com Authorization: Bearer eyJhbGciOi.payloadpart.sig123456 "
            "url=https://bob:hunter2@db.example.invalid/x api_key=sk-ant-abcdefghijklmnopqrstuv password=letmein "
            "gh=ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123")
    out = r(line)
    for secret in ("alice@example.com", "eyJhbGciOi.payloadpart", "hunter2", "bob:", "sk-ant-abc", "letmein",
                   "ghp_ABCDEF"):
        assert secret not in out, (secret, out)
    assert "<EMAIL>" in out and "<REDACTED>" in out


def test_redaction_extra_patterns():
    r = Redactor([r"CUST-\d+"])
    assert r("order for CUST-12345 failed") == "order for <REDACTED> failed"


# --- status classification (Appendix E) ----------------------------------------------------------
@pytest.mark.parametrize("kw,expected", [
    (dict(exit_code=0, hit_turn_budget=True, hit_wall_clock=True), Status.TURNS_EXHAUSTED),
    (dict(exit_code=0, hit_wall_clock=True), Status.TIMED_OUT),
    (dict(exit_code=1), Status.CRASHED),
    (dict(exit_code=0, diff_empty=True, has_narrative=True), Status.DEFERRED),
    (dict(exit_code=0, diff_empty=True, has_narrative=False), Status.DIFF_EMPTY),
    (dict(exit_code=0, smoke_passed=False), Status.SMOKE_FAILED),
    (dict(exit_code=0, smoke_passed=True, diff_check_ok=False), Status.SCOPE_VIOLATION),
    (dict(exit_code=0, smoke_passed=False, diff_check_ok=False), Status.SMOKE_FAILED),
    (dict(exit_code=0, smoke_passed=True), Status.SUCCEEDED),
])
def test_classify(kw, expected):
    base = dict(exit_code=0, hit_turn_budget=False, hit_wall_clock=False, diff_empty=False, smoke_passed=True,
                diff_check_ok=True, has_narrative=True)
    base.update(kw)
    assert classify_status(**base) == expected


def test_gate():
    assert is_actionable("medium", "medium")
    assert is_actionable("high", "high")
    assert not is_actionable("noop", "high")
    assert not is_actionable("high", "low")
    assert is_actionable("low", "low", confidence_floor="low")
    kw = dict(severity="high", confidence="high", confidence_floor="medium")
    assert should_open_pr(status="succeeded", auto_pr=True, **kw)
    assert not should_open_pr(status="succeeded", auto_pr=False, **kw)
    assert not should_open_pr(status="smoke_failed", auto_pr=True, **kw)
    assert not should_open_pr(status="succeeded", auto_pr=True, severity="low", confidence="high",
                              confidence_floor="medium", pr_min_severity="medium")


# --- scope (§4F) ---------------------------------------------------------------------------------
def _diff(path, add=1, rem=1):
    body = "".join(f"-old{i}\n" for i in range(rem)) + "".join(f"+new{i}\n" for i in range(add))
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1,{rem} +1,{add} @@\n{body}"


def test_match_suspected():
    files = ["app/main.py", "app/loki_logging.py", "app/tests/test_main.py", "README.md"]
    assert match_suspected(["/srv/app/main.py", "./app/loki_logging.py", "nope.py", ""], files) == \
        ["app/main.py", "app/loki_logging.py"]
    assert match_suspected(["main.py"], files) == ["app/main.py"]


def test_scope_check():
    m = ["app/main.py"]
    assert check_diff(_diff("app/main.py", 5, 2), m, max_lines=30, max_files=2).ok
    assert check_diff(_diff("app/main.py") + _diff("app/tests/test_main.py", 50, 0), m, max_lines=30,
                      max_files=2).ok                                   # tests don't count
    assert check_diff(_diff("app/other.py"), m, max_lines=30, max_files=2).ok   # same directory
    r = check_diff(_diff("lib/elsewhere.py"), m, max_lines=30, max_files=2)
    assert not r.ok and "outside the allowed scope" in r.reason
    r = check_diff(_diff("app/main.py", 31, 0), m, max_lines=30, max_files=2)
    assert not r.ok and "31 non-test lines" in r.reason
    r = check_diff(_diff("app/main.py") + _diff("requirements.txt"), m, max_lines=30, max_files=2)
    assert not r.ok and "CI/build" in r.reason
    r = check_diff(_diff(".github/workflows/ci.yml"), [], max_lines=30, max_files=2)
    assert not r.ok
    r = check_diff(_diff("a.py") + _diff("b.py") + _diff("c.py"), [], max_lines=30, max_files=2)
    assert not r.ok and "3 non-test files" in r.reason
    assert check_diff(_diff("x/y.py"), [], max_lines=30, max_files=2).ok   # no match -> path check off
    assert is_test_file("app/tests/helpers.py") and is_test_file("pkg/foo_test.go") and not is_test_file("app/x.py")


# --- model-output validation ------------------------------------------------------------------------
def test_validate_groupings_drops_and_counts():
    raw = {"groupings": [
        {"line_ids": [1, 2], "existing_incident_id": None, "slug": "Missing Key", "severity": "high",
         "confidence": "high", "root_cause": "rc", "affected_files": ["app/main.py"], "summary": "s",
         "is_known_noop": False, "noop_reason": None},
        {"line_ids": [3], "existing_incident_id": 99},                 # unknown incident
        {"line_ids": [42], "existing_incident_id": None, "slug": "x"},  # unknown line
        {"line_ids": [], "existing_incident_id": None},                 # malformed
        {"line_ids": [3], "existing_incident_id": 7},                   # valid link
        {"line_ids": [1], "existing_incident_id": 7},                   # already claimed
    ]}
    gs, dropped = validate_groupings(raw, {1, 2, 3}, {7})
    assert [g.line_ids for g in gs] == [[1, 2], [3]]
    assert gs[0].slug == "missing-key" and not gs[0].is_link and gs[1].is_link
    assert dropped == {"unknown_incident_id": 1, "unknown_line_id": 1, "malformed": 1, "duplicate_claim": 1}


def test_validate_groupings_garbage():
    gs, dropped = validate_groupings({"nope": 1}, {1}, set())
    assert gs == [] and dropped["malformed"] == 1
    gs, _ = validate_groupings({"groupings": [{"line_ids": [1], "existing_incident_id": None,
                                               "severity": "catastrophic", "confidence": "???"}]}, {1}, set())
    assert gs[0].severity == "low" and gs[0].confidence == "low"


def test_ingest_cap_keeps_traceback_tail():
    from watchdog.store import cap_text
    tb = "ERROR unhandled\n" + "  File \"/lib/x.py\", line 1, in f\n" * 500 + "KeyError: 'k'"
    out = cap_text(tb, 4000)
    assert len(out) < 4100 and out.startswith("ERROR unhandled") and out.endswith("KeyError: 'k'")
