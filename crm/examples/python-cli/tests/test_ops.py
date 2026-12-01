"""Unit tests of the operations (Appendix D) on records in memory, and of save on a temporary
folder: refusal leaves the file byte for byte as it was."""

import os
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

import support
from crm import ops
from crm.model import read_body, render
from crm.store import Refused

TODAY = support.TODAY

DRAFTS = """
## Notes

### 2026-03-10 sent: Opener
> Hi Ada

## Draft outreach

### Ada

**Follow-up, +4 days (if quiet):**

```message
Hi Ada,

One more thought.
```

### Connection note to Ravi

```message
Hi Ravi, glad to connect.
```

## Context
"""


def notes(rec):
    return [(n.date, n.title) for n in read_body(rec.body).notes]


class SetFields(unittest.TestCase):
    def test_set_and_clear(self):
        rec = support.record("next_action: Call\nnext_date: 2026-03-20\n")
        changes = ops.set_fields(rec, {"next_date": "+4", "next_action": ""}, TODAY)
        self.assertEqual(rec.fields["next_date"], "2026-03-18")
        self.assertNotIn("next_action", rec.fields)
        self.assertEqual(changes, [("next_action", "Call", None),
                                   ("next_date", "2026-03-20", "2026-03-18")])

    def test_refusals(self):
        rec = support.record()
        for updates in ({"colour": "blue"}, {"people": "x"}, {"next_action": "two\nlines"},
                        {"next_date": "next week"}):
            with self.subTest(updates):
                with self.assertRaises(Refused):
                    ops.set_fields(rec, updates, TODAY)

    def test_parking_fills_only_what_the_change_does_not_give(self):
        rec = support.record()
        ops.set_fields(rec, {"stage": "parked"}, date(2026, 11, 30))
        self.assertEqual((rec.fields["next_action"], rec.fields["next_date"]),
                         ("Revisit", "2027-02-28"))
        rec = support.record()
        ops.set_fields(rec, {"stage": "parked", "next_action": "Call in June"}, TODAY)
        self.assertEqual((rec.fields["next_action"], rec.fields["next_date"]),
                         ("Call in June", "2026-06-14"))
        ops.set_fields(rec, {"stage": "parked"}, date(2026, 4, 1))
        self.assertEqual(rec.fields["next_date"], "2026-06-14", "already parked: no new revisit")

    def test_leaving_lost_clears_the_reason(self):
        rec = support.record()
        ops.set_lost(rec, "timing", "Budget frozen", today=TODAY)
        self.assertEqual(rec.fields["lost_reason"], "timing")
        ops.set_fields(rec, {"stage": "contact"}, TODAY)
        self.assertNotIn("lost_reason", rec.fields)


class Notes(unittest.TestCase):
    def test_newest_first_and_a_later_note_of_the_same_day_on_top(self):
        rec = support.record(body="\n## Notes\n\n### 2026-03-10 B\n\n### 2026-02-01 A\n")
        ops.add_note(rec, "2026-03-01", "Between", today=TODAY)
        ops.add_note(rec, "2026-03-10", "Same day, later", today=TODAY)
        ops.add_note(rec, "2026-01-01", "Oldest", today=TODAY)
        self.assertEqual([t for _, t in notes(rec)],
                         ["Same day, later", "B", "Between", "A", "Oldest"])

    def test_creates_the_notes_section_when_missing(self):
        rec = support.record(body="\n## Context\n\nText.\n")
        ops.add_note(rec, "", "First", today=TODAY)
        self.assertEqual(rec.body, "\n## Notes\n\n### 2026-03-14 First\n\n## Context\n\nText.\n")

    def test_plain_lines_become_bullets_and_raw_refuses_headings(self):
        rec = support.record()
        ops.add_note(rec, "", "Call", "plain\n- bullet\n> quote\n## stray heading", today=TODAY)
        self.assertIn("### 2026-03-14 Call\n- plain\n- bullet\n> quote\n- ## stray heading\n",
                      rec.body)
        with self.assertRaises(Refused):
            ops.add_note(rec, "", "Raw", "## heading", raw=True, today=TODAY)

    def test_title_must_be_one_line(self):
        with self.assertRaises(Refused):
            ops.add_note(support.record(), "", "two\nlines", today=TODAY)


class MarkSent(unittest.TestCase):
    def test_moves_the_draft_with_its_lead_in_and_quotes_it(self):
        rec = support.record(body=DRAFTS)
        draft = ops.pick_draft(rec, "follow")
        self.assertEqual(ops.mark_sent(rec, draft, "", "", TODAY),
                         "sent: Follow-up, +4 days (if quiet)")
        self.assertIn("### 2026-03-14 sent: Follow-up, +4 days (if quiet)\n"
                      "- Drafted under: Ada\n\n**Follow-up, +4 days (if quiet):**\n\n"
                      "> Hi Ada,\n>\n> One more thought.\n\n### 2026-03-10", rec.body)
        drafts_part = rec.body.split("## Draft outreach")[1]
        self.assertEqual(drafts_part, "\n\n### Ada\n\n### Connection note to Ravi\n\n"
                         "```message\nHi Ravi, glad to connect.\n```\n\n## Context\n",
                         "a thread heading above a labelled draft stays")

    def test_a_heading_label_goes_with_its_draft(self):
        rec = support.record(body=DRAFTS)
        ops.mark_sent(rec, ops.pick_draft(rec, "2"), "", "", TODAY)
        self.assertTrue(rec.body.endswith("One more thought.\n```\n\n## Context\n"), rec.body)
        self.assertIn("### 2026-03-14 sent: Connection note to Ravi\n> Hi Ravi", rec.body)

    def test_a_heading_label_stays_when_something_follows_the_draft(self):
        rec = support.record(body=DRAFTS.replace("glad to connect.\n```\n",
                                                 "glad to connect.\n```\n\nRavi owns the ERP.\n"))
        ops.mark_sent(rec, ops.pick_draft(rec, "2"), "", "", TODAY)
        self.assertIn("### Connection note to Ravi\n\nRavi owns the ERP.\n\n## Context",
                      rec.body.split("## Draft outreach")[1])

    def test_a_note_heading_is_never_removed(self):
        rec = support.record(body="\n## Notes\n\n### 2026-03-01 Drafted the opener\n\n"
                             "```message\nHi Ada\n```\n")
        ops.mark_sent(rec, ops.pick_draft(rec, "1"), "", "", TODAY)
        self.assertEqual(notes(rec), [("2026-03-14", "sent: 2026-03-01 Drafted the opener"),
                                      ("2026-03-01", "Drafted the opener")])

    def test_pick_draft(self):
        rec = support.record(body=DRAFTS + "\n**Opener:**\n\n```message\nHi\n```\n"
                             "\n**Opener, second:**\n\n```message\nHi\n```\n")
        self.assertEqual(ops.pick_draft(rec, "2").label, "Connection note to Ravi")
        self.assertEqual(ops.pick_draft(rec, "opener").label, "Opener", "an exact label wins")
        for selector in ("Hi", "9", "zzz"):
            with self.subTest(selector):
                with self.assertRaises(Refused):
                    ops.pick_draft(rec, selector)


class Invitations(unittest.TestCase):
    def test_sending_sets_requested_and_accepting_unparks(self):
        rec = support.record("people:\n  - name: Ravi Okafor\n", DRAFTS)
        rec.fields["stage"] = "parked"
        person, _ = ops.send_invitation(rec, ops.pick_draft(rec, "connection"), "Ravi Okafor",
                                        today=TODAY)
        self.assertEqual(person["requested"], "2026-03-14")
        self.assertEqual(rec.fields["next_action"], "Send the first message once Ravi accepts")
        self.assertNotIn("next_date", rec.fields)
        with self.assertRaises(Refused):
            ops.accept_invitation(rec, "Nobody", today=TODAY)
        ops.accept_invitation(rec, "ravi okafor", "+2", today=TODAY)
        self.assertEqual(person["connected"], "2026-03-16")
        self.assertEqual((rec.fields["stage"], rec.fields["next_action"], rec.fields["next_date"]),
                         ("contact", "Send the first message to Ravi", "2026-03-16"))
        self.assertEqual(notes(rec)[0],
                         ("2026-03-16", "Ravi Okafor accepted the connection request"))
        with self.assertRaises(Refused):
            ops.accept_invitation(rec, "Ravi Okafor", today=TODAY)

    def test_a_new_person_is_added(self):
        rec = support.record(body=DRAFTS)
        person, _ = ops.send_invitation(rec, ops.pick_draft(rec, "2"), "Mira Stenvall",
                                        today=TODAY)
        self.assertEqual(rec.people, [person])
        with self.assertRaises(Refused):
            ops.send_invitation(rec, ops.pick_draft(rec, "1"), "Ada", today=TODAY)

    def test_a_dated_next_step_stays_unless_overridden(self):
        dated = "next_action: Follow up with Ada\nnext_date: 2026-03-14\n"
        rec = support.record(dated, DRAFTS)
        _, changes = ops.send_invitation(rec, ops.pick_draft(rec, "2"), "Ravi", today=TODAY)
        self.assertEqual(changes, [])
        self.assertEqual((rec.fields["next_action"], rec.fields["next_date"]),
                         ("Follow up with Ada", "2026-03-14"))
        rec = support.record(dated, DRAFTS)
        ops.send_invitation(rec, ops.pick_draft(rec, "2"), "Ravi", today=TODAY,
                            next_action="Wait for Ravi", next_date="+7")
        self.assertEqual((rec.fields["next_action"], rec.fields["next_date"]),
                         ("Wait for Ravi", "2026-03-21"))

    def test_accepting_turns_a_prospect_into_a_deal(self):
        prospect = "people:\n  - name: Eino Saarnio\n    requested: 2026-03-10\n"
        rec = support.record(prospect)
        rec.fields["stage"] = "prospect"
        del rec.fields["owner"]
        with self.assertRaises(Refused):
            ops.accept_invitation(rec, "Eino", today=TODAY)
        self.assertEqual(rec.people[0].get("connected"), None, "a refusal changes nothing")
        ops.accept_invitation(rec, "Eino", today=TODAY, default_owner="alex")
        self.assertEqual({k: rec.fields[k] for k in ("stage", "owner", "value", "next_date")},
                         {"stage": "contact", "owner": "alex", "value": "pilot",
                          "next_date": "2026-03-14"})


class People(unittest.TestCase):
    def test_upsert_and_remove(self):
        rec = support.record("people:\n  - name: Ada Lovelace\n")
        _, added = ops.upsert_person(rec, "ada lovelace", {"role": "buyer"}, TODAY)
        self.assertFalse(added)
        self.assertEqual(rec.people[0], {"name": "Ada Lovelace", "role": "buyer"})
        for updates in ({"name": ""}, {"shoe": "42"}):
            with self.assertRaises(Refused):
                ops.upsert_person(rec, "Ada Lovelace", updates, TODAY)
        ops.remove_person(rec, "Ada Lovelace")
        with self.assertRaises(Refused):
            ops.remove_person(rec, "Ada Lovelace")


class Files(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="crm-ops-"))
        (self.root / "companies").mkdir()

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_new_and_a_refused_save(self):
        umask = os.umask(0o022)
        try:
            rec = ops.new_record(self.root, "acme", "Acme", {"source": "test"}, TODAY, "alex")
        finally:
            os.umask(umask)
        path = self.root / rec.path
        before = path.read_bytes()
        self.assertEqual((rec.fields["owner"], rec.fields["value"]), ("alex", "pilot"))
        self.assertEqual(path.stat().st_mode & 0o777, 0o644, "the usual mode, not owner-only")
        rec.fields["stage"] = "dreaming"
        with self.assertRaises(Refused):
            ops.save(self.root, rec, TODAY)
        self.assertEqual(path.read_bytes(), before)
        rec.fields["stage"] = "contact"
        self.assertFalse(ops.save(self.root, rec, TODAY), "nothing changed, nothing written")

    def test_a_refused_new_record_leaves_no_folder(self):
        with self.assertRaises(Refused):
            ops.new_record(self.root, "beta", "Beta", {"source": "x"}, TODAY, "")
        self.assertFalse((self.root / "companies" / "beta").exists())
        rec = ops.new_record(self.root, "gamma", "Gamma", {"source": "x", "stage": "prospect"},
                             TODAY, "")
        self.assertNotIn("owner", rec.fields)
        self.assertEqual(render(rec).count("## "), 3)


if __name__ == "__main__":
    unittest.main()
