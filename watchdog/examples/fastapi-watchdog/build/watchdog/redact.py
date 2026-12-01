"""Redaction at ingest (ESSENCE §2.13): nothing downstream of ingest sees an unredacted line.

Redaction will miss things; it is a seatbelt, not a guarantee. Add site-specific patterns
with the WATCHDOG_REDACT_PATTERNS env var (a JSON list of regexes; each match -> <REDACTED>).
"""
from __future__ import annotations

import re

_BUILTIN: list[tuple[re.Pattern[str], str]] = [
    # Authorization headers / bearer tokens
    (re.compile(r"(?i)\b(bearer|basic|token)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 <REDACTED>"),
    # credentials inside URLs: scheme://user:pass@host
    (re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@"), r"\1<REDACTED>@"),
    # well-known key shapes
    (re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{16,}"), "<REDACTED>"),
    (re.compile(r"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{20,}"), "<REDACTED>"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"), "<REDACTED>"),
    (re.compile(r"\bglpat-[A-Za-z0-9_-]{16,}"), "<REDACTED>"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "<REDACTED>"),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), "<REDACTED>"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]+"), "<REDACTED>"),
    # key=value / "key": "value" secrets
    (re.compile(
        r"(?i)([\"']?\b(?:api[_-]?key|apikey|access[_-]?key|secret(?:[_-]?key)?|client[_-]?secret|password|passwd|pwd"
        r"|auth[_-]?token|access[_-]?token|refresh[_-]?token|token|session[_-]?id|cookie)[\"']?\s*[=:]\s*[\"']?)"
        r"([^\s\"'&,;}]+)"), r"\1<REDACTED>"),
    # email addresses
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "<EMAIL>"),
]


class Redactor:
    def __init__(self, extra_patterns: list[str] | None = None) -> None:
        self.rules = list(_BUILTIN)
        for p in extra_patterns or []:
            self.rules.append((re.compile(p), "<REDACTED>"))

    def __call__(self, text: str) -> str:
        for pattern, repl in self.rules:
            text = pattern.sub(repl, text)
        return text

    def labels(self, labels: dict[str, str]) -> dict[str, str]:
        return {k: self(str(v)) for k, v in labels.items()}
