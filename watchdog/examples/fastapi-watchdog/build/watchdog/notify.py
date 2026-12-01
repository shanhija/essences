"""The report (§10) and the notifier role. Exactly one report per incident.

Notifiers: FileNotifier (a reports directory — the default, since no mail relay is configured) and
SmtpNotifier (email with the full agent log attached). Both are idempotent per message id.
"""
from __future__ import annotations

import json
import logging
import re
import smtplib
import time
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path
from typing import Any

log = logging.getLogger("watchdog.notify")

STATUS_HELP = {
    "succeeded": "A tested fix was drafted. Review it.",
    "deferred": "The agent deliberately made no change (too big, or the bug is elsewhere). Read its plan.",
    "smoke_failed": "A diff was produced but the smoke tests failed. Usually close-but-broken.",
    "scope_violation": "The tests passed but the diff broke the scope rules. Re-scope it or apply it by hand.",
    "diff_empty": "No diff and no explanation. Possible prompt regression; investigate.",
    "timed_out": "The agent hit its wall-clock cap. Narrow the suspected files or raise the cap.",
    "turns_exhausted": "The agent used its whole turn budget. Task too big for the budget.",
    "crashed": "The agent exited abnormally. Check the log tail (often a provider error).",
    "skipped": "Not actionable (benign or low confidence). No fix attempted.",
    "abandoned": "The watchdog stopped while this attempt was running. Re-run it if it still matters.",
    "not_attempted": "Actionable, but no fix attempt could start. See the reason.",
}


@dataclass
class Report:
    subject: str
    body: str
    message_id: str
    attachments: dict[str, bytes] = field(default_factory=dict)


def _cap(text: str, cap: int) -> str:
    from .store import cap_text
    return cap_text(text, cap)


def _tail(text: str, n: int = 40) -> str:
    lines = (text or "").splitlines()
    return "\n".join(lines[-n:])


def _fence(text: str) -> str:
    longest = max((len(m) for m in re.findall(r"`{3,}", text or "")), default=2)
    f = "`" * (longest + 1)
    return f"{f}\n{text}\n{f}"


def render_incident(inc: dict[str, Any], *, models: dict[str, str], cap_bytes: int,
                    repo: str = "") -> Report:
    status = inc.get("status") or "?"
    sev = inc.get("severity")
    files = inc.get("affected_files") or []
    samples = inc.get("sample_lines") or []
    lines = [
        f"# [{sev}] {inc.get('slug')} (incident #{inc['id']})",
        "",
        f"**Summary:** {inc.get('summary') or '(none)'}",
        f"**Severity / confidence:** {sev} / {inc.get('confidence')}",
        f"**Occurrences:** {inc.get('occurrences')} · first seen {_ts(inc.get('first_seen'))} · "
        f"last seen {_ts(inc.get('last_seen'))}",
        f"**Root-cause hypothesis:** {inc.get('root_cause') or '(none)'}",
        f"**Suspected files:** {', '.join(files) if files else '(none)'}",
        "",
        "## Sample lines (redacted)",
        _fence("\n\n".join(_cap(s, 1500) for s in samples[:5]) or "(none retained)"),
        "",
        f"## Fix outcome: `{status}`",
        STATUS_HELP.get(status, ""),
    ]
    if inc.get("status_reason"):
        lines.append(f"\n**Reason:** {inc['status_reason']}")
    if inc.get("smoke_result"):
        lines.append(f"\n**Smoke gate:** {inc['smoke_result']}")
    if inc.get("scope_reason"):
        lines.append(f"\n**Scope check:** {inc['scope_reason']}")
    if inc.get("pr_url"):
        lines.append(f"\n**Pull request:** {inc['pr_url']}")
    if inc.get("pr_skip_reason"):
        lines.append(f"\n**No new PR because:** {inc['pr_skip_reason']}")
    if inc.get("dedup_action"):
        lines.append(f"\n**Remedy dedup:** {inc['dedup_action']}"
                     + (f" (verdict: {inc['dedup_verdict']})" if inc.get("dedup_verdict") else ""))
    if inc.get("bot_branch"):
        lines.append(f"\n**Bot branch:** `{inc['bot_branch']}`")
    if inc.get("diff"):
        lines += ["", "## Diff", _fence(inc["diff"])]
    if inc.get("narrative"):
        lines += ["", "## Agent narrative", inc["narrative"]]
    if inc.get("smoke_output") and inc.get("smoke_result") and inc["smoke_result"] != "passed":
        lines += ["", "## Smoke output (tail)", _fence(_tail(inc["smoke_output"], 60))]
    if inc.get("agent_log"):
        lines += ["", "## Agent log (tail — full log attached)", _fence(_tail(inc["agent_log"], 25))]
    run = []
    for k in ("turns", "tokens_in", "tokens_out", "wall_clock_s", "cost_usd"):
        if inc.get(k) is not None:
            run.append(f"{k}={round(inc[k], 2) if isinstance(inc[k], float) else inc[k]}")
    lines += ["", "---", f"Models: triage `{models.get('triage')}`, coding agent `{models.get('coding_agent')}`"
              + (f" · run: {' '.join(run)}" if run else "")
              + (f" · repo: {repo}" if repo else "")]
    attachments = {}
    if inc.get("agent_log"):
        data = inc["agent_log"].encode()
        if len(data) > cap_bytes:
            data = b"[... truncated to the last %d bytes ...]\n" % cap_bytes + data[-cap_bytes:]
        attachments[f"incident-{inc['id']}-agent.log"] = data
    if inc.get("diff"):
        attachments[f"incident-{inc['id']}.patch"] = inc["diff"].encode()
    subject = f"[watchdog][{sev}] {inc.get('slug')} — {status}"
    return Report(subject, "\n".join(lines) + "\n", f"<watchdog-incident-{inc['id']}@watchdog>", attachments)


def render_digest(kind: str, day: str, incidents: list[dict[str, Any]]) -> Report | None:
    if not incidents:
        return None
    if kind == "noop":
        title = f"Benign-pattern digest for {day}: {len(incidents)} benign incident(s) in the last 24h"
        intro = "Check that none of these *should* be alerting. Mute a fingerprint with POST /incidents/<id>/mute."
    else:
        title = f"Backlog digest for {day}: {len(incidents)} incident(s) still active"
        intro = "Incidents that fired recently and are still in their active window."
    rows = [f"- #{i['id']} [{i['severity']}] **{i['slug']}** x{i['occurrences']} — status `{i['status']}`"
            + (f" — {i['pr_url']}" if i.get("pr_url") else "")
            + (f"\n  - {i.get('noop_reason') or i.get('summary') or ''}") for i in incidents]
    return Report(f"[watchdog] {title}", f"# {title}\n\n{intro}\n\n" + "\n".join(rows) + "\n",
                  f"<watchdog-digest-{kind}-{day}@watchdog>")


def _ts(v: Any) -> str:
    if not v:
        return "?"
    return time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(float(v)))


class Notifier:
    def send(self, report: Report) -> tuple[bool, str | None]:
        raise NotImplementedError


class FileNotifier(Notifier):
    def __init__(self, directory: Path) -> None:
        self.dir = directory
        directory.mkdir(parents=True, exist_ok=True)

    def send(self, report):
        try:
            stem = re.sub(r"[^A-Za-z0-9._-]+", "-", report.message_id.strip("<>").split("@")[0])
            (self.dir / f"{stem}.md").write_text(f"Subject: {report.subject}\nMessage-ID: {report.message_id}\n\n"
                                                 + report.body)
            for name, data in report.attachments.items():
                (self.dir / f"{stem}--{name}").write_bytes(data)
            return True, None
        except OSError as e:
            return False, f"write failed: {e}"


class SmtpNotifier(Notifier):
    def __init__(self, host: str, port: int, user: str | None, password: str | None, starttls: bool,
                 mail_from: str, mail_to: str, retries: int = 3) -> None:
        self.host, self.port, self.user, self.password = host, port, user, password
        self.starttls, self.mail_from, self.mail_to, self.retries = starttls, mail_from, mail_to, retries

    def send(self, report):
        msg = EmailMessage()
        msg["Subject"] = report.subject
        msg["From"] = self.mail_from
        msg["To"] = self.mail_to
        msg["Message-ID"] = report.message_id or make_msgid()
        msg.set_content(report.body)
        for name, data in report.attachments.items():
            msg.add_attachment(data, maintype="text", subtype="plain", filename=name)
        last = None
        for attempt in range(self.retries):
            try:
                with smtplib.SMTP(self.host, self.port, timeout=30) as s:
                    if self.starttls:
                        s.starttls()
                    if self.user:
                        s.login(self.user, self.password or "")
                    s.send_message(msg)
                return True, None
            except smtplib.SMTPResponseException as e:
                last = f"SMTP {e.smtp_code}: {e.smtp_error!r}"
                if 500 <= e.smtp_code < 600:
                    break
            except (OSError, smtplib.SMTPException) as e:
                last = f"{type(e).__name__}: {e}"
            time.sleep(2 ** attempt)
        return False, last


def incident_json(inc: dict[str, Any]) -> str:
    keep = {k: v for k, v in inc.items() if k not in ("agent_log", "diff", "smoke_output")}
    return json.dumps(keep, default=str)
