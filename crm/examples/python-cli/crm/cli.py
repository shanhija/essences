"""The `crm` command (Appendix E): reading commands with JSON output for the agent, and changing
commands over the operations. A change is checked before it is written and never committed; a
refused change exits non-zero with the reason and leaves every file as it was."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Dict, List

from . import clock, schema, views
from .check import check_text, format_problems
from .history import history
from .model import Draft, ParseError, Record, parse, read_body, recipient, render
from .ops import (accept_invitation, add_note, mark_sent, new_record, pick_draft, remove_person,
                  save, send_invitation, set_fields, set_lost, upsert_person)
from .store import (ROLLUP, Refused, find_root, load, parse_all, read_text, relpath, slugs,
                    staged_files, write_atomic)

SLOT_RE = re.compile(r"\[[^\]\n]+\](?!\()")


class Ctx:
    """What every command needs: the repository root and today."""

    def __init__(self, root: Path, today: date):
        self.root, self.today = root, today


def out_json(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def pairs(items: List[str]) -> Dict[str, str]:
    """`key=value` arguments as a dict; an empty value is kept (it clears)."""
    out = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key.strip():
            raise Refused(f"{item!r} is not key=value")
        out[key.strip()] = value
    return out


def records(ctx: Ctx) -> List[Record]:
    """Every record that parses; the others are named on stderr."""
    recs, broken = parse_all((relpath(s), read_text(ctx.root, s)) for s in slugs(ctx.root))
    for path, err in broken:
        print(f"crm: {path} does not parse and is left out: {err}", file=sys.stderr)
    return recs


def report(rec: Record, what: str, changes=()) -> None:
    for key, old, new in changes:
        print(f"{rec.slug}: {key}: {old or '(empty)'} -> {new or '(empty)'}")
    print(f"{rec.slug}: {what}")


def finish(ctx: Ctx, rec: Record, what: str, changes=()) -> int:
    """Save a changed record and say what happened."""
    if save(ctx.root, rec, ctx.today):
        report(rec, what, changes)
    else:
        print(f"{rec.slug}: nothing changed")
    return 0


# --- reading ----------------------------------------------------------------------------------

def cmd_ls(ctx: Ctx, a) -> int:
    recs = records(ctx)
    if a.all:
        chosen = recs
    elif a.prospects:
        chosen = [r for r in recs if r.fields.get("stage") == "prospect"]
    elif a.closed:
        chosen = [r for r in recs if r.fields.get("stage") in ("won", "lost")]
    elif a.stage:
        wanted = {s.strip() for item in a.stage for s in item.split(",")}
        chosen = [r for r in recs if r.fields.get("stage") in wanted]
    else:
        chosen = [r for r in recs if r.fields.get("stage") in schema.OPEN_STAGES]
    if a.q:
        hits = {r.slug for r, _ in views.find(chosen, a.q)}
        chosen = [r for r in chosen if r.slug in hits]
    chosen.sort(key=lambda r: (not r.fields.get("next_date"), r.fields.get("next_date", ""),
                               views.name_key(r)))
    if a.json:
        out_json([{"slug": r.slug, **r.fields, "people": len(r.people)} for r in chosen])
        return 0
    for r in chosen:
        f = r.fields
        print(f"{f.get('next_date', ''):10}  {r.slug:28} {f.get('stage', ''):9}  "
              f"{f.get('next_action', '')}")
    return 0


def message_info(rec: Record, d: Draft) -> Dict:
    """A draft as `show --json` gives it, with the checks worth making before it is pasted."""
    email = d.email
    who = recipient(rec, d)
    warnings = [f"unfilled slot {s}" for s in SLOT_RE.findall(d.text)]
    if d.is_connection_note and len(d.text) > schema.CONNECTION_NOTE_CAP:
        warnings.append(f"{len(d.text)} characters, over the connection note cap of "
                        f"{schema.CONNECTION_NOTE_CAP}")
    if d.label is None:
        warnings.append("no label: give it a bold lead-in paragraph")
    return {"index": d.index, "label": d.label, "section": d.section, "heading": d.heading,
            "text": d.text, "email": email, "connection_note": d.is_connection_note,
            "recipient": who["name"] if who else None, "chars": len(d.text),
            "warnings": warnings}


def cmd_show(ctx: Ctx, a) -> int:
    rec = load(ctx.root, a.slug)
    body = read_body(rec.body)
    notes = body.notes if a.full else body.notes[:schema.NOTES_SHOWN]
    messages = [message_info(rec, d) for d in body.drafts]
    if a.json:
        out_json({"slug": rec.slug, "path": rec.path, "fields": rec.fields,
                  "people": rec.people,
                  "notes": [{"date": n.date, "title": n.title, "line": rec.body_line + n.start}
                            for n in notes],
                  "notes_total": len(body.notes), "messages": messages,
                  "sections": [s.title for s in body.sections], "comments": body.comments})
        return 0
    print(f"{rec.slug}  ({rec.path})")
    for key, value in rec.fields.items():
        print(f"  {key}: {value}")
    if rec.people:
        print("people:")
        for p in rec.people:
            rest = " · ".join(f"{k} {v}" if k in ("priority", "requested", "connected") else v
                              for k, v in p.items() if k != "name")
            print(f"  {p.get('name', '?')}" + (f": {rest}" if rest else ""))
    print(f"notes ({len(notes)} of {len(body.notes)}, newest first):")
    for n in notes:
        print(f"  line {rec.body_line + n.start}: {n.date or '(no date)'} {n.title}")
    print("drafts:" if messages else "drafts: none")
    for m in messages:
        extra = [m["section"] or ""]
        if m["connection_note"]:
            extra.append(f"connection note to {m['recipient'] or '(nobody greeted: use --to)'}, "
                         f"{m['chars']} chars")
        if m["email"]:
            extra.append(f"email to {m['email'].get('to', '?')}")
        print(f"  {m['index']}. {m['label'] or '(no label)'}  [{', '.join(filter(None, extra))}]")
        lines = m["text"].split("\n") if a.full else m["text"].split("\n")[:1]
        for line in lines:
            print(f"       {line}")
        for w in m["warnings"]:
            print(f"       warning: {w}")
    for c in body.comments:
        print(f"comment: {c}")
    return 0


def cmd_due(ctx: Ctx, a) -> int:
    recs = records(ctx)
    groups = views.buckets(recs, ctx.today, a.days)
    reqs = views.requests(recs, ctx.today)
    todos, _ = views.markers(ctx.root)
    if a.json:
        out_json({**groups, "requests": reqs, "todos": todos})
        return 0
    titles = {"overdue": "Overdue", "today": "Due today", "soon": f"Next {a.days} days",
              "later": "Later", "no_action": "No next step (a deliberate wait)"}
    for key, title in titles.items():
        if not groups[key]:
            continue
        print(f"{title}:")
        for row in groups[key]:
            late = f", {-row['days']} days late" if key == "overdue" else ""
            drafts = f" ({row['drafts']} drafts)" if row["drafts"] else ""
            print(f"  {row['next_date'] or '':10}  {row['company']} ({row['stage']}{late}): "
                  f"{row['next_action'] or '-'}{drafts}  [{row['slug']}]")
    if reqs:
        print("Pending connection requests, oldest first:")
        for r in reqs:
            where = r["profile"] or f"search: {r['search']}"
            print(f"  {r['requested']:10}  {r['name']}, {r['company']} ({r['stage']}), "
                  f"{r['days']} days ago  {where}")
    if todos:
        print("TODO:")
        for t in todos:
            print(f"  {t['due'] or '':10}  {t['text']}  [{t['source']}:{t['line']}]")
    return 0


def cmd_find(ctx: Ctx, a) -> int:
    hits = views.find(records(ctx), a.text)
    if a.json:
        out_json([{"slug": r.slug, "company": r.fields.get("company"),
                   "stage": r.fields.get("stage"), "matched": m} for r, m in hits])
        return 0
    for rec, matched in hits:
        print(f"{rec.slug}  {rec.fields.get('company', '')} ({rec.fields.get('stage', '')}): "
              f"{'; '.join(matched)}")
    if not hits:
        print(f"nothing matches {a.text!r}")
    return 0


def cmd_history(ctx: Ctx, a) -> int:
    if not (ctx.root / relpath(a.slug)).is_file():
        raise Refused(f"no record {relpath(a.slug)}")
    entries = history(ctx.root, a.slug, ctx.today)
    if a.json:
        out_json(entries)
        return 0
    for e in entries:
        print(f"{e['date']}  {e['commit'][:8] or 'working':8}  {e['subject']}"
              + (f"  ({e['author']})" if e["author"] else ""))
        for c in e["changes"]:
            print(f"    {describe(c)}")
    return 0


def describe(c: Dict) -> str:
    """One change of a history entry in words."""
    kind = c["kind"]
    if kind == "created":
        return f"created at stage {c['new']}"
    if kind == "field":
        return f"{c['key']}: {c['old'] or '(empty)'} -> {c['new'] or '(empty)'}"
    if kind == "note":
        return f"note: {c['key'] or '(no date)'} {c['new']}"
    if kind == "note-removed":
        return f"note removed: {c['key'] or '(no date)'} {c['old']}"
    if c.get("field") is None:
        return f"person {'added' if c['new'] else 'removed'}: {c['key']}"
    return f"person {c['key']}: {c['field']}: {c['old'] or '(empty)'} -> {c['new'] or '(empty)'}"


def cmd_feedback(ctx: Ctx, a) -> int:
    _, feedback = views.markers(ctx.root)
    if a.json:
        out_json(feedback)
        return 0
    for theme in sorted({f["theme"] for f in feedback}):
        print(f"{theme}:")
        for f in (f for f in feedback if f["theme"] == theme):
            print(f"  {f['date'] or '':10}  {f['text']}  [{f['source']}:{f['line']}]")
    return 0


# --- changing ---------------------------------------------------------------------------------

def cmd_new(ctx: Ctx, a) -> int:
    fields = pairs(a.fields)
    for key in ("source", "stage", "owner", "industry", "value"):
        if getattr(a, key) is not None:
            fields[key] = getattr(a, key)
    rec = new_record(ctx.root, a.slug, a.company, fields, ctx.today,
                     os.environ.get("CRM_OWNER", "").strip())
    print(f"created {rec.path} at stage {rec.fields['stage']}")
    return 0


def cmd_set(ctx: Ctx, a) -> int:
    rec = load(ctx.root, a.slug)
    changes = set_fields(rec, pairs(a.pairs), ctx.today)
    return finish(ctx, rec, "saved", changes)


def cmd_person(ctx: Ctx, a) -> int:
    rec = load(ctx.root, a.slug)
    if a.rm:
        if a.pairs:
            raise Refused("--rm takes no key=value")
        person = remove_person(rec, a.name)
        return finish(ctx, rec, f"removed {person['name']}")
    person, added = upsert_person(rec, a.name, pairs(a.pairs), ctx.today)
    return finish(ctx, rec, f"{'added' if added else 'updated'} {person['name']}")


def next_step(a) -> Dict[str, str]:
    """The next step typed with --next and --due; what is not typed is left alone."""
    updates = {}
    if a.next is not None:
        updates["next_action"] = a.next
    if a.due is not None:
        updates["next_date"] = a.due
    return updates


def cmd_log(ctx: Ctx, a) -> int:
    rec = load(ctx.root, a.slug)
    when = add_note(rec, a.date or "", a.title, a.body or "", today=ctx.today)
    updates = next_step(a)
    if a.stage is not None:
        updates["stage"] = a.stage
    changes = set_fields(rec, updates, ctx.today)
    return finish(ctx, rec, f"note {when} {a.title.strip()}", changes)


def cmd_sent(ctx: Ctx, a) -> int:
    rec = load(ctx.root, a.slug)
    draft = pick_draft(rec, a.draft)
    if draft.is_connection_note:
        who = recipient(rec, draft)
        to = a.to or (who["name"] if who else "")
        if not to:
            raise Refused(f"the connection note ({draft.label}) greets nobody in the record by "
                          "first name: say who it went to with --to NAME")
        person, changes = send_invitation(rec, draft, to, a.date or "", a.title or "", ctx.today,
                                          a.next, a.due)
        return finish(ctx, rec, f"connection note to {person['name']} marked sent", changes)
    if a.to is not None:
        raise Refused(f"--to is only for a connection note; draft {draft.index} "
                      f"({draft.label}) is not one")
    title = mark_sent(rec, draft, a.date or "", a.title or "", ctx.today)
    changes = set_fields(rec, next_step(a), ctx.today)
    return finish(ctx, rec, f"note: {title}", changes)


def cmd_accepted(ctx: Ctx, a) -> int:
    rec = load(ctx.root, a.slug)
    changes = accept_invitation(rec, a.name, a.date or "", ctx.today,
                                os.environ.get("CRM_OWNER", "").strip())
    return finish(ctx, rec, f"{a.name} accepted", changes)


def cmd_lost(ctx: Ctx, a) -> int:
    rec = load(ctx.root, a.slug)
    changes = set_lost(rec, a.reason, a.why, a.date or "", ctx.today)
    return finish(ctx, rec, f"marked lost: {a.reason}", changes)


# --- the repository ---------------------------------------------------------------------------

def record_files(ctx: Ctx, staged: bool, only: List[str] = ()) -> Dict[str, str]:
    """Record path to text, from the working tree or the index, for all records or `only`."""
    if staged:
        files = staged_files(ctx.root)
    else:
        files = {relpath(s): read_text(ctx.root, s) for s in slugs(ctx.root)}
    if only:
        wanted = {relpath(s) for s in only}
        missing = wanted - set(files)
        if missing:
            raise Refused(f"no record {', '.join(sorted(missing))}")
        files = {p: t for p, t in files.items() if p in wanted}
    return files


def cmd_check(ctx: Ctx, a) -> int:
    files = record_files(ctx, a.staged, a.slugs)
    bad = 0
    for path, text in sorted(files.items()):
        problems = check_text(text, path.split("/")[1], path, ctx.today)
        for line in format_problems(path, problems):
            print(line)
        bad += bool(problems)
    where = "staged " if a.staged else ""
    print(f"{len(files)} {where}records checked, {bad} with problems",
          file=sys.stderr if not bad else sys.stdout)
    return 1 if bad else 0


def cmd_fmt(ctx: Ctx, a) -> int:
    rc = 0
    for slug in a.slugs or slugs(ctx.root):
        text = read_text(ctx.root, slug)
        try:
            rec = parse(text, slug, relpath(slug))
        except ParseError as e:
            for line in format_problems(relpath(slug), e.errors):
                print(line)
            rc = 1
            continue
        canonical = render(rec)
        if canonical != text:
            write_atomic(ctx.root / relpath(slug), canonical)
            print(f"formatted {relpath(slug)}")
    return rc


def cmd_gen(ctx: Ctx, a) -> int:
    recs, broken = parse_all(record_files(ctx, a.staged).items())
    if broken:
        for path, err in broken:
            print(f"{path} does not parse: {err}")
        return 1
    text = views.rollup(recs)
    path = ctx.root / ROLLUP
    if a.staged:
        current = staged_files(ctx.root, only=[ROLLUP]).get(ROLLUP)
    else:
        current = path.read_bytes().decode("utf-8") if path.is_file() else None
    if a.check:
        if current != text:
            print(f"{ROLLUP} is stale: run crm gen")
            return 1
        return 0
    on_disk = path.read_bytes().decode("utf-8") if path.is_file() else None
    if on_disk != text:
        write_atomic(path, text)
        print(f"wrote {ROLLUP}")
    return 0


def cmd_serve(ctx: Ctx, a) -> int:
    print("crm serve: the web UI is not part of this build (see README.md)", file=sys.stderr)
    return 2


# --- the parser -------------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="crm", description="The agent-kept CRM: records under "
                                "companies/<slug>/company.md, checked on every change.")
    sub = p.add_subparsers(dest="command", metavar="command")

    def cmd(name, func, help_text):
        s = sub.add_parser(name, help=help_text, description=help_text)
        s.set_defaults(func=func)
        return s

    s = cmd("ls", cmd_ls, "list the open deals (or others) by next date")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--all", action="store_true", help="every record")
    g.add_argument("--prospects", action="store_true", help="stage prospect")
    g.add_argument("--closed", action="store_true", help="stages won and lost")
    g.add_argument("--stage", action="append", metavar="S", help="these stages (repeatable)")
    s.add_argument("--q", metavar="TEXT", help="only records matching the text")
    s.add_argument("--json", action="store_true")

    s = cmd("show", cmd_show, "one record: fields, people, notes, numbered drafts, comments")
    s.add_argument("slug")
    s.add_argument("--full", action="store_true", help="every note and the drafts' whole text")
    s.add_argument("--json", action="store_true")

    s = cmd("due", cmd_due, "the due buckets, pending invitations and TODO markers")
    s.add_argument("--days", type=int, default=schema.SOON_DAYS, metavar="N")
    s.add_argument("--json", action="store_true")

    s = cmd("find", cmd_find, "records matching a name, slug, field value, person or email")
    s.add_argument("text")
    s.add_argument("--json", action="store_true")

    s = cmd("history", cmd_history, "what changed in a record and when, from git")
    s.add_argument("slug")
    s.add_argument("--json", action="store_true")

    s = cmd("feedback", cmd_feedback, "the FEEDBACK markers by theme, newest first")
    s.add_argument("--json", action="store_true")

    s = cmd("new", cmd_new, "create a record")
    s.add_argument("slug")
    s.add_argument("fields", nargs="*", metavar="key=value", help="more header fields")
    s.add_argument("--company", required=True, metavar="NAME")
    s.add_argument("--source", required=True, metavar="TEXT")
    for opt in ("stage", "owner", "industry", "value"):
        s.add_argument(f"--{opt}", metavar=opt[0].upper())

    s = cmd("set", cmd_set, "set header fields; an empty value clears; dates take +N and today")
    s.add_argument("slug")
    s.add_argument("pairs", nargs="+", metavar="key=value")

    s = cmd("person", cmd_person, "add or update a person, or remove one with --rm")
    s.add_argument("slug")
    s.add_argument("name")
    s.add_argument("pairs", nargs="*", metavar="key=value")
    s.add_argument("--rm", action="store_true")

    s = cmd("log", cmd_log, "add a dated note, and optionally the next step or stage")
    s.add_argument("slug")
    s.add_argument("title")
    s.add_argument("--body", metavar="TEXT")
    s.add_argument("--date", metavar="D")
    s.add_argument("--next", metavar="ACTION")
    s.add_argument("--due", metavar="D")
    s.add_argument("--stage", metavar="S")

    s = cmd("sent", cmd_sent, "mark a draft sent: it moves into a dated note, quoted")
    s.add_argument("slug")
    s.add_argument("draft", metavar="n|label")
    s.add_argument("--date", metavar="D")
    s.add_argument("--title", metavar="T")
    s.add_argument("--to", metavar="NAME", help="who a connection note went to")
    s.add_argument("--next", metavar="ACTION")
    s.add_argument("--due", metavar="D")

    s = cmd("accepted", cmd_accepted, "a connection request was accepted")
    s.add_argument("slug")
    s.add_argument("name")
    s.add_argument("--date", metavar="D")

    s = cmd("lost", cmd_lost, "mark a deal lost with a reason and why")
    s.add_argument("slug")
    s.add_argument("reason", help=" ".join(schema.LOST_REASONS))
    s.add_argument("why")
    s.add_argument("--date", metavar="D")

    s = cmd("check", cmd_check, "check the records (exit 1 on any problem)")
    s.add_argument("slugs", nargs="*", metavar="slug")
    s.add_argument("--staged", action="store_true", help="the records as staged in the index")

    s = cmd("fmt", cmd_fmt, "rewrite records in canonical form")
    s.add_argument("slugs", nargs="*", metavar="slug")

    s = cmd("gen", cmd_gen, f"write the rollup ({ROLLUP})")
    s.add_argument("--check", action="store_true", help="exit 1 if it is stale")
    s.add_argument("--staged", action="store_true", help="from the records as staged")

    cmd("serve", cmd_serve, "the web UI (not part of this build)")
    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        ctx = Ctx(find_root(), clock.today())
        return args.func(ctx, args)
    except Refused as e:
        print(f"crm: {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"crm: {e}", file=sys.stderr)
        return 2
