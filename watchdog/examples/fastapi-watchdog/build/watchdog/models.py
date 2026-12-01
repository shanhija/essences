"""Data shapes (Appendix A) and the status taxonomy / gate (§11, Appendix E)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class Status:
    SUCCEEDED = "succeeded"
    DEFERRED = "deferred"
    SMOKE_FAILED = "smoke_failed"
    SCOPE_VIOLATION = "scope_violation"
    DIFF_EMPTY = "diff_empty"
    TIMED_OUT = "timed_out"
    TURNS_EXHAUSTED = "turns_exhausted"
    CRASHED = "crashed"
    SKIPPED = "skipped"
    PENDING = "pending"
    RUNNING = "running"
    ABANDONED = "abandoned"
    NOT_ATTEMPTED = "not_attempted"

    FINAL = {SUCCEEDED, DEFERRED, SMOKE_FAILED, SCOPE_VIOLATION, DIFF_EMPTY, TIMED_OUT,
             TURNS_EXHAUSTED, CRASHED, SKIPPED, ABANDONED, NOT_ATTEMPTED}


SEVERITIES = ("noop", "low", "medium", "high")
CONFIDENCES = ("low", "medium", "high")


@dataclass
class LogLine:
    ts: float                      # epoch seconds
    text: str
    labels: dict[str, str] = field(default_factory=dict)


@dataclass
class Candidate:
    id: int
    line_fingerprint: str
    text: str
    labels: dict[str, str]
    occurrences: int
    new_occurrences: int = 0
    last_seen: float = 0.0
    first_seen: float = 0.0


@dataclass
class ActiveIncident:
    id: int
    slug: str
    severity: str
    summary: str
    samples: list[str]


@dataclass
class Grouping:
    line_ids: list[int]
    existing_incident_id: int | None
    slug: str = ""
    severity: str = "low"
    confidence: str = "low"
    root_cause: str = ""
    affected_files: list[str] = field(default_factory=list)
    summary: str = ""
    is_known_noop: bool = False
    noop_reason: str | None = None

    @property
    def is_link(self) -> bool:
        return self.existing_incident_id is not None

    @property
    def is_benign(self) -> bool:
        return self.severity == "noop"


@dataclass
class AgentRun:
    """What the coding-agent adapter observed (before the orchestrator's checks)."""
    exit_code: int
    hit_turn_budget: bool = False
    hit_wall_clock: bool = False
    narrative: str = ""
    log: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    turns: int = 0
    wall_clock_s: float = 0.0
    cost_usd: float = 0.0


@dataclass
class FixResult:
    status: str
    diff: str = ""
    smoke_passed: bool | None = None
    smoke_output: str = ""
    narrative: str = ""
    agent_log: str = ""
    scope_reason: str | None = None
    commit_message: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    turns: int = 0
    wall_clock_s: float = 0.0
    cost_usd: float = 0.0


def classify_status(*, exit_code: int, hit_turn_budget: bool, hit_wall_clock: bool, diff_empty: bool,
                    smoke_passed: bool | None, diff_check_ok: bool, has_narrative: bool) -> str:
    """Appendix E, order matters."""
    if hit_turn_budget:
        return Status.TURNS_EXHAUSTED
    if hit_wall_clock:
        return Status.TIMED_OUT
    if exit_code != 0:
        return Status.CRASHED
    if diff_empty:
        return Status.DEFERRED if has_narrative else Status.DIFF_EMPTY
    if not smoke_passed:
        return Status.SMOKE_FAILED
    if not diff_check_ok:
        return Status.SCOPE_VIOLATION
    return Status.SUCCEEDED


def is_actionable(severity: str, confidence: str, confidence_floor: str = "medium") -> bool:
    if severity == "noop" or severity not in SEVERITIES:
        return False
    if confidence not in CONFIDENCES:
        return False
    return CONFIDENCES.index(confidence) >= CONFIDENCES.index(confidence_floor)


def should_open_pr(*, severity: str, confidence: str, status: str, auto_pr: bool, confidence_floor: str,
                   pr_min_severity: str = "low", pr_min_confidence: str = "medium") -> bool:
    return (is_actionable(severity, confidence, confidence_floor)
            and status == Status.SUCCEEDED and auto_pr
            and SEVERITIES.index(severity) >= SEVERITIES.index(pr_min_severity)
            and CONFIDENCES.index(confidence) >= CONFIDENCES.index(pr_min_confidence))


def row_get(row: Any, key: str, default=None):
    try:
        v = row[key]
    except (KeyError, IndexError):
        return default
    return default if v is None else v
