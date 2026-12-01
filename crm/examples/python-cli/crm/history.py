"""History from git, read by meaning (Appendix G). Every commit that touched a record, following
renames, is compared with the one before it field by field, person by person and note by note;
a commit that changes nothing by that measure (a reformat, a prose edit) is not listed. Also
the last activity of a deal and the stage moves since a date, which the weekly review uses."""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

from . import clock, schema
from .model import ParseError, Record, parse, read_body
from .ops import field_changes
from .store import cat_blobs, git, relpath

RENAME_THRESHOLD = "-M25%"


def revisions(root: Path, path: str) -> List[Dict[str, str]]:
    """The commits that touched the file, following renames, newest first: commit, date (the
    author date, YYYY-MM-DD), author, subject and the file's path at that commit."""
    out = git(root, "log", "--follow", RENAME_THRESHOLD, "--name-status", "--date=short",
              "--format=%x1e%H%x1f%ad%x1f%an%x1f%s", "--", path, check=False)
    revs: List[Dict[str, str]] = []
    current = path
    for chunk in out.split("\x1e")[1:]:
        head, _, rest = chunk.partition("\n")
        commit, day, author, subject = head.split("\x1f", 3)
        status = [line.split("\t") for line in rest.splitlines() if "\t" in line]
        at = status[-1][-1] if status else current
        if status and status[-1][0].startswith(("R", "C")):
            current = status[-1][1]
        if status and status[-1][0].startswith("D"):
            continue
        revs.append({"commit": commit, "date": day, "author": author, "subject": subject,
                     "path": at})
    return revs


def state(text: Optional[str], slug: str) -> Optional[Dict]:
    """What history compares: the header fields, the people by name (ignoring case), and the
    notes as (date, title) pairs. None for a version that does not parse."""
    if text is None:
        return None
    try:
        rec = parse(text, slug)
    except ParseError:
        return None
    return {"fields": dict(rec.fields),
            "people": {p.get("name", "").casefold(): p for p in rec.people},
            "notes": [(n.date, n.title) for n in read_body(rec.body).notes]}


def diff(old: Optional[Dict], new: Dict) -> List[Dict]:
    """The changes by meaning from one state to the next; `created` when there is no old one."""
    if old is None:
        return [{"kind": "created", "key": "stage", "old": None,
                 "new": new["fields"].get("stage")}]
    out = [{"kind": "field", "key": k, "old": a, "new": b}
           for k, a, b in field_changes(old["fields"], new["fields"])]
    before, after = old["people"], new["people"]
    for key in [*before, *(k for k in after if k not in before)]:
        a, b = before.get(key), after.get(key)
        if a is None or b is None:
            out.append({"kind": "person", "key": (a or b).get("name", ""), "field": None,
                        "old": a and dict(a), "new": b and dict(b)})
            continue
        for f in [*a, *(k for k in b if k not in a)]:
            if a.get(f) != b.get(f):
                out.append({"kind": "person", "key": b.get("name", ""), "field": f,
                            "old": a.get(f), "new": b.get(f)})
    added = Counter(new["notes"]) - Counter(old["notes"])
    removed = Counter(old["notes"]) - Counter(new["notes"])
    for note in new["notes"]:
        if added[note] > 0:
            added[note] -= 1
            out.append({"kind": "note", "key": note[0], "old": None, "new": note[1]})
    for note in old["notes"]:
        if removed[note] > 0:
            removed[note] -= 1
            out.append({"kind": "note-removed", "key": note[0], "old": note[1], "new": None})
    return out


def history(root: Path, slug: str, today: date) -> List[Dict]:
    """The record's history, newest first, each entry with its changes. An uncommitted
    difference in the working file comes first, dated today, with commit ""."""
    path = relpath(slug)
    revs = revisions(root, path)
    texts = cat_blobs(root, [f"{r['commit']}:{r['path']}" for r in revs])
    entries, prev = [], None
    for rev, text in reversed(list(zip(revs, texts))):
        current = state(text, Path(rev["path"]).parent.name)
        if current is None:
            continue
        changes = diff(prev, current)
        prev = current
        if changes:
            entries.append({**rev, "changes": changes})
    entries.reverse()
    working = root / path
    if working.is_file():
        current = state(working.read_bytes().decode("utf-8"), slug)
        changes = diff(prev, current) if current is not None else []
        if changes:
            entries.insert(0, {"commit": "", "date": today.isoformat(),
                               "subject": "not committed yet", "author": "", "path": path,
                               "changes": changes})
    return entries


def last_activity(rec: Record, entries: List[Dict]) -> Optional[date]:
    """The latest of the record's note dates and the dates of commits that created it or changed
    a deal field. A commit that only adds a note does not count by its own date."""
    days = [clock.partial_start(n.date) for n in read_body(rec.body).notes if n.date]
    for e in entries:
        if any(c["kind"] == "created" or (c["kind"] == "field" and c["key"] in schema.DEAL_FIELDS)
               for c in e["changes"]):
            days.append(clock.parse_iso(e["date"]))
    return max((d for d in days if d), default=None)


def stage_moves(root: Path, records: List[Record], since: date, today: date) -> List[Dict]:
    """Every stage change since a date, and every record created then at a stage other than
    prospect, newest first."""
    moves = []
    for rec in records:
        for e in history(root, rec.slug, today):
            if e["date"] < since.isoformat():
                continue
            for c in e["changes"]:
                if (c["kind"] == "field" and c["key"] == "stage") or \
                        (c["kind"] == "created" and c["new"] != "prospect"):
                    moves.append({"slug": rec.slug, "company": rec.fields.get("company"),
                                  "date": e["date"], "from": c["old"], "to": c["new"],
                                  "commit": e["commit"]})
    return sorted(moves, key=lambda m: m["date"], reverse=True)
