"""The record format of Appendix A. `parse` turns a record file into header fields, people and a
body; `render` writes it back in canonical form; `read_body` finds the body's structure (fences,
sections, notes, drafts, comments) outside fenced blocks. Nothing here touches the disk."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import schema

FIELD_RE = re.compile(r"^([a-z_]+):(?: (.*))?$")
PERSON_START_RE = re.compile(r"^  - ([a-z_]+):(?: (.*))?$")
PERSON_FIELD_RE = re.compile(r"^    ([a-z_]+):(?: (.*))?$")
NOTE_RE = re.compile(r"^### (\d{4}(?:-\d{2}(?:-\d{2})?)?)(?:/\d{1,2})?(?:[ ,:\-]+(.*))?$")
FENCE_OPEN_RE = re.compile(r"^(`{3,})(.*)$")
FENCE_CLOSE_RE = re.compile(r"^(`{3,})[ ]*$")
BOLD_RE = re.compile(r"^\*\*(.+?)\*\*")
HEADING_RE = re.compile(r"^#{1,6}(\s|$)")
EMAIL_HEADER_RE = re.compile(r"^(to|cc|bcc|subject):(.*)$", re.IGNORECASE)
COMMENT_RE = re.compile(r"<!--(.*?)-->", re.DOTALL)
GREETINGS = ("hi", "hello", "hey", "dear", "hei", "moi", "terve", "hej", "hallo", "hola",
             "bonjour", "ciao")
GREETING_RE = re.compile(r"^\s*(?:%s)\b[\s,]+([^\W\d_][\w'\-]*)" % "|".join(GREETINGS),
                         re.IGNORECASE)


class ParseError(Exception):
    """A record that does not follow the grammar; `errors` is a list of (line, message)."""

    def __init__(self, errors: List[Tuple[int, str]]):
        super().__init__("; ".join(f"line {n}: {m}" for n, m in errors))
        self.errors = errors


@dataclass
class Record:
    """One record. `fields` holds the header fields (not the people) in the order read, unknown
    ones included; `people` is a list of dicts, each with `name` first. `text` is the file as it
    was read (None for a record not yet on disk); the line maps serve the check's messages."""

    fields: Dict[str, str]
    people: List[Dict[str, str]]
    body: str = ""
    slug: str = ""
    path: str = ""
    text: Optional[str] = None
    body_line: int = 0
    lines: Dict[str, int] = field(default_factory=dict)
    person_lines: List[Dict[str, int]] = field(default_factory=list)

    def person(self, name: str) -> Optional[Dict[str, str]]:
        """The person with this name, ignoring case, or None."""
        key = name.strip().casefold()
        return next((p for p in self.people if p.get("name", "").casefold() == key), None)


def parse(text: str, slug: str = "", path: str = "") -> Record:
    """Parse a record file; raise ParseError naming every line that breaks the grammar."""
    lines = text.split("\n")
    if lines[0] != "---":
        raise ParseError([(1, "a record starts with a line that is exactly ---")])
    try:
        close = lines.index("---", 1)
    except ValueError:
        raise ParseError([(1, "the header is never closed by a line ---")]) from None
    errors: List[Tuple[int, str]] = []
    fields: Dict[str, str] = {}
    seen: Dict[str, int] = {}
    people: List[Dict[str, str]] = []
    person_lines: List[Dict[str, int]] = []
    in_people = False
    for n in range(1, close):
        line, ln = lines[n], n + 1
        if not line.strip():
            continue
        start, person_field = PERSON_START_RE.match(line), PERSON_FIELD_RE.match(line)
        if in_people and start:
            key, value = start.group(1), (start.group(2) or "").strip()
            if key != "name":
                errors.append((ln, f"a person starts with `  - name:`, not `{key}`"))
            people.append({key: value} if value else {})
            person_lines.append({key: ln})
            continue
        if in_people and person_field:
            key, value = person_field.group(1), (person_field.group(2) or "").strip()
            if not people:
                errors.append((ln, "a person line before any `  - name:`"))
            elif key in person_lines[-1]:
                errors.append((ln, f"the person field {key} is given twice"))
            else:
                person_lines[-1][key] = ln
                if value:
                    people[-1][key] = value
            continue
        in_people = False
        m = FIELD_RE.match(line)
        if not m:
            where = "outside the people list" if start or person_field else ""
            errors.append((ln, f"not a `key: value` line {where}".strip()))
            continue
        key, value = m.group(1), (m.group(2) or "").strip()
        if key in seen:
            errors.append((ln, f"{key} is given twice (first on line {seen[key]})"))
            continue
        seen[key] = ln
        if key == "people":
            if value:
                errors.append((ln, "`people:` takes no value"))
            in_people = True
        elif value:
            fields[key] = value
    if errors:
        raise ParseError(errors)
    return Record(fields=fields, people=people, body="\n".join(lines[close + 1:]), slug=slug,
                  path=path, text=text, body_line=close + 2, lines=seen,
                  person_lines=person_lines)


def render(rec: Record) -> str:
    """The record in canonical form: known fields in schema order (non-empty only), the people
    with their known fields in order and unknown ones after, unknown header fields in the order
    read, then the body exactly as it is."""
    out = ["---"]
    for key in schema.FIELDS:
        if key == "people":
            if rec.people:
                out.append("people:")
                for person in rec.people:
                    out.extend(_render_person(person))
        elif rec.fields.get(key):
            out.append(f"{key}: {rec.fields[key]}")
    out.extend(f"{k}: {v}" for k, v in rec.fields.items() if k not in schema.FIELDS and v)
    out.append("---")
    return "\n".join(out) + "\n" + rec.body


def _render_person(person: Dict[str, str]) -> List[str]:
    name = person.get("name", "")
    out = ["  - name:" + (f" {name}" if name else "")]
    out.extend(f"    {k}: {person[k]}" for k in schema.PERSON_FIELDS[1:] if person.get(k))
    out.extend(f"    {k}: {v}" for k, v in person.items()
               if k not in schema.PERSON_FIELDS and v)
    return out


# --- the body ---------------------------------------------------------------------------------

@dataclass
class Fence:
    """A fenced block: the line indices of its opening and closing lines (end None when it is
    never closed) and its info string."""

    start: int
    end: Optional[int]
    info: str


@dataclass
class Section:
    """A `## ` section: its title and the line range [start, end) it covers."""

    title: str
    start: int
    end: int


@dataclass
class Note:
    """A `### ` entry in `## Notes`: its date (None when undated), title, and line range."""

    date: Optional[str]
    title: str
    start: int
    end: int


@dataclass
class Draft:
    """A closed ```message fence. `start`/`end` are its fence lines; `leadin` is the (first,
    last) line of the bold lead-in paragraph when the label came from one; `label_heading` is the
    `### ` line when the label came from a heading; `heading` is the nearest `### ` above it in
    the same section."""

    index: int
    start: int
    end: int
    text: str
    label: Optional[str]
    leadin: Optional[Tuple[int, int]]
    label_heading: Optional[int]
    section: Optional[str]
    heading: Optional[str]
    heading_line: Optional[int]

    @property
    def is_connection_note(self) -> bool:
        """True when the label marks a connection note (an invitation's note)."""
        return (self.label or "").casefold().startswith(schema.CONNECTION_LABELS)

    @property
    def email(self) -> Optional[Dict[str, str]]:
        """For an email draft, its header lines (lowercased keys) and its body; else None."""
        return email_parts(self.text)

    @property
    def greets(self) -> Optional[str]:
        """The first word after a greeting at the start of the message (or of an email's body)."""
        email = self.email
        m = GREETING_RE.match(email["body"] if email else self.text)
        return m.group(1).strip("'-") if m else None


@dataclass
class Body:
    """The structure of a record's body, computed outside fenced blocks. `lines` is the body
    split on newlines (so a trailing newline gives a last empty line)."""

    lines: List[str]
    in_fence: List[bool]
    fences: List[Fence]
    sections: List[Section]
    notes: List[Note]
    drafts: List[Draft]
    comments: List[str]

    def section(self, title: str) -> Optional[Section]:
        """The first section with this title."""
        return next((s for s in self.sections if s.title == title), None)


def clean_label(text: str) -> str:
    """A label without surrounding spaces and trailing `.` and `:`."""
    return text.strip().rstrip(".:").rstrip()


def is_heading(line: str) -> bool:
    """True for a markdown ATX heading line."""
    return bool(HEADING_RE.match(line))


def read_body(body: str) -> Body:
    """Find the fences, sections, notes, drafts and HTML comments of a body."""
    lines = body.split("\n")
    fences, in_fence = _fences(lines)
    sections: List[Section] = []
    for i, line in enumerate(lines):
        if not in_fence[i] and line.startswith("## "):
            if sections:
                sections[-1].end = i
            sections.append(Section(line[3:].strip(), i, len(lines)))
    notes: List[Note] = []
    notes_section = next((s for s in sections if s.title == "Notes"), None)
    if notes_section:
        for i in range(notes_section.start + 1, notes_section.end):
            if not in_fence[i] and lines[i].startswith("### "):
                if notes:
                    notes[-1].end = i
                m = NOTE_RE.match(lines[i])
                date, title = (m.group(1), (m.group(2) or "").strip()) if m else \
                    (None, lines[i][4:].strip())
                notes.append(Note(date, title, i, notes_section.end))
    drafts = [_draft(lines, in_fence, sections, f, n)
              for n, f in enumerate((f for f in fences if f.end is not None and
                                     f.info == "message"), start=1)]
    visible = "\n".join("" if in_fence[i] else line for i, line in enumerate(lines))
    comments = [m.group(1).strip() for m in COMMENT_RE.finditer(visible)]
    return Body(lines, in_fence, fences, sections, notes, drafts, comments)


def _fences(lines: List[str]) -> Tuple[List[Fence], List[bool]]:
    fences: List[Fence] = []
    in_fence = [False] * len(lines)
    current: Optional[Tuple[int, int, str]] = None
    for i, line in enumerate(lines):
        if current is None:
            m = FENCE_OPEN_RE.match(line)
            if m:
                current = (i, len(m.group(1)), m.group(2).strip())
                in_fence[i] = True
        else:
            in_fence[i] = True
            m = FENCE_CLOSE_RE.match(line)
            if m and len(m.group(1)) >= current[1]:
                fences.append(Fence(current[0], i, current[2]))
                current = None
    if current is not None:
        fences.append(Fence(current[0], None, current[2]))
    return fences, in_fence


def _draft(lines, in_fence, sections, fence: Fence, index: int) -> Draft:
    section = next((s for s in reversed(sections) if s.start < fence.start), None)
    heading_line = next((i for i in range(fence.start - 1, section.start if section else -1, -1)
                         if not in_fence[i] and lines[i].startswith("### ")), None)
    label, leadin, label_heading = None, None, None
    j = fence.start - 1
    while j >= 0 and not lines[j].strip():
        j -= 1
    if j >= 0 and not in_fence[j]:
        if lines[j].startswith("### "):
            label, label_heading = clean_label(lines[j][4:]), j
        elif not is_heading(lines[j]):
            k = j
            while k > 0 and lines[k - 1].strip() and not in_fence[k - 1] \
                    and not is_heading(lines[k - 1]):
                k -= 1
            m = BOLD_RE.match(lines[k])
            if m:
                label, leadin = clean_label(m.group(1)), (k, j)
    return Draft(index=index, start=fence.start, end=fence.end,
                 text="\n".join(lines[fence.start + 1:fence.end]), label=label, leadin=leadin,
                 label_heading=label_heading, section=section.title if section else None,
                 heading=lines[heading_line][4:].strip() if heading_line is not None else None,
                 heading_line=heading_line)


def email_parts(text: str) -> Optional[Dict[str, str]]:
    """Split an email draft into its header lines and body: the draft starts with To:, Cc:, Bcc:
    or Subject: lines followed by a blank line. Returns None for any other draft."""
    lines = text.split("\n")
    headers: Dict[str, str] = {}
    i = 0
    while i < len(lines):
        m = EMAIL_HEADER_RE.match(lines[i])
        if not m:
            break
        headers[m.group(1).lower()] = m.group(2).strip()
        i += 1
    if not headers or i >= len(lines) or lines[i].strip():
        return None
    return {**headers, "body": "\n".join(lines[i + 1:])}


def recipient(rec: Record, draft: Draft) -> Optional[Dict[str, str]]:
    """The one person whose first name is the word the draft greets, or None if none or several
    match."""
    word = (draft.greets or "").casefold()
    if not word:
        return None
    matches = [p for p in rec.people if first_name(p.get("name", "")).casefold() == word]
    return matches[0] if len(matches) == 1 else None


def first_name(name: str) -> str:
    """The first word of a person's name."""
    words = name.split()
    return words[0] if words else ""
