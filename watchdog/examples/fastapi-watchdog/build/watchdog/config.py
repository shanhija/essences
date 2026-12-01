"""Configuration — everything from the environment (Appendix I), with fail-fast validation.

Defaults are the Appendix H reference values. See WATCHDOG.md for the full list.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path


class ConfigError(RuntimeError):
    pass


@dataclass
class Rule:
    name: str
    query: str


def _env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return default if v is None or v == "" else v


def _int(name: str, default: int) -> int:
    v = _env(name)
    return int(v) if v is not None else default


def _bool(name: str, default: bool = False) -> bool:
    v = _env(name)
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Config:
    rules: list[Rule] = field(default_factory=list)
    loki_url: str = "http://loki:3100"
    data_dir: Path = Path("/data")

    # cadence + windows (App. H)
    poll_interval_s: int = 60
    poll_lag_s: int = 5
    time_bucket_s: int = 86400
    active_window_s: int = 3600
    cold_backfill_s: int = 0
    max_backfill_s: int = 7200

    # prompt caps
    max_candidates: int = 200
    max_active_incidents: int = 20
    samples_per_incident: int = 3
    line_cap_head: int = 100
    line_cap_tail: int = 300

    # budgets
    llm_hourly: int = 200
    llm_daily: int = 1500
    fix_hourly: int = 20
    fix_daily: int = 60
    circuit_breaker_per_hour: int = 10
    max_concurrent_fixes: int = 2

    # gate (§9)
    confidence_floor: str = "medium"
    auto_pr: bool = False
    pr_min_severity: str = "low"
    pr_min_confidence: str = "medium"

    # AI roles
    triage_backend: str = "claude-cli"          # claude-cli | anthropic
    triage_model: str = "claude-sonnet-5-5"
    agent_model: str = "claude-opus-5-5"
    agent_backend: str = "claude-code"          # claude-code | vibe
    vibe_model: str = "mistral-large-4"
    vibe_bin: str = "vibe"
    vibe_api_base: str | None = None            # override Vibe's built-in Mistral endpoint (self-hosted / testing)
    mistral_api_key: str | None = None
    anthropic_api_key: str | None = None
    claude_oauth_token: str | None = None
    claude_credentials: Path | None = None       # a mounted ~/.claude/.credentials.json
    claude_bin: str = "claude"
    agent_max_turns: int = 100
    agent_timeout_s: int = 900

    # sandbox
    source_repo_url: str | None = None
    source_dir: Path | None = None
    production_branch: str = "main"
    review_branch: str = "integration"
    repo_name: str = "kvstore"
    smoke_command: str = "python -m pytest app/tests -q"
    smoke_timeout_s: int = 600
    sandbox_user: str | None = None
    sandbox_root: Path | None = None
    max_fix_lines: int = 30
    max_fix_files: int = 2

    # code host
    code_host: str = "none"                     # none | github | git
    code_host_token: str | None = None
    github_repo: str | None = None              # owner/name
    github_api: str = "https://api.github.com"
    git_remote_url: str | None = None           # for code_host=git (a plain git remote + file-based PRs)
    repo_is_public: bool = False

    # notifier
    notifier: str = "file"                      # file | smtp
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True
    mail_from: str | None = None
    mail_to: str | None = None
    attachment_cap_bytes: int = 512 * 1024

    # periodic jobs
    retention_days: int = 14
    digest_hour_utc: int = 8

    # ops
    http_host: str = "0.0.0.0"
    http_port: int = 8080
    admin_token: str | None = None
    stop_grace_s: int = 960
    redact_patterns: list[str] = field(default_factory=list)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "watchdog.sqlite3"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"

    @property
    def prs_dir(self) -> Path:
        return self.data_dir / "prs"

    @property
    def sandboxes_dir(self) -> Path:
        return self.sandbox_root or (self.data_dir.parent / "watchdog-sandboxes")


def parse_rules(raw: str | None) -> list[Rule]:
    if not raw:
        return [Rule("kvstore", '{service="kvstore",level=~"ERROR|CRITICAL"}')]
    raw = raw.strip()
    if raw.startswith("{\"") or raw.startswith("{ \""):  # JSON object name -> query
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                return [Rule(str(k), str(v)) for k, v in obj.items()]
        except json.JSONDecodeError:
            pass
    return [Rule("default", raw)]


def load() -> Config:
    c = Config()
    c.rules = parse_rules(_env("WATCHDOG_RULES"))
    c.loki_url = _env("LOKI_URL", c.loki_url)
    c.data_dir = Path(_env("WATCHDOG_DATA_DIR", str(c.data_dir)))
    for name, attr in [("POLL_INTERVAL_S", "poll_interval_s"), ("POLL_LAG_S", "poll_lag_s"),
                       ("TIME_BUCKET_S", "time_bucket_s"), ("ACTIVE_WINDOW_S", "active_window_s"),
                       ("COLD_BACKFILL_S", "cold_backfill_s"), ("MAX_BACKFILL_S", "max_backfill_s"),
                       ("MAX_CANDIDATES", "max_candidates"), ("MAX_ACTIVE_INCIDENTS", "max_active_incidents"),
                       ("SAMPLES_PER_INCIDENT", "samples_per_incident"),
                       ("LLM_HOURLY", "llm_hourly"), ("LLM_DAILY", "llm_daily"),
                       ("FIX_HOURLY", "fix_hourly"), ("FIX_DAILY", "fix_daily"),
                       ("CIRCUIT_BREAKER_PER_HOUR", "circuit_breaker_per_hour"),
                       ("MAX_CONCURRENT_FIXES", "max_concurrent_fixes"),
                       ("AGENT_MAX_TURNS", "agent_max_turns"), ("AGENT_TIMEOUT_S", "agent_timeout_s"),
                       ("SMOKE_TIMEOUT_S", "smoke_timeout_s"), ("MAX_FIX_LINES", "max_fix_lines"),
                       ("MAX_FIX_FILES", "max_fix_files"), ("SMTP_PORT", "smtp_port"),
                       ("RETENTION_DAYS", "retention_days"), ("DIGEST_HOUR_UTC", "digest_hour_utc"),
                       ("HTTP_PORT", "http_port"), ("STOP_GRACE_S", "stop_grace_s"),
                       ("ATTACHMENT_CAP_BYTES", "attachment_cap_bytes")]:
        setattr(c, attr, _int("WATCHDOG_" + name, getattr(c, attr)))
    c.confidence_floor = _env("WATCHDOG_CONFIDENCE_FLOOR", c.confidence_floor)
    c.auto_pr = _bool("WATCHDOG_AUTO_PR", c.auto_pr)
    c.pr_min_severity = _env("WATCHDOG_PR_MIN_SEVERITY", c.pr_min_severity)
    c.pr_min_confidence = _env("WATCHDOG_PR_MIN_CONFIDENCE", c.pr_min_confidence)
    c.triage_backend = _env("WATCHDOG_TRIAGE_BACKEND", c.triage_backend)
    c.triage_model = _env("WATCHDOG_TRIAGE_MODEL", c.triage_model)
    c.agent_model = _env("WATCHDOG_AGENT_MODEL", c.agent_model)
    c.anthropic_api_key = _env("ANTHROPIC_API_KEY")
    c.claude_oauth_token = _env("CLAUDE_CODE_OAUTH_TOKEN")
    creds = _env("WATCHDOG_CLAUDE_CREDENTIALS")
    c.claude_credentials = Path(creds) if creds else None
    c.claude_bin = _env("WATCHDOG_CLAUDE_BIN", c.claude_bin)
    c.agent_backend = _env("WATCHDOG_AGENT_BACKEND", c.agent_backend)
    c.vibe_model = _env("WATCHDOG_VIBE_MODEL", c.vibe_model)
    c.vibe_bin = _env("WATCHDOG_VIBE_BIN", c.vibe_bin)
    c.vibe_api_base = _env("WATCHDOG_VIBE_API_BASE")
    c.mistral_api_key = _env("MISTRAL_API_KEY")
    c.source_repo_url = _env("WATCHDOG_SOURCE_REPO_URL")
    sd = _env("WATCHDOG_SOURCE_DIR")
    c.source_dir = Path(sd) if sd else None
    c.production_branch = _env("WATCHDOG_PRODUCTION_BRANCH", c.production_branch)
    c.review_branch = _env("WATCHDOG_REVIEW_BRANCH", c.review_branch)
    c.repo_name = _env("WATCHDOG_REPO_NAME", c.repo_name)
    c.smoke_command = _env("WATCHDOG_SMOKE_COMMAND", c.smoke_command)
    c.sandbox_user = _env("WATCHDOG_SANDBOX_USER")
    sr = _env("WATCHDOG_SANDBOX_ROOT")
    c.sandbox_root = Path(sr) if sr else None
    c.code_host = _env("WATCHDOG_CODE_HOST", c.code_host)
    c.code_host_token = _env("WATCHDOG_CODE_HOST_TOKEN")
    c.github_repo = _env("WATCHDOG_GITHUB_REPO")
    c.github_api = _env("WATCHDOG_GITHUB_API", c.github_api)
    c.git_remote_url = _env("WATCHDOG_GIT_REMOTE_URL")
    c.repo_is_public = _bool("WATCHDOG_REPO_IS_PUBLIC", False)
    c.notifier = _env("WATCHDOG_NOTIFIER", c.notifier)
    c.smtp_host = _env("WATCHDOG_SMTP_HOST")
    c.smtp_user = _env("WATCHDOG_SMTP_USER")
    c.smtp_password = _env("WATCHDOG_SMTP_PASSWORD")
    c.smtp_starttls = _bool("WATCHDOG_SMTP_STARTTLS", True)
    c.mail_from = _env("WATCHDOG_MAIL_FROM")
    c.mail_to = _env("WATCHDOG_MAIL_TO")
    c.http_host = _env("WATCHDOG_HTTP_HOST", c.http_host)
    c.admin_token = _env("WATCHDOG_ADMIN_TOKEN")
    rp = _env("WATCHDOG_REDACT_PATTERNS")
    c.redact_patterns = json.loads(rp) if rp else []
    return c


def validate(c: Config, *, check_binaries: bool = True) -> None:
    """Boot invariants (§14): fail loudly at startup, not at the first incident."""
    errors: list[str] = []
    if not c.rules:
        errors.append("no rules configured (WATCHDOG_RULES)")
    if c.confidence_floor not in ("low", "medium", "high"):
        errors.append("WATCHDOG_CONFIDENCE_FLOOR must be low|medium|high")

    # model credentials for the active backends
    has_cli_auth = bool(c.anthropic_api_key or c.claude_oauth_token
                        or (c.claude_credentials and c.claude_credentials.is_file()))
    if c.triage_backend == "anthropic":
        if not c.anthropic_api_key:
            errors.append("WATCHDOG_TRIAGE_BACKEND=anthropic needs ANTHROPIC_API_KEY")
    elif c.triage_backend == "claude-cli":
        if not has_cli_auth:
            errors.append("WATCHDOG_TRIAGE_BACKEND=claude-cli needs ANTHROPIC_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, "
                          "or a readable WATCHDOG_CLAUDE_CREDENTIALS file")
    else:
        errors.append(f"unknown WATCHDOG_TRIAGE_BACKEND={c.triage_backend!r}")
    if c.agent_backend == "claude-code":
        if not has_cli_auth:
            errors.append("the coding agent (Claude Code CLI) needs ANTHROPIC_API_KEY, CLAUDE_CODE_OAUTH_TOKEN, "
                          "or WATCHDOG_CLAUDE_CREDENTIALS")
    elif c.agent_backend == "vibe":
        if not c.mistral_api_key:
            errors.append("WATCHDOG_AGENT_BACKEND=vibe needs MISTRAL_API_KEY")
        if not re.fullmatch(r"[A-Za-z0-9._:/-]+", c.vibe_model or ""):
            errors.append(f"WATCHDOG_VIBE_MODEL {c.vibe_model!r} is not a plain model name")
        if c.vibe_api_base and not re.fullmatch(r"https?://[^\s\"'\\]+", c.vibe_api_base):
            errors.append(f"WATCHDOG_VIBE_API_BASE {c.vibe_api_base!r} is not an http(s) URL")
        if check_binaries and not shutil.which(c.vibe_bin):
            errors.append(f"coding-agent CLI {c.vibe_bin!r} (Mistral Vibe) not found on PATH")
    else:
        errors.append(f"unknown WATCHDOG_AGENT_BACKEND={c.agent_backend!r} (claude-code | vibe)")
    needs_claude_bin = c.triage_backend == "claude-cli" or c.agent_backend == "claude-code"
    if check_binaries and needs_claude_bin and not shutil.which(c.claude_bin):
        errors.append(f"Claude Code CLI {c.claude_bin!r} not found on PATH")
    if check_binaries and not shutil.which("git"):
        errors.append("git not found on PATH")

    # sandbox source
    if not c.source_repo_url and not c.source_dir:
        errors.append("set WATCHDOG_SOURCE_REPO_URL (preferred) or WATCHDOG_SOURCE_DIR (read-only source mount)")
    if c.source_dir and not c.source_dir.is_dir():
        errors.append(f"WATCHDOG_SOURCE_DIR {c.source_dir} is not a directory")
    if c.sandbox_user and hasattr(os, "geteuid") and os.geteuid() != 0:
        errors.append("WATCHDOG_SANDBOX_USER needs the service to start as root (it drops to that user per run)")

    # code host
    if c.code_host not in ("none", "github", "git"):
        errors.append(f"unknown WATCHDOG_CODE_HOST={c.code_host!r}")
    if c.auto_pr:
        if c.code_host == "none":
            errors.append("WATCHDOG_AUTO_PR=true needs a code host (WATCHDOG_CODE_HOST=github|git)")
        if c.code_host == "github" and not (c.code_host_token and c.github_repo):
            errors.append("WATCHDOG_AUTO_PR=true with github needs WATCHDOG_CODE_HOST_TOKEN and WATCHDOG_GITHUB_REPO")
        if c.code_host == "git" and not c.git_remote_url:
            errors.append("WATCHDOG_AUTO_PR=true with code_host=git needs WATCHDOG_GIT_REMOTE_URL")
        if c.repo_is_public:
            errors.append("refusing WATCHDOG_AUTO_PR=true on a public repository (log-derived text in PRs, §2.13)")
    if c.code_host == "github" and not (c.code_host_token and c.github_repo):
        errors.append("WATCHDOG_CODE_HOST=github needs WATCHDOG_CODE_HOST_TOKEN and WATCHDOG_GITHUB_REPO")

    # notifier
    if c.notifier == "smtp":
        if not (c.smtp_host and c.mail_from and c.mail_to):
            errors.append("WATCHDOG_NOTIFIER=smtp needs WATCHDOG_SMTP_HOST, WATCHDOG_MAIL_FROM, WATCHDOG_MAIL_TO")
    elif c.notifier != "file":
        errors.append(f"unknown WATCHDOG_NOTIFIER={c.notifier!r}")

    if c.stop_grace_s <= c.agent_timeout_s:
        errors.append("WATCHDOG_STOP_GRACE_S must exceed WATCHDOG_AGENT_TIMEOUT_S")
    if errors:
        raise ConfigError("invalid configuration:\n  - " + "\n  - ".join(errors))
