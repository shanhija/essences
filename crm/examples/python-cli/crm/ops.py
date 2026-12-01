"""The operations of Appendix D, shared by the command-line tool and any UI. Each one changes a
record in memory and refuses (raises Refused) when its input is wrong; `save` then checks the
whole record and writes it atomically, or refuses and leaves the file as it was."""

from __future__ import annotations

import re
import shutil
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import clock, schema
from .check import check, format_problems
from .model import (Draft, ParseError, Record, clean_label, first_name, is_heading, parse,
                    read_body, render)
from .store import ROLLUP, Refused, git, relpath, write_atomic

MARKDOWN_RE = re.compile(r"^([-*+](\s|$)|>|\d+[.)](\s|$)|```|\*\*|\s)")
SKELETON = "\n## Notes\n\n## Draft outreach\n\n## Context\n"

Change = Tuple[str, Optional[str], Optional[str]]


def save(root: Path, rec: Record, today: date) -> bool:
    """Check the record and write it atomically. Refuses with every problem if the check finds
    any. Returns False, writing nothing, when the file already holds exactly this text."""
    text = render(rec)
    try:
        fresh = parse(text, rec.slug, rec.path)
    except ParseError as e:
        raise Refused(f"{rec.path}: the change would break the record: {e}") from None
    problems = check(fresh, today)
    if problems:
        raise Refused("\n".join(format_problems(rec.path, problems)))
    path = root / rec.path
    if path.is_file() and path.read_bytes() == text.encode("utf-8"):
        return False
    write_atomic(path, text)
    return True


def _one_line(what: str, value: str) -> None:
    if "\n" in value or "\r" in value:
        raise Refused(f"{what}: a value is one line")


def _date(what: str, value: str, today: date, partial: bool = False) -> str:
    try:
        return clock.resolve(value, today, partial)
    except ValueError as e:
        raise Refused(f"{what}: {e}") from None


def field_changes(before: Dict[str, str], after: Dict[str, str]) -> List[Change]:
    """The header fields that differ, as (key, old, new), in schema order."""
    keys = [k for k in schema.FIELDS if k in before or k in after]
    keys += [k for k in {**before, **after} if k not in schema.FIELDS]
    return [(k, before.get(k), after.get(k)) for k in keys if before.get(k) != after.get(k)]


def set_fields(rec: Record, updates: Dict[str, str], today: date) -> List[Change]:
    """Set header fields; an empty value removes one, a date field takes YYYY-MM-DD, today or +N.
    Moving the stage to parked fills next_action (Revisit) and next_date (three months out)
    for whichever of the two the update does not give. A stage other than lost drops
    lost_reason. Returns the changes."""
    for key, value in updates.items():
        if key == "people":
            raise Refused("people are changed with `crm person`, not `crm set`")
        if key not in schema.FIELDS:
            raise Refused(f"{key} is not a field; the fields are: "
                          f"{' '.join(k for k in schema.FIELDS if k != 'people')}")
        _one_line(key, value)
    updates = {k: v.strip() for k, v in updates.items()}
    before = dict(rec.fields)
    if "stage" in updates and updates["stage"] == "parked" and before.get("stage") != "parked":
        updates.setdefault("next_action", schema.REVISIT)
        revisit = clock.add_months(today, schema.REVISIT_MONTHS)
        updates.setdefault("next_date", revisit.isoformat())
    for key, value in updates.items():
        if key in schema.DATE_FIELDS:
            value = _date(key, value, today)
        if value:
            rec.fields[key] = value
        else:
            rec.fields.pop(key, None)
    if rec.fields.get("stage") != "lost":
        rec.fields.pop("lost_reason", None)
    return field_changes(before, rec.fields)


def find_person(rec: Record, name: str) -> Optional[Dict[str, str]]:
    """The person by full name ignoring case, or else, for a single word, the one person whose
    first name it is."""
    person = rec.person(name)
    if person is None and len(name.split()) == 1:
        hits = [p for p in rec.people
                if first_name(p.get("name", "")).casefold() == name.strip().casefold()]
        person = hits[0] if len(hits) == 1 else None
    return person


def upsert_person(rec: Record, name: str, updates: Dict[str, str],
                  today: date) -> Tuple[Dict[str, str], bool]:
    """Update the person with this name (ignoring case), or append a new one. An empty value
    removes a field; the name cannot be cleared. Returns the person and whether it was added."""
    name = name.strip()
    if not name:
        raise Refused("a person needs a name")
    _one_line("name", name)
    for key, value in updates.items():
        if key not in schema.PERSON_FIELDS:
            raise Refused(f"{key} is not a person field; they are: "
                          f"{' '.join(schema.PERSON_FIELDS)}")
        _one_line(key, value)
        if key == "name" and not value.strip():
            raise Refused("a name cannot be cleared; use --rm to remove the person")
    person = rec.person(name)
    added = person is None
    if added:
        person = {"name": name}
        rec.people.append(person)
    for key, value in updates.items():
        value = value.strip()
        if key in schema.PERSON_DATE_FIELDS:
            value = _date(key, value, today, partial=True)
        if value:
            person[key] = value
        else:
            person.pop(key, None)
    return person, added


def remove_person(rec: Record, name: str) -> Dict[str, str]:
    """Remove the person with this name (ignoring case); refuse if there is none."""
    person = rec.person(name)
    if person is None:
        raise Refused(f"no person {name!r} in {rec.slug}")
    rec.people.remove(person)
    return person


def _note_lines(body: str, raw: bool) -> List[str]:
    lines = body.replace("\r\n", "\n").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    out, fenced = [], False
    for line in lines:
        if line.startswith("```"):
            fenced = not fenced
            out.append(line)
        elif fenced:
            out.append(line)
        elif not line.strip():
            out.append("")
        elif raw:
            if is_heading(line):
                raise Refused(f"a note cannot hold a heading line (it would end the note): {line}")
            out.append(line)
        else:
            out.append(line if MARKDOWN_RE.match(line) else f"- {line}")
    return out


def add_note(rec: Record, when: str, title: str, body: str = "", raw: bool = False,
             today: Optional[date] = None) -> str:
    """Add `### <date> <title>` and its lines to ## Notes, directly above the first entry dated
    the same day or earlier (so newest first, and a later note of the same day on top). Plain
    body lines become bullets unless raw; in raw mode a heading line is refused. Creates the
    Notes section at the top of the body when there is none. Returns the note's date."""
    today = today or clock.today()
    when = _date("note date", when or "today", today, partial=True)
    title = title.strip()
    if not title or "\n" in title or "\r" in title:
        raise Refused("a note title is one non-empty line")
    entry = [f"### {when} {title}", *_note_lines(body, raw)]
    rec.body = "\n".join(_insert_note(rec.body, entry, when))
    return when


def _insert_note(body_text: str, entry: List[str], when: str) -> List[str]:
    body = read_body(body_text)
    lines = list(body.lines)
    section = body.section("Notes")
    if section is None:
        rest = lines[next((i for i, x in enumerate(lines) if x.strip()), len(lines)):]
        return ["", "## Notes", ""] + entry + ([""] + rest if rest else [""])
    key = clock.partial_start(when)
    for note in body.notes:
        start = clock.partial_start(note.date) if note.date else None
        if start is not None and start <= key:
            i = note.start
            before = [""] if i > 0 and lines[i - 1].strip() else []
            return lines[:i] + before + entry + [""] + lines[i:]
    k = section.end
    while k > section.start + 1 and not lines[k - 1].strip():
        k -= 1
    rest = lines[section.end:]
    return lines[:k] + [""] + entry + ([""] + rest if rest else [""])


def pick_draft(rec: Record, selector: str) -> Draft:
    """A draft by its number, or by a unique start of its label or its text (ignoring case). An
    exact label wins when several start the same way."""
    drafts = read_body(rec.body).drafts
    sel = selector.strip()
    if sel.isdigit():
        n = int(sel)
        if 1 <= n <= len(drafts):
            return drafts[n - 1]
        raise Refused(f"there is no draft {n} in {rec.slug}: it has {len(drafts)}")
    key = sel.casefold()
    if not key:
        raise Refused("name the draft by its number or the start of its label or text")

    def starts(d: Draft) -> bool:
        texts = [d.label or "", d.text] + ([d.email["body"]] if d.email else [])
        return any(t.strip().casefold().startswith(key) for t in texts)

    hits = [d for d in drafts if starts(d)]
    if len(hits) > 1:
        exact = [d for d in hits if (d.label or "").casefold() == key]
        if len(exact) == 1:
            return exact[0]
        names = "; ".join(f"{d.index}. {d.label or d.text.split(chr(10))[0]}" for d in hits)
        raise Refused(f"{sel!r} starts {len(hits)} drafts in {rec.slug} ({names}): give the "
                      "number or more of the label")
    if not hits:
        raise Refused(f"no draft in {rec.slug} starts with {sel!r}")
    return hits[0]


def mark_sent(rec: Record, draft: Draft, when: str = "", title: str = "",
              today: Optional[date] = None) -> str:
    """Move a draft into a dated note, quoted line by line, with its bold lead-in; record the
    thread heading it sat under when that differs from its label; remove a `###` heading that
    is the draft's label when nothing follows the draft under it. Returns the note's title."""
    body = read_body(rec.body)
    note: List[str] = []
    if draft.heading is not None and clean_label(draft.heading) != draft.label:
        note += [f"- Drafted under: {draft.heading}", ""]
    if draft.leadin:
        note += body.lines[draft.leadin[0]:draft.leadin[1] + 1] + [""]
    note += [f"> {line}" if line.strip() else ">" for line in draft.text.split("\n")]
    rec.body = "\n".join(_remove_draft(body.lines, draft))
    title = title.strip() or (schema.SENT_NOTE.format(label=draft.label) if draft.label else
                              schema.SENT_NOTE_UNLABELLED.format(index=draft.index))
    add_note(rec, when, title, "\n".join(note), raw=True, today=today)
    return title


def _remove_draft(body_lines: List[str], draft: Draft) -> List[str]:
    lines = list(body_lines)
    start = draft.leadin[0] if draft.leadin else draft.start
    if draft.label_heading is not None and draft.section != "Notes":
        k = draft.end + 1
        while k < len(lines) and not lines[k].strip():
            k += 1
        if k == len(lines) or is_heading(lines[k]):
            start = draft.label_heading
    del lines[start:draft.end + 1]
    a = b = start
    while a > 0 and not lines[a - 1].strip():
        a -= 1
    while b < len(lines) and not lines[b].strip():
        b += 1
    if b - a > 1:
        lines[a:b] = [""]
    return lines


def send_invitation(rec: Record, draft: Draft, to: str, when: str = "", title: str = "",
                    today: Optional[date] = None, next_action: Optional[str] = None,
                    next_date: Optional[str] = None) -> Tuple[Dict[str, str], List[Change]]:
    """Mark a connection note sent and set the person's `requested` to the day, adding the person
    when new. A record with no next_date then waits on the invitation (`Send the first message
    once <first name> accepts`, no date); a dated next step, set by another thread, stays.
    A next_action or next_date given overrides both. Returns the person and the field changes."""
    today = today or clock.today()
    if not draft.is_connection_note:
        raise Refused(f"draft {draft.index} ({draft.label}) is not a connection note")
    if not to.strip():
        raise Refused("say who the connection note went to")
    when = _date("date", when or "today", today)
    mark_sent(rec, draft, when, title, today)
    person = find_person(rec, to)
    if person is None:
        person, _ = upsert_person(rec, to, {}, today)
    person["requested"] = when
    updates = {}
    if not rec.fields.get("next_date"):
        updates["next_action"] = schema.INVITE_NEXT.format(first=first_name(person["name"]))
    if next_action is not None:
        updates["next_action"] = next_action
    if next_date is not None:
        updates["next_date"] = next_date
    return person, set_fields(rec, updates, today)


def accept_invitation(rec: Record, name: str, when: str = "", today: Optional[date] = None,
                      default_owner: str = "") -> List[Change]:
    """The person accepted the connection request: set `connected`, add a note, and make the
    first message due that day. A deal that is not open (parked, or a prospect the invitation
    went to) moves to contact, with the default owner and deal kind if it has none, so the step
    is on the daily lists."""
    today = today or clock.today()
    person = find_person(rec, name)
    if person is None:
        raise Refused(f"no person {name!r} in {rec.slug}")
    if not person.get("requested"):
        raise Refused(f"{person['name']} has no connection request recorded")
    if person.get("connected"):
        raise Refused(f"{person['name']} is already connected ({person['connected']})")
    when = _date("date", when or "today", today)
    updates = {"next_action": schema.ACCEPTED_NEXT.format(first=first_name(person["name"])),
               "next_date": when}
    if rec.fields.get("stage") in ("parked", "prospect"):
        updates["stage"] = "contact"
        if not rec.fields.get("owner"):
            if not default_owner:
                raise Refused(f"{rec.slug} becomes a deal at stage contact and needs an owner: "
                              "set CRM_OWNER or give it one with `crm set`")
            updates["owner"] = default_owner
        if not rec.fields.get("value"):
            updates["value"] = schema.DEFAULT_VALUE
    person["connected"] = when
    add_note(rec, when, schema.ACCEPTED_NOTE.format(name=person["name"]), today=today)
    return set_fields(rec, updates, today)


def set_lost(rec: Record, reason: str, why: str, when: str = "",
             today: Optional[date] = None) -> List[Change]:
    """Mark the deal lost with a reason from the fixed list, clear the next step, and add the
    note `marked lost: <reason>` with the why as its body."""
    today = today or clock.today()
    if reason not in schema.LOST_REASONS:
        raise Refused(f"{reason!r} is not a lost reason; give one of: "
                      f"{' '.join(schema.LOST_REASONS)}")
    if not why.strip():
        raise Refused("say in a sentence why the deal was lost")
    changes = set_fields(rec, {"stage": "lost", "lost_reason": reason, "next_action": "",
                               "next_date": ""}, today)
    add_note(rec, when, schema.LOST_NOTE.format(reason=reason), why, today=today)
    return changes


def new_record(root: Path, slug: str, company: str, fields: Dict[str, str], today: date,
               default_owner: str = "") -> Record:
    """Create companies/<slug>/company.md with the skeleton body. The stage defaults to contact;
    a stage past prospect gets the default owner and deal kind unless given. Leaves no folder
    behind when refused."""
    if not re.match(schema.SLUG_RE, slug):
        raise Refused(f"{slug!r} is not a slug: lowercase letters, digits and single dashes")
    path = root / relpath(slug)
    if path.exists():
        raise Refused(f"{relpath(slug)} already exists")
    if not company.strip():
        raise Refused("a record needs the organisation's name (--company)")
    rec = Record(fields={"company": company.strip()}, people=[], body=SKELETON, slug=slug,
                 path=relpath(slug))
    fields = {k: v for k, v in fields.items() if v is not None}
    fields.setdefault("stage", "contact")
    if fields["stage"] != "prospect":
        if default_owner:
            fields.setdefault("owner", default_owner)
        if not fields.get("owner"):
            raise Refused(f"a deal at stage {fields['stage']} needs an owner: give --owner or "
                          "set CRM_OWNER")
        fields.setdefault("value", schema.DEFAULT_VALUE)
    set_fields(rec, fields, today)
    problems = check(parse(render(rec), slug, rec.path), today)
    if problems:
        raise Refused("\n".join(format_problems(rec.path, problems)))
    created = not path.parent.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        save(root, rec, today)
    except BaseException:
        if created:
            shutil.rmtree(path.parent, ignore_errors=True)
        raise
    return rec


def commit(root: Path, paths: List[str], message: str) -> None:
    """Stage exactly these paths and commit only them, leaving anything else staged alone. If the
    commit fails, unstage them again so they do not ride along in the next commit.

    A commit of only some paths runs the commit hook on a temporary index: the rollup the hook
    regenerates goes into the commit, but git leaves the old rollup in the real index. When the
    rollup on disk matches the new commit, its index entry is reset to match too."""
    git(root, "add", "-A", "--", *paths)
    try:
        git(root, "commit", "-q", "-m", message, "--only", "--", *paths)
    except Refused:
        if git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip():
            git(root, "reset", "-q", "HEAD", "--", *paths, check=False)
        else:
            git(root, "rm", "-q", "--cached", "--ignore-unmatch", "--", *paths, check=False)
        raise
    committed = git(root, "rev-parse", "-q", "--verify", f"HEAD:{ROLLUP}", check=False).strip()
    if committed and ROLLUP not in paths and (root / ROLLUP).is_file() and \
            git(root, "hash-object", "--", ROLLUP).strip() == committed:
        git(root, "reset", "-q", "HEAD", "--", ROLLUP, check=False)
