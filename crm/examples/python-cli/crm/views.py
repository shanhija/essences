"""The views of Appendix F, computed from the records each time: the due buckets, the pending
invitations, the TODO and FEEDBACK markers found in the repository's text files, the rollup page
(pipeline.md) and search. Nothing here writes."""

from __future__ import annotations

import os
import re
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from . import clock, schema
from .check import number
from .model import Record, is_heading, read_body
from .store import RECORDS, ROLLUP

BUCKETS = ("overdue", "today", "soon", "later", "no_action")
TODO_RE = re.compile(r"^TODO\b")
FEEDBACK_RE = re.compile(r"^FEEDBACK ([a-z][a-z0-9-]*): (.*)$")
ISO_ANYWHERE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
HEADING_DATE_RE = re.compile(r"^(\d{4}(?:-\d{2}(?:-\d{2})?)?)\b")
BLOCK_START_RE = re.compile(r"^\s*([-*+](\s|$)|>|#{1,6}(\s|$)|\||\d+[.)](\s|$)|```|<!--)")
LIST_ITEM_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s")
SKIP_ROOT_FILES = {"README.md", ROLLUP}
SKIP_FILES = {"AGENTS.md", "CLAUDE.md"}
SKIP_ROOT_DIRS = {"templates", "hooks"}


def name_key(rec: Record) -> str:
    """The sort key of a record's name: the organisation's name, lowercased."""
    return (rec.fields.get("company") or rec.slug).casefold()


def pending(rec: Record) -> List[Dict[str, str]]:
    """The people with a connection request out and not accepted."""
    return [p for p in rec.people if p.get("requested") and not p.get("connected")]


def draft_count(rec: Record) -> int:
    """How many drafts the record holds, ready to paste."""
    return len(read_body(rec.body).drafts)


def buckets(records: Iterable[Record], today: date,
            days: int = schema.SOON_DAYS) -> Dict[str, List[Dict]]:
    """The open deals, and the parked ones whose revisit is within `days`, by next_date: overdue,
    today, soon, later, and no_action. A deal with no date waiting on an invitation is left out
    (the requests list shows it)."""
    out: Dict[str, List[Tuple[Tuple, Dict]]] = {k: [] for k in BUCKETS}
    horizon = today + timedelta(days=days)
    for rec in records:
        stage = rec.fields.get("stage")
        due = clock.parse_iso(rec.fields.get("next_date"))
        if not (stage in schema.OPEN_STAGES or (stage == "parked" and due and due <= horizon)):
            continue
        row = {"slug": rec.slug, "company": rec.fields.get("company", rec.slug), "stage": stage,
               "next_action": rec.fields.get("next_action"), "next_date": due and due.isoformat(),
               "drafts": draft_count(rec)}
        if due is None:
            if not pending(rec):
                out["no_action"].append(((name_key(rec),), row))
            continue
        row["days"] = (due - today).days
        kind = ("overdue" if due < today else "today" if due == today else
                "soon" if due <= horizon else "later")
        out[kind].append(((due, name_key(rec)), row))
    return {k: [row for _, row in sorted(v, key=lambda x: x[0])] for k, v in out.items()}


def requests(records: Iterable[Record], today: date) -> List[Dict]:
    """Every pending connection request in records that are not won or lost, oldest first."""
    rows = []
    for rec in records:
        if rec.fields.get("stage") in ("won", "lost"):
            continue
        company = rec.fields.get("company", rec.slug)
        for p in pending(rec):
            sent = clock.partial_start(p["requested"])
            rows.append({"slug": rec.slug, "company": company, "stage": rec.fields.get("stage"),
                         "name": p["name"], "requested": p["requested"],
                         "days": (today - sent).days if sent else None,
                         "profile": p.get("profile"),
                         "search": f"{p['name']} {company}"})
    return sorted(rows, key=lambda r: (r["requested"], r["company"].casefold(),
                                       r["name"].casefold()))


# --- markers ----------------------------------------------------------------------------------

def text_files(root: Path) -> List[Path]:
    """The *.md and *.txt files scanned for markers: not under .git or other dot folders, the
    root's templates/ and hooks/, or this tool's own code; not the root README.md or
    pipeline.md, AGENTS.md or CLAUDE.md anywhere, or a file whose name starts with `_`."""
    code = Path(__file__).resolve().parent
    out = []
    for folder, dirs, files in os.walk(root):
        here = Path(folder)
        at_root = here == root
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")
                         and not (at_root and d in SKIP_ROOT_DIRS)
                         and (here / d).resolve() != code)
        for name in sorted(files):
            if not name.endswith((".md", ".txt")) or name.startswith("_") \
                    or name in SKIP_FILES or (at_root and name in SKIP_ROOT_FILES):
                continue
            out.append(here / name)
    return out


def clean_marker_line(line: str) -> str:
    """A line without a leading `<!--` and trailing `-->`, then without a run of `-*#>` and
    spaces, then without a checkbox."""
    s = line.strip()
    if s.startswith("<!--"):
        s = s[4:]
    if s.endswith("-->"):
        s = s[:-3]
    s = re.sub(r"^[-*#> ]+", "", s)
    s = re.sub(r"^\[[ xX]\]\s*", "", s)
    return s.strip()


def _marker(line: str) -> Optional[str]:
    s = clean_marker_line(line)
    return "TODO" if TODO_RE.match(s) else "FEEDBACK" if FEEDBACK_RE.match(s) else None


def _wrapped(lines: List[str], i: int) -> List[str]:
    """The marker's text: its cleaned line, then the lines that continue it."""
    line = lines[i]
    parts = [clean_marker_line(line)]
    if is_heading(line.lstrip()) or line.rstrip().endswith("-->"):
        return parts
    item = LIST_ITEM_RE.match(line)
    marker_col = len(item.group(1)) if item else None
    for nxt in lines[i + 1:]:
        if not nxt.strip() or BLOCK_START_RE.match(nxt) or _marker(nxt):
            break
        if marker_col is not None and len(nxt) - len(nxt.lstrip()) <= marker_col:
            break
        piece = nxt.strip()
        last = piece.endswith("-->")
        parts.append(piece[:-3].strip() if last else piece)
        if last:
            break
    return parts


def markers_in(text: str, source: str) -> Tuple[List[Dict], List[Dict]]:
    """The TODO and FEEDBACK markers of one file's text."""
    todos, feedback = [], []
    lines = text.split("\n")
    heading, fenced = None, False
    for i, line in enumerate(lines):
        kind = _marker(line)
        if kind == "TODO":
            due = next((m.group(0) for m in ISO_ANYWHERE_RE.finditer(line)
                        if clock.parse_iso(m.group(0))), None)
            todos.append({"source": source, "line": i + 1,
                          "text": " ".join(p for p in _wrapped(lines, i) if p), "due": due})
        elif kind == "FEEDBACK":
            m = FEEDBACK_RE.match(" ".join(p for p in _wrapped(lines, i) if p))
            dm = HEADING_DATE_RE.match(heading or "")
            when = dm.group(1) if dm and clock.partial_start(dm.group(1)) else None
            feedback.append({"source": source, "line": i + 1, "theme": m.group(1),
                             "text": m.group(2), "occasion": heading, "date": when})
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and is_heading(line):
            heading = line.lstrip("#").strip()
    return todos, feedback


def markers(root: Path) -> Tuple[List[Dict], List[Dict]]:
    """Every TODO (dated ones first, by date) and every FEEDBACK point (newest first) in the
    repository's text files."""
    todos, feedback = [], []
    for path in text_files(root):
        t, f = markers_in(path.read_text(encoding="utf-8", errors="replace"),
                          path.relative_to(root).as_posix())
        todos += t
        feedback += f
    todos.sort(key=lambda t: (t["due"] is None, t["due"] or "", t["source"], t["line"]))
    feedback.sort(key=lambda f: (f["source"], f["line"]))
    feedback.sort(key=lambda f: f["date"] or "", reverse=True)
    return todos, feedback


# --- the rollup -------------------------------------------------------------------------------

def _cell(text: Optional[str]) -> str:
    return (text or "").replace("|", "\\|")


def _money(value: float) -> str:
    return str(int(value)) if value == int(value) else f"{value:.2f}"


def rollup(records: Iterable[Record]) -> str:
    """pipeline.md: a line of totals, then one table per stage after prospect that has records,
    in schema order. No timestamp, so it changes only when a deal does."""
    records = list(records)
    by_stage: Dict[str, List[Record]] = {s: [] for s in schema.STAGES}
    for rec in records:
        if rec.fields.get("stage") in by_stage:
            by_stage[rec.fields["stage"]].append(rec)
    open_deals = [r for s in schema.OPEN_STAGES for r in by_stage[s]]
    deals = sum(len(v) for s, v in by_stage.items() if s != "prospect")
    totals = f"**{len(open_deals)} open** · {deals} deals · {len(by_stage['prospect'])} prospects"
    sizes = [number(r.fields["value_eur"]) if r.fields.get("value_eur") else None
             for r in open_deals]
    if open_deals:
        unsized = sum(1 for s in sizes if s is None)
        totals += f" · **€ {_money(sum(s for s in sizes if s is not None))} pipeline**"
        totals += f" ({unsized} unsized)" if unsized else ""
    out = ["# Pipeline", "", f"_Generated from {RECORDS}/*/company.md by `crm gen`; do not edit._",
           "", totals]
    for stage in schema.STAGES[1:]:
        rows = sorted(by_stage[stage], key=lambda r: (not r.fields.get("next_date"),
                                                      r.fields.get("next_date", ""),
                                                      name_key(r)))
        if not rows:
            continue
        out += ["", f"## {stage} ({len(rows)})", ""]
        if stage == "lost":
            out += ["| Company | Reason | € | Record |", "|---|---|---|---|"]
        else:
            out += ["| Company | Next action | Due | € | Owner | Record |",
                    "|---|---|---|---|---|---|"]
        for r in rows:
            f = r.fields
            link = f"[{r.slug}]({r.path})"
            cells = ([f.get("company"), f.get("lost_reason"), f.get("value_eur"), link]
                     if stage == "lost" else
                     [f.get("company"), f.get("next_action"), f.get("next_date"),
                      f.get("value_eur"), f.get("owner"), link])
            out.append("| " + " | ".join(_cell(c) for c in cells) + " |")
    return "\n".join(out) + "\n"


# --- search -----------------------------------------------------------------------------------

def fold(text: str) -> str:
    """Text without accents and case, for matching."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def find(records: Iterable[Record], text: str) -> List[Tuple[Record, List[str]]]:
    """Records whose slug, header fields, or people's names, emails or other fields contain the
    text (ignoring accents and case), with what matched."""
    key = fold(text.strip())
    out = []
    for rec in records:
        hits = [f"slug {rec.slug}"] if key in fold(rec.slug) else []
        hits += [f"{k}: {v}" for k, v in rec.fields.items() if key in fold(v)]
        for p in rec.people:
            hits += [f"person {p.get('name', '')}" + ("" if k == "name" else f", {k}: {v}")
                     for k, v in p.items() if key in fold(v)]
        if key and hits:
            out.append((rec, hits))
    return out
