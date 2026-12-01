"""The check of Appendix C: a function from a record to a list of problems, each naming its line
where it can. Rules 1 to 11 run on every save; the canonical-form rule is added by `check_text`,
which is what `crm check` and the commit hook run on a file's text."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from typing import List, Optional, Tuple

from . import clock, schema
from .model import ParseError, Record, parse, read_body, render

Problem = Tuple[Optional[int], str]

EMAIL_RE = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")
NUMBER_RE = re.compile(r"^\d+(\.\d+)?$")


def number(text: str) -> Optional[float]:
    """A value_eur as a number, tolerating a currency sign, spaces and thousands commas."""
    cleaned = "".join(c for c in text if not (c.isspace() or c == "," or
                                              unicodedata.category(c) == "Sc"))
    return float(cleaned) if NUMBER_RE.match(cleaned) else None


def check(rec: Record, today: date) -> List[Problem]:
    """Every problem of rules 1 to 11 in the record, sorted by line (unlocated ones first)."""
    out: List[Problem] = []
    f, at = rec.fields, rec.lines.get
    if not re.match(schema.SLUG_RE, rec.slug):
        out.append((None, f"the slug {rec.slug!r} is not lowercase letters, digits and dashes"))
    for key in f:
        if key not in schema.FIELDS:
            out.append((at(key), f"unknown field {key} (kept; fix or remove it)"))
    for key in schema.REQUIRED:
        if not f.get(key):
            out.append((None, f"{key} is required"))
    for key, allowed in schema.ENUMS.items():
        if f.get(key) and f[key] not in allowed:
            out.append((at(key), f"{key} {f[key]!r} is not one of: {' '.join(allowed)}"))
    stage = f.get("stage")
    if stage and stage != "prospect" and not f.get("owner"):
        out.append((at("stage"), f"owner is required at stage {stage}"))
    if stage == "lost" and not f.get("lost_reason"):
        out.append((at("stage"), "a lost deal needs a lost_reason"))
    if f.get("lost_reason") and stage != "lost":
        out.append((at("lost_reason"), "lost_reason is only for stage lost"))
    for key in schema.DATE_FIELDS:
        if f.get(key) and clock.parse_iso(f[key]) is None:
            out.append((at(key), f"{key} {f[key]!r} is not a real YYYY-MM-DD date"))
    for key in schema.NUMBER_FIELDS:
        if f.get(key) and number(f[key]) is None:
            out.append((at(key), f"{key} {f[key]!r} is not a number"))
    out.extend(_people(rec))
    out.extend(_body(rec, today))
    return sorted(out, key=lambda p: (p[0] or 0, p[1]))


def _people(rec: Record) -> List[Problem]:
    out: List[Problem] = []
    seen = set()
    for i, person in enumerate(rec.people):
        lines = rec.person_lines[i] if i < len(rec.person_lines) else {}
        at = lines.get
        name = person.get("name", "")
        if not name:
            out.append((at("name"), "a person without a name"))
        elif name.casefold() in seen:
            out.append((at("name"), f"{name} is listed twice"))
        seen.add(name.casefold())
        for key, value in person.items():
            if key not in schema.PERSON_FIELDS:
                out.append((at(key), f"unknown person field {key} (kept; fix or remove it)"))
            elif key in schema.PERSON_ENUMS and value not in schema.PERSON_ENUMS[key]:
                allowed = " ".join(schema.PERSON_ENUMS[key])
                out.append((at(key), f"{key} {value!r} is not one of: {allowed}"))
            elif key in schema.PERSON_DATE_FIELDS and clock.partial_start(value) is None:
                out.append((at(key), f"{key} {value!r} is not a real YYYY, YYYY-MM or YYYY-MM-DD"))
            elif key == "email" and not EMAIL_RE.match(value):
                out.append((at(key), f"email {value!r} is not an address (caveats go in note)"))
            elif key == "profile" and not value.startswith("http"):
                out.append((at(key), f"profile {value!r} is not a URL"))
    return out


def _body(rec: Record, today: date) -> List[Problem]:
    out: List[Problem] = []
    body = read_body(rec.body)
    tomorrow = today + timedelta(days=1)
    for fence in body.fences:
        if fence.end is None:
            out.append((rec.body_line + fence.start, "a fence opened here is never closed"))
    for note in body.notes:
        line = rec.body_line + note.start
        start = clock.partial_start(note.date) if note.date else None
        if note.date is None:
            out.append((line, "a note heading without a date (### YYYY-MM-DD what happened)"))
        elif start is None:
            out.append((line, f"the note date {note.date} is not a real date"))
        elif start > tomorrow:
            out.append((line, f"the note date {note.date} is in the future"))
    return out


def check_text(text: str, slug: str, path: str, today: date) -> List[Problem]:
    """The problems of a record file: grammar errors if it does not parse, else rules 1 to 11,
    and only when there are none, whether the file is in canonical form."""
    try:
        rec = parse(text, slug, path)
    except ParseError as e:
        return list(e.errors)
    problems = check(rec, today)
    if not problems and render(rec) != text:
        problems.append((None, "not canonical: run crm fmt"))
    return problems


def format_problems(path: str, problems: List[Problem]) -> List[str]:
    """Problems as `path:line: message` lines, the way compilers print them."""
    return [f"{path}:{line}: {msg}" if line else f"{path}: {msg}" for line, msg in problems]
