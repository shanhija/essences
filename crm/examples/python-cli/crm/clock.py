"""Dates: the one injectable clock, the date forms the operations accept, and the date
arithmetic the views and the parking rule need. Every other module takes "today" as an argument
and never reads the clock itself."""

from __future__ import annotations

import calendar
import os
import re
from datetime import date, timedelta
from typing import Optional

ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
PARTIAL_RE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
RELATIVE_RE = re.compile(r"^\+(\d+)$")


def today() -> date:
    """Today, or the day in CRM_TODAY (YYYY-MM-DD) when it is set, as tests and replays do."""
    fixed = os.environ.get("CRM_TODAY", "").strip()
    if fixed:
        parsed = parse_iso(fixed)
        if parsed is None:
            raise ValueError(f"CRM_TODAY={fixed!r} is not a real YYYY-MM-DD date")
        return parsed
    return date.today()


def parse_iso(text: Optional[str]) -> Optional[date]:
    """The date for a real YYYY-MM-DD, or None for anything else."""
    m = ISO_RE.match(text or "")
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def partial_start(text: Optional[str]) -> Optional[date]:
    """The first day of a real YYYY, YYYY-MM or YYYY-MM-DD, or None if it is not one."""
    m = PARTIAL_RE.match(text or "")
    if not m:
        return None
    year, month, day = int(m.group(1)), int(m.group(2) or 1), int(m.group(3) or 1)
    try:
        return date(year, month, day)
    except ValueError:
        return None


def resolve(text: str, now: date, partial: bool = False) -> str:
    """Turn a date as typed into the stored form: a real YYYY-MM-DD stays, `today` and `+N` become
    dates, empty stays empty (a clear). With partial=True a real YYYY or YYYY-MM is kept too.
    Anything else raises ValueError with a message for the user."""
    text = text.strip()
    if not text:
        return ""
    if text == "today":
        return now.isoformat()
    m = RELATIVE_RE.match(text)
    if m:
        return (now + timedelta(days=int(m.group(1)))).isoformat()
    if parse_iso(text) or (partial and partial_start(text)):
        return text
    forms = "YYYY-MM-DD, YYYY-MM, YYYY" if partial else "YYYY-MM-DD"
    raise ValueError(f"{text!r} is not a date: give a real {forms}, today or +N")


def add_months(day: date, months: int) -> date:
    """The same day of the month `months` later, or that month's last day when it is shorter."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))
