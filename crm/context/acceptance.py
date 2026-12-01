#!/usr/bin/env python3
"""Acceptance test for a build of the agent-kept CRM: the command contract of ESSENCE.md,
Appendix E, with the reference schema of Appendix B, against the fixtures beside this file.

usage:  python3 acceptance.py <the command that runs your build's CLI ...>
e.g.    python3 acceptance.py python3 /abs/path/to/crm.py
        python3 acceptance.py env PYTHONPATH=/abs/path python3 -m crm

Every check copies fixtures/ into a fresh temporary git repository and runs the command there
(the working directory is the repository root), with CRM_TODAY set so dates are fixed and
CRM_OWNER=alex. Needs Python 3.9+ and git. Prints PASS or FAIL per check and ends with ACCEPTED
(exit 0) only if every check passed.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
CMD: list[str] = []
CHECKS = []


def check(fn):
    CHECKS.append(fn)
    return fn


class Repo:
    """A temporary git repository holding a copy of the fixtures, committed once."""

    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="crm-acceptance-"))
        shutil.copytree(FIXTURES, self.dir, dirs_exist_ok=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Acceptance")
        self.git("config", "user.email", "acceptance@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "fixtures")

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def git(self, *args) -> str:
        r = subprocess.run(["git", *args], cwd=self.dir, capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(f"git {' '.join(args)} failed: {r.stderr}")
        return r.stdout

    def run(self, *args, today="2026-03-14", ok=True) -> subprocess.CompletedProcess:
        env = {**os.environ, "CRM_TODAY": today, "CRM_OWNER": "alex"}
        r = subprocess.run([*CMD, *args], cwd=self.dir, capture_output=True, text=True,
                           env=env, timeout=120)
        if ok is True and r.returncode != 0:
            raise AssertionError(f"`crm {' '.join(args)}` exited {r.returncode}:\n{r.stdout}{r.stderr}")
        if ok is False and r.returncode == 0:
            raise AssertionError(f"`crm {' '.join(args)}` should have been refused:\n{r.stdout}{r.stderr}")
        return r

    def json(self, *args, today="2026-03-14"):
        out = self.run(*args, today=today).stdout
        try:
            return json.loads(out)
        except ValueError:
            raise AssertionError(f"`crm {' '.join(args)}` did not print JSON:\n{out[:500]}")

    def path(self, slug: str) -> Path:
        return self.dir / "companies" / slug / "company.md"

    def text(self, slug: str) -> str:
        return self.path(slug).read_text(encoding="utf-8")

    def write(self, slug: str, text: str):
        self.path(slug).write_text(text, encoding="utf-8")

    def show(self, slug: str, today="2026-03-14") -> dict:
        return self.json("show", slug, "--json", today=today)


def header(text: str) -> dict:
    """The record's header fields (people left out), read with the essence's grammar."""
    lines = text.split("\n")
    assert lines[0] == "---", "a record starts with ---"
    out = {}
    for line in lines[1:]:
        if line == "---":
            break
        m = re.match(r"^([a-z_]+): (.*)$", line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def unchanged(repo: Repo, slug: str, before: str):
    assert repo.text(slug) == before, f"{slug} changed although the change was refused"


def eq(got, want, what):
    assert got == want, f"{what}: expected {want!r}, got {got!r}"


# --- the checks ------------------------------------------------------------------------

@check
def fixtures_pass_the_check(r: Repo):
    r.run("check")


@check
def a_header_out_of_order_fails_until_fmt(r: Repo):
    before = r.text("harbour-cinema")
    lines = before.split("\n")
    i, j = lines.index("company: Harbour Cinema"), lines.index("stage: demo")
    lines[i], lines[j] = lines[j], lines[i]
    r.write("harbour-cinema", "\n".join(lines))
    out = r.run("check", ok=False)
    assert "harbour-cinema" in out.stdout + out.stderr, "check should name the record"
    r.run("fmt", "harbour-cinema")
    eq(r.text("harbour-cinema"), before, "the record after fmt")
    r.run("check")


@check
def the_check_refuses_broken_records(r: Repo):
    base = r.text("ironwood-clinics")
    breaks = {
        "an unknown stage": base.replace("stage: discovery", "stage: dreaming"),
        "an unknown field": base.replace("owner: alex\n", "owner: alex\ncolour: blue\n"),
        "no owner past prospect": base.replace("owner: alex\n", ""),
        "lost without a reason": base.replace("stage: discovery", "stage: lost"),
        "a reason without lost": base.replace("priority: 1\n", "lost_reason: timing\npriority: 1\n"),
        "a date that is not real": base.replace("next_date: 2026-03-09", "next_date: 2026-02-30"),
        "a bad email": base.replace("    email: tomas.reed@ironwood.example", "    email: Tomas at the clinic"),
        "a person date that is not real": base.replace("    email: tomas.reed@ironwood.example\n",
                                                       "    email: tomas.reed@ironwood.example\n    connected: 2026-13\n"),
        "a note in the future": base.replace("### 2026-03-06 Discovery", "### 2026-04-06 Discovery"),
        "an undated note": base.replace("### 2026-03-06 Discovery", "### Discovery"),
        "a fence never closed": base.rstrip("\n") + "\n\n```message\nHi Tomas,\n",
        "a person listed twice": base.replace("---\n\n## Notes", "  - name: tomas reed\n---\n\n## Notes"),
    }
    for what, text in breaks.items():
        assert text != base, f"fixture edit for {what!r} did not apply"
        r.write("ironwood-clinics", text)
        res = r.run("check", ok=None)
        assert res.returncode != 0, f"check passed {what}"
    r.write("ironwood-clinics", base)
    r.run("check")


@check
def new_records(r: Repo):
    r.run("new", "acme-tools", "--company", "Acme Tools", "--source", "acceptance test", "--owner", "alex")
    text = r.text("acme-tools")
    h = header(text)
    eq(h.get("company"), "Acme Tools", "company")
    eq(h.get("stage"), "contact", "default stage")
    eq(h.get("owner"), "alex", "owner")
    eq(h.get("source"), "acceptance test", "source")
    for section in ("## Notes", "## Draft outreach", "## Context"):
        assert section in text, f"a new record has {section}"
    r.run("new", "maple-hall", "--company", "Maple Hall", "--source", "list", "--stage", "prospect")
    h = header(r.text("maple-hall"))
    assert "owner" not in h, "a new prospect gets no owner"
    r.run("new", "beta-works", "--company", "Beta Works", "--source", "list")
    eq(header(r.text("beta-works")).get("owner"), "alex", "the default owner comes from CRM_OWNER")
    r.run("new", "acme-tools", "--company", "Acme Again", "--source", "x", ok=False)
    r.run("new", "Bad Slug", "--company", "Bad", "--source", "x", ok=False)
    assert not (r.dir / "companies" / "Bad Slug").exists(), "a refused record leaves no folder"
    r.run("check")


@check
def refused_changes_leave_the_file_alone(r: Repo):
    before = r.text("saltmarsh-logistics")
    r.run("set", "saltmarsh-logistics", "stage=bogus", ok=False)
    unchanged(r, "saltmarsh-logistics", before)
    r.run("set", "saltmarsh-logistics", "colour=blue", ok=False)
    unchanged(r, "saltmarsh-logistics", before)
    r.run("set", "saltmarsh-logistics", "next_action=two\nlines", ok=False)
    unchanged(r, "saltmarsh-logistics", before)
    r.run("set", "saltmarsh-logistics", "next_date=next week", ok=False)
    unchanged(r, "saltmarsh-logistics", before)
    r.run("set", "saltmarsh-logistics", "lost_reason=timing", ok=None)     # cleared again: not lost
    unchanged(r, "saltmarsh-logistics", before)


@check
def dates_take_plus_n_and_today_and_empty_clears(r: Repo):
    r.run("set", "saltmarsh-logistics", "next_date=+4", today="2026-03-10")
    eq(header(r.text("saltmarsh-logistics")).get("next_date"), "2026-03-14", "+4 from 2026-03-10")
    r.run("set", "saltmarsh-logistics", "next_date=today", today="2026-03-11")
    eq(header(r.text("saltmarsh-logistics")).get("next_date"), "2026-03-11", "today")
    r.run("set", "saltmarsh-logistics", "next_date=")
    text = r.text("saltmarsh-logistics")
    assert "next_date" not in header(text), "an empty value clears the field"
    assert "\nnext_date:" not in text, "a cleared field is left out of the file"
    r.run("check")


@check
def parking_sets_a_revisit_three_months_out(r: Repo):
    r.run("set", "ironwood-clinics", "stage=parked", today="2026-11-30")
    h = header(r.text("ironwood-clinics"))
    eq(h.get("stage"), "parked", "stage")
    eq(h.get("next_action"), "Revisit", "next_action after parking")
    eq(h.get("next_date"), "2027-02-28", "revisit date from 2026-11-30 (month end clamped)")
    r.run("set", "harbour-cinema", "stage=parked", "next_action=Call after the summer", today="2026-03-14")
    h = header(r.text("harbour-cinema"))
    eq(h.get("next_action"), "Call after the summer", "a next_action given with the move is kept")
    eq(h.get("next_date"), "2026-06-14", "the revisit date fills the part not given")
    r.run("check", today="2026-11-30")


@check
def lost_takes_a_reason_and_leaving_lost_clears_it(r: Repo):
    before = r.text("ironwood-clinics")
    r.run("lost", "ironwood-clinics", "bored", "no", ok=False)
    unchanged(r, "ironwood-clinics", before)
    r.run("lost", "ironwood-clinics", "timing", "Budget frozen until autumn")
    h = header(r.text("ironwood-clinics"))
    eq(h.get("stage"), "lost", "stage")
    eq(h.get("lost_reason"), "timing", "lost_reason")
    assert "next_action" not in h and "next_date" not in h, "lost clears the next step"
    note = r.show("ironwood-clinics")["notes"][0]
    eq((note["date"], note["title"]), ("2026-03-14", "marked lost: timing"), "the newest note")
    assert "Budget frozen until autumn" in r.text("ironwood-clinics"), "the why is in the note"
    r.run("set", "ironwood-clinics", "stage=contact")
    assert "lost_reason" not in header(r.text("ironwood-clinics")), "leaving lost clears the reason"
    r.run("check")


@check
def notes_go_newest_first_and_plain_lines_become_bullets(r: Repo):
    r.run("log", "saltmarsh-logistics", "Second look at the depots", "--date", "2026-03-01",
          "--body", "first point\n- already a bullet")
    dates = [n["date"] for n in r.show("saltmarsh-logistics")["notes"]]
    eq(dates, ["2026-03-10", "2026-03-01", "2026-02-21"], "note dates in order")
    text = r.text("saltmarsh-logistics")
    assert "### 2026-03-01 Second look at the depots\n- first point\n- already a bullet" in text, \
        "the note's heading and bullets"
    r.run("log", "saltmarsh-logistics", "Later the same day", "--date", "2026-03-10")
    notes = r.show("saltmarsh-logistics")["notes"]
    eq(notes[0]["title"], "Later the same day", "a later note of the same day goes on top")
    r.run("log", "saltmarsh-logistics", "Call booked", "--next", "Prepare the call", "--due", "+3")
    h = header(r.text("saltmarsh-logistics"))
    eq((h.get("next_action"), h.get("next_date")), ("Prepare the call", "2026-03-17"), "log --next --due")
    r.run("log", "saltmarsh-logistics", "Odd body", "--body", "## not a heading")
    assert "\n- ## not a heading" in r.text("saltmarsh-logistics"), "a plain line, even a heading, becomes a bullet"
    eq(r.show("saltmarsh-logistics")["sections"], ["Notes", "Draft outreach", "Context"],
       "a note never ends the Notes section")
    r.run("log", "juniper-library", "First note in an empty Notes section", "--date", "2026-03-12")
    eq(r.show("juniper-library")["notes"][0]["title"], "First note in an empty Notes section",
       "a note in an empty Notes section")
    r.run("check")


@check
def show_json_has_the_contract_shape(r: Repo):
    s = r.show("ironwood-clinics")
    for key in ("slug", "fields", "people", "notes", "messages", "sections"):
        assert key in s, f"show --json has {key!r}"
    eq(s["slug"], "ironwood-clinics", "slug")
    eq(s["fields"].get("stage"), "discovery", "fields.stage")
    assert "people" not in s["fields"], "fields leave the people out"
    eq([p["name"] for p in s["people"]], ["Tomas Reed"], "people")
    eq([m["index"] for m in s["messages"]], [1, 2], "message numbers")
    eq(s["messages"][0]["label"], "Email to Tomas after the call", "the bold lead-in is the label")
    assert s["messages"][0]["text"].startswith("To: tomas.reed@ironwood.example\nSubject: "), \
        "an email draft's text keeps its header lines"
    eq(s["messages"][0]["section"], "Draft outreach", "the message's section")
    eq(s["sections"], ["Notes", "Draft outreach", "Context"], "sections")
    lines = r.text("ironwood-clinics").split("\n")
    line = s["notes"][0]["line"]
    assert lines[line - 1].startswith("### 2026-03-06"), f"note line {line} points at its heading"


@check
def mark_sent_moves_the_draft_into_a_quoted_note(r: Repo):
    before = r.text("saltmarsh-logistics")
    r.run("sent", "saltmarsh-logistics", "Hi", ok=False)         # the start of both drafts' text
    r.run("sent", "saltmarsh-logistics", "zzz", ok=False)        # the start of none
    r.run("sent", "saltmarsh-logistics", "3", ok=False)          # there are two
    unchanged(r, "saltmarsh-logistics", before)
    r.run("sent", "saltmarsh-logistics", "Follow-up", "--next", "Park if no reply", "--due", "+6")
    s = r.show("saltmarsh-logistics")
    eq([m["label"] for m in s["messages"]], ["Connection note to Ravi"], "drafts left")
    eq((s["notes"][0]["date"], s["notes"][0]["title"]), ("2026-03-14", "sent: Follow-up, +4 days (if quiet)"),
       "the new note")
    text = r.text("saltmarsh-logistics")
    draft_part = text.split("## Draft outreach", 1)[1]
    assert "**Follow-up, +4 days (if quiet):**" not in draft_part, "the lead-in left the drafts"
    note = text.split("### 2026-03-14 sent: Follow-up, +4 days (if quiet)", 1)[1].split("\n### ", 1)[0]
    assert "> Hi Ada,\n>\n> One more thought" in note, "the draft is quoted line by line, a blank line as >"
    h = header(text)
    eq((h.get("next_action"), h.get("next_date")), ("Park if no reply", "2026-03-20"), "the next step")
    r.run("check")
    r.run("sent", "ironwood-clinics", "2", "--to", "Tomas Reed")       # a connection note, by number
    r.run("sent", "ironwood-clinics", "Email", "--to", "Tomas Reed", ok=False)   # --to on an email
    r.run("sent", "ironwood-clinics", "Email")
    text = r.text("ironwood-clinics")
    assert "> To: tomas.reed@ironwood.example" in text, "an email is quoted with its header lines"
    eq(r.show("ironwood-clinics")["messages"], [], "no drafts left")
    r.run("check")


@check
def invitations_wait_on_their_own_list_until_accepted(r: Repo):
    r.run("sent", "northgate-school", "Connection note")
    s = r.show("northgate-school")
    pat = next(p for p in s["people"] if p["name"] == "Pat Lindgren")
    eq(pat.get("requested"), "2026-03-14", "the greeted person's requested date")
    eq(s["fields"].get("next_action"), "Send the first message once Pat accepts", "the next step")
    assert "next_date" not in s["fields"], "an invitation's next step has no date"
    due = r.json("due", "--json")
    assert any(q["slug"] == "northgate-school" and q["name"] == "Pat Lindgren" for q in due["requests"]), \
        "the invitation is on the requests list"
    assert all(c["slug"] != "northgate-school" for c in due["no_action"]), \
        "a deal waiting on an invitation is not under no next date"
    r.run("accepted", "northgate-school", "Pat Lindgren", today="2026-03-16")
    s = r.show("northgate-school", today="2026-03-16")
    pat = next(p for p in s["people"] if p["name"] == "Pat Lindgren")
    eq(pat.get("connected"), "2026-03-16", "connected")
    eq((s["fields"].get("next_action"), s["fields"].get("next_date")),
       ("Send the first message to Pat", "2026-03-16"), "the next step after acceptance")
    eq(s["notes"][0]["title"], "Pat Lindgren accepted the connection request", "the acceptance note")
    r.run("accepted", "northgate-school", "Pat Lindgren", today="2026-03-16", ok=False)
    r.run("check", today="2026-03-16")


@check
def an_invitation_keeps_a_dated_next_step(r: Repo):
    r.run("sent", "saltmarsh-logistics", "Connection note")
    s = r.show("saltmarsh-logistics")
    ravi = next(p for p in s["people"] if p["name"] == "Ravi Okafor")
    eq(ravi.get("requested"), "2026-03-14", "the greeted person's requested date")
    eq((s["fields"].get("next_action"), s["fields"].get("next_date")),
       ("Follow up with Ada if no reply", "2026-03-14"), "the other thread's dated step stays")
    due = r.json("due", "--json")
    assert [c["slug"] for c in due["today"]] == ["saltmarsh-logistics"], "the deal stays due today"
    assert any(q["slug"] == "saltmarsh-logistics" for q in due["requests"]), "and its invitation is listed"
    r.run("accepted", "saltmarsh-logistics", "Ravi", today="2026-03-16")       # a unique first name
    ravi = next(p for p in r.show("saltmarsh-logistics", today="2026-03-16")["people"] if p["name"] == "Ravi Okafor")
    eq(ravi.get("connected"), "2026-03-16", "accepted by first name")
    r.run("check", today="2026-03-16")


@check
def an_invitation_greeting_nobody_needs_to(r: Repo):
    before = r.text("ironwood-clinics")
    r.run("sent", "ironwood-clinics", "Connection note", ok=False)
    unchanged(r, "ironwood-clinics", before)
    r.run("sent", "ironwood-clinics", "Connection note", "--to", "Mira Stenvall")
    s = r.show("ironwood-clinics")
    mira = next(p for p in s["people"] if p["name"] == "Mira Stenvall")
    eq(mira.get("requested"), "2026-03-14", "a new person is added with requested")
    eq(s["fields"].get("next_date"), "2026-03-09", "a dated next step stays")
    r.run("check")


@check
def accepting_opens_the_deal(r: Repo):
    r.run("accepted", "quarry-lane-bakery", "Noor Haddad")
    h = header(r.text("quarry-lane-bakery"))
    eq(h.get("stage"), "contact", "a parked deal goes back to contact")
    eq((h.get("next_action"), h.get("next_date")), ("Send the first message to Noor", "2026-03-14"), "next step")
    r.run("person", "juniper-library", "Eino Saarnio", "requested=2026-03-10")
    r.run("accepted", "juniper-library", "Eino Saarnio")
    h = header(r.text("juniper-library"))
    eq((h.get("stage"), h.get("owner")), ("contact", "alex"), "a prospect becomes a deal with the default owner")
    assert "juniper-library" in [c["slug"] for c in r.json("due", "--json")["today"]], "and is due today"
    r.run("check")


@check
def people_are_added_changed_and_removed(r: Repo):
    r.run("person", "harbour-cinema", "Liisa Example", "title=Finance Manager", "role=buyer")
    p = next(p for p in r.show("harbour-cinema")["people"] if p["name"] == "Liisa Example")
    eq((p.get("title"), p.get("role")), ("Finance Manager", "buyer"), "the new person")
    r.run("person", "harbour-cinema", "liisa example", "thread=bench")
    people = r.show("harbour-cinema")["people"]
    eq(len(people), 2, "a name matches ignoring case")
    before = r.text("harbour-cinema")
    r.run("person", "harbour-cinema", "Liisa Example", "role=boss", ok=False)
    unchanged(r, "harbour-cinema", before)
    r.run("person", "harbour-cinema", "Liisa Example", "name=", ok=False)
    unchanged(r, "harbour-cinema", before)
    r.run("person", "harbour-cinema", "Liisa Example", "--rm")
    eq([p["name"] for p in r.show("harbour-cinema")["people"]], ["Mira Stenvall"], "after --rm")
    r.run("person", "harbour-cinema", "Nobody Here", "--rm", ok=False)
    r.run("check")


@check
def due_buckets(r: Repo):
    d = r.json("due", "--json")
    slugs = {k: [c["slug"] for c in d[k]] for k in ("overdue", "today", "soon", "later", "no_action")}
    eq(slugs["overdue"], ["ironwood-clinics"], "overdue")
    eq(slugs["today"], ["saltmarsh-logistics"], "today")
    eq(slugs["soon"], ["harbour-cinema", "quarry-lane-bakery"], "soon (a parked revisit within 7 days included)")
    eq(slugs["later"], ["fernhill-co-op"], "later")
    eq(slugs["no_action"], ["northgate-school"], "no next date (an undated deal waiting on an invitation left out)")
    eq([(q["slug"], q["name"], q["requested"]) for q in d["requests"]],
       [("quarry-lane-bakery", "Noor Haddad", "2026-02-01"), ("kettle-works", "Sam Ostrander", "2026-03-05")],
       "requests, oldest first, lost deals left out")
    c = d["overdue"][0]
    eq((c["company"], c["stage"], c["next_action"], c["next_date"]),
       ("Ironwood Clinics", "discovery", "Send Tomas the notes from the call", "2026-03-09"), "a bucket entry")


@check
def todo_markers(r: Repo):
    todos = r.json("due", "--json")["todos"]
    found = sorted((t["source"], t["due"] or "") for t in todos)
    eq(found, [("companies/saltmarsh-logistics/company.md", "2026-03-20"),
               ("plans/notes.md", ""), ("plans/notes.md", "2026-03-20")],
       "TODO markers (README and _ files skipped, a sentence mentioning TODO is not one)")
    wrapped = next(t for t in todos if t["due"] is None)
    assert "projector budget" in wrapped["text"], "a wrapped TODO runs to the end of its item"
    assert wrapped["text"].startswith("TODO"), "the text starts at TODO"
    eq(wrapped["line"], 5, "the TODO's line")


@check
def the_rollup_is_generated_and_has_no_timestamp(r: Repo):
    r.run("gen")
    first = (r.dir / "pipeline.md").read_text(encoding="utf-8")
    for name in ("Saltmarsh Logistics", "Ironwood Clinics", "Fernhill Co-op", "Brightwater Ferries"):
        assert name in first, f"the rollup lists {name}"
    assert "Juniper Library" not in first, "prospects are not in the rollup"
    r.run("gen", today="2027-01-01")
    eq((r.dir / "pipeline.md").read_text(encoding="utf-8"), first, "the rollup on another day")
    r.run("gen", "--check")
    r.run("set", "fernhill-co-op", "next_action=Chase the proposal")
    r.run("gen", "--check", ok=False)
    r.run("gen")
    r.run("gen", "--check")


@check
def the_staged_check_reads_the_index(r: Repo):
    good = r.text("harbour-cinema")
    r.write("harbour-cinema", good.replace("stage: demo", "stage: dreaming"))
    r.git("add", "companies/harbour-cinema/company.md")
    r.write("harbour-cinema", good)
    r.run("check")
    r.run("check", "--staged", ok=False)
    r.git("add", "companies/harbour-cinema/company.md")
    r.run("check", "--staged")


@check
def history_is_read_by_meaning(r: Repo):
    r.run("set", "saltmarsh-logistics", "stage=discovery")
    r.git("commit", "-qam", "saltmarsh-logistics: discovery")
    r.write("saltmarsh-logistics", r.text("saltmarsh-logistics") + "\nA line of prose.\n")
    r.git("commit", "-qam", "saltmarsh-logistics: prose only")
    h = r.json("history", "saltmarsh-logistics", "--json")
    subjects = [e["subject"] for e in h]
    assert "saltmarsh-logistics: prose only" not in subjects, "a commit with no change by meaning is not listed"
    eq(subjects[0], "saltmarsh-logistics: discovery", "the newest entry")
    assert {"kind": "field", "key": "stage", "old": "contact", "new": "discovery"}.items() <= \
        next(c for c in h[0]["changes"] if c["kind"] == "field").items(), "the stage change"
    eq(h[-1]["changes"][0]["kind"], "created", "the oldest entry creates the record")
    r.run("log", "saltmarsh-logistics", "Call with Ada")
    h = r.json("history", "saltmarsh-logistics", "--json")
    eq(h[0]["commit"], "", "an uncommitted change is listed first")
    assert any(c["kind"] == "note" and c["key"] == "2026-03-14" and c["new"] == "Call with Ada"
               for c in h[0]["changes"]), "the uncommitted note"
    r.git("commit", "-qam", "saltmarsh-logistics: call")
    r.git("mv", "companies/saltmarsh-logistics", "companies/saltmarsh")
    r.git("commit", "-qm", "saltmarsh: renamed")
    h = r.json("history", "saltmarsh", "--json")
    assert h and h[-1]["changes"][0]["kind"] == "created" and h[-1]["subject"] == "fixtures", \
        "history follows the rename back to the first commit"


@check
def listing(r: Repo):
    rows = r.json("ls", "--json")
    eq([x["slug"] for x in rows],
       ["ironwood-clinics", "saltmarsh-logistics", "harbour-cinema", "fernhill-co-op",
        "kettle-works", "northgate-school"],
       "ls: open deals by next_date, undated last, then by name")
    eq(rows[0].get("stage"), "discovery", "ls rows carry the header fields")
    eq([x["slug"] for x in r.json("ls", "--prospects", "--json")], ["juniper-library"], "ls --prospects")
    eq(len(r.json("ls", "--all", "--json")), 11, "ls --all")
    out = r.run("find", "Fernhill").stdout
    assert "saltmarsh-logistics" in out and "fernhill-co-op" in out, "find matches names and people"


# --- running -----------------------------------------------------------------------------

def main() -> int:
    global CMD
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    CMD = sys.argv[1:]
    if not shutil.which("git"):
        print("git is needed")
        return 2
    failed = 0
    for fn in CHECKS:
        repo = Repo()
        try:
            fn(repo)
            print(f"PASS {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {fn.__name__}: {e}")
        except Exception:  # noqa: BLE001
            failed += 1
            print(f"FAIL {fn.__name__}: {traceback.format_exc(limit=2)}")
        finally:
            repo.close()
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    if failed:
        return 1
    print("ACCEPTED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
