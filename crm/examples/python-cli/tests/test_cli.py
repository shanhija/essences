"""Functional tests in temporary git repositories: the command-line tool end to end, refusals
that leave the file untouched, the commit hook reading the index, history by meaning, and
committing only one's own paths."""

import unittest
from datetime import date

import support
from crm import ops
from crm.history import history, last_activity
from crm.store import Refused, load


class Tool(unittest.TestCase):
    def setUp(self):
        self.repo = support.TempRepo(fixtures=False)

    def tearDown(self):
        self.repo.close()

    def test_a_deal_end_to_end(self):
        r = self.repo
        r.crm("new", "acme", "--company", "Acme", "--source", "test", "--industry", "tools")
        r.crm("person", "acme", "Ada Lovelace", "title=CTO", "role=buyer")
        r.crm("set", "acme", "priority=1", "next_action=Send the opener", "next_date=today")
        with open(r.path("acme"), "a", encoding="utf-8") as f:
            f.write("\n**Opener:**\n\n```message\nHi Ada,\n\nA question.\n```\n"
                    "\n**Connection note to Ada:**\n\n```message\nHi Ada, glad to connect.\n```\n")
        r.crm("check")
        r.crm("sent", "acme", "1", "--next", "Follow up if no reply", "--due", "+4")
        r.crm("log", "acme", "Ada replied", "--body", "wants a call", "--stage", "discovery")
        r.crm("sent", "acme", "connection")
        self.assertEqual(r.json("show", "acme", "--json")["fields"]["next_action"],
                         "Follow up if no reply", "a dated next step outlives an invitation")
        due = r.json("due", "--json")
        self.assertEqual([q["name"] for q in due["requests"]], ["Ada Lovelace"])
        r.crm("accepted", "acme", "Ada Lovelace")
        show = r.json("show", "acme", "--json")
        self.assertEqual(show["messages"], [])
        self.assertEqual([n["title"] for n in show["notes"]][:2],
                         ["Ada Lovelace accepted the connection request",
                          "sent: Connection note to Ada"])
        self.assertEqual(show["fields"]["next_action"], "Send the first message to Ada")
        r.crm("lost", "acme", "no-need", "Solved in house")
        self.assertEqual(r.json("show", "acme", "--json")["fields"]["lost_reason"], "no-need")
        r.crm("check")

    def test_refusals_leave_the_file_untouched(self):
        r = self.repo
        r.crm("new", "acme", "--company", "Acme", "--source", "test")
        before = r.path("acme").read_bytes()
        for args in (("set", "acme", "stage=bogus"), ("set", "acme", "colour=blue"),
                     ("set", "acme", "next_action=two\nlines"), ("lost", "acme", "bored", "x"),
                     ("sent", "acme", "1"), ("person", "acme", "Nobody", "--rm")):
            with self.subTest(args):
                r.crm(*args, ok=False)
                self.assertEqual(r.path("acme").read_bytes(), before)


class Hook(unittest.TestCase):
    def setUp(self):
        self.repo = support.TempRepo(hook=True)

    def tearDown(self):
        self.repo.close()

    def test_the_hook_reads_the_index(self):
        r = self.repo
        good = r.text("harbour-cinema")
        r.write("harbour-cinema", good.replace("stage: demo", "stage: dreaming"))
        r.git("add", "companies/harbour-cinema/company.md")
        r.write("harbour-cinema", good)
        self.assertNotEqual(r.git("commit", "-qm", "bad", ok=False).returncode, 0)
        r.crm("check")
        r.crm("check", "--staged", ok=False)
        r.git("add", "companies/harbour-cinema/company.md")
        r.crm("check", "--staged")

    def test_the_rollup_comes_from_the_staged_records(self):
        r = self.repo
        r.crm("set", "fernhill-co-op", "next_action=Staged action")
        r.git("add", "companies/fernhill-co-op/company.md")
        r.crm("set", "fernhill-co-op", "next_action=Unstaged action")
        r.git("commit", "-qm", "fernhill: chase")
        committed = r.git("show", "HEAD:pipeline.md").stdout
        self.assertIn("Staged action", committed)
        self.assertNotIn("Unstaged action", committed)
        self.assertEqual(r.git("status", "--short").stdout.strip(),
                         "M companies/fernhill-co-op/company.md")


class History(unittest.TestCase):
    def setUp(self):
        self.repo = support.TempRepo()

    def tearDown(self):
        self.repo.close()

    def commit(self, message, day):
        stamp = f"{day}T12:00:00"
        self.repo.git("commit", "-qam", message,
                      env={"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp})

    def subjects(self, slug):
        return [e["subject"] for e in self.repo.json("history", slug, "--json")]

    def test_by_meaning_across_a_rename_with_a_rewrite(self):
        r = self.repo
        text = r.text("saltmarsh-logistics")
        swapped = text.replace("company: Saltmarsh Logistics\nstage: contact",
                               "stage: contact\ncompany: Saltmarsh Logistics")
        r.write("saltmarsh-logistics", swapped)
        self.commit("reformat", "2026-03-11")
        r.crm("set", "saltmarsh-logistics", "next_date=+1")
        self.commit("next date", "2026-03-12")
        self.assertEqual(self.subjects("saltmarsh-logistics"), ["next date", "fixtures"])
        r.git("mv", "companies/saltmarsh-logistics", "companies/saltmarsh")
        r.crm("set", "saltmarsh", "stage=discovery", "next_action=Book the call")
        r.crm("log", "saltmarsh", "Call booked", "--body", "Thursday at ten")
        research = "".join(f"Research line {i} about the depots, the ERP and the drivers.\n"
                           for i in range(45))
        r.write("saltmarsh", r.text("saltmarsh") + "\n## Research\n\n" + research)
        r.git("add", "-A")
        self.commit("renamed and rewritten", "2026-03-13")
        r.crm("person", "saltmarsh", "Ravi Okafor", "thread=primary")
        entries = r.json("history", "saltmarsh", "--json")
        self.assertEqual([e["subject"] for e in entries],
                         ["not committed yet", "renamed and rewritten", "next date", "fixtures"])
        self.assertEqual(entries[0]["commit"], "")
        self.assertEqual(entries[0]["changes"][0]["field"], "thread")
        kinds = {c["kind"] for c in entries[1]["changes"]}
        self.assertEqual(kinds, {"field", "note"})

    def test_a_backdated_note_does_not_make_a_deal_look_active(self):
        r = self.repo
        r.crm("log", "northgate-school", "Old call written up late", "--date", "2026-03-05")
        self.commit("northgate: late note", "2026-03-13")
        rec = load(r.dir, "northgate-school")
        self.assertEqual(last_activity(rec, history(r.dir, "northgate-school", date(2026, 3, 14))),
                         date(2026, 3, 5))
        r.crm("set", "northgate-school", "next_date=2026-03-20")
        self.commit("northgate: date", "2026-03-14")
        self.assertEqual(last_activity(rec, history(r.dir, "northgate-school", date(2026, 3, 14))),
                         date(2026, 3, 14))


class CommitOnlyYourPaths(unittest.TestCase):
    def setUp(self):
        self.repo = support.TempRepo(hook=True)

    def tearDown(self):
        self.repo.close()

    def test_other_staged_edits_stay_out_and_a_failed_commit_unstages(self):
        r = self.repo
        r.crm("set", "ironwood-clinics", "priority=2")
        r.git("add", "companies/ironwood-clinics/company.md")
        r.crm("set", "harbour-cinema", "next_action=Prepare the demo")
        ops.commit(r.dir, ["companies/harbour-cinema/company.md"], "harbour-cinema: prepare")
        self.assertEqual(r.git("show", "--name-only", "--format=", "HEAD").stdout.split(),
                         ["companies/harbour-cinema/company.md", "pipeline.md"])
        self.assertEqual(r.git("status", "--short").stdout.strip(),
                         "M  companies/ironwood-clinics/company.md")
        r.write("harbour-cinema", r.text("harbour-cinema").replace("stage: demo", "stage: x"))
        with self.assertRaises(Refused):
            ops.commit(r.dir, ["companies/harbour-cinema/company.md"], "harbour-cinema: broken")
        self.assertEqual(r.git("diff", "--cached", "--name-only").stdout.split(),
                         ["companies/ironwood-clinics/company.md"])


if __name__ == "__main__":
    unittest.main()
