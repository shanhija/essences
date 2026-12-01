"""Unit tests of the computed views (Appendix F): markers, due buckets around a fixed today,
pending invitations, and the rollup."""

import shutil
import tempfile
import unittest
from pathlib import Path

import support
from crm import views

TODAY = support.TODAY

NOTES = """# Plans

- TODO 2026-03-20 send the price list
- This sentence mentions a TODO but is not one.
- [ ] TODO tick this
  across two lines
- next item
<!-- TODO 2026-02-30 not a real date -->
TODOs are not a TODO either.

## 2026-03-06 Call with Ada
- FEEDBACK positioning: sounds like a spreadsheet
- FEEDBACK Bad Theme: not a feedback line
"""


class Markers(unittest.TestCase):
    def test_todos_and_feedback_in_a_file(self):
        todos, feedback = views.markers_in(NOTES, "plans/notes.md")
        self.assertEqual([(t["line"], t["due"], t["text"]) for t in todos], [
            (3, "2026-03-20", "TODO 2026-03-20 send the price list"),
            (5, None, "TODO tick this across two lines"),
            (8, None, "TODO 2026-02-30 not a real date"),
        ])
        self.assertEqual([(f["theme"], f["text"], f["date"], f["occasion"]) for f in feedback],
                         [("positioning", "sounds like a spreadsheet", "2026-03-06",
                           "2026-03-06 Call with Ada")])

    def test_files_skipped(self):
        root = Path(tempfile.mkdtemp(prefix="crm-views-"))
        try:
            for rel in ("README.md", "AGENTS.md", "pipeline.md", "plans/_draft.md",
                        "templates/research.md", ".git/notes.md", "plans/notes.txt",
                        "companies/a/README.md"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("- TODO a task\n")
            todos, _ = views.markers(root)
            self.assertEqual(sorted(t["source"] for t in todos),
                             ["companies/a/README.md", "plans/notes.txt"])
        finally:
            shutil.rmtree(root)


def deal(slug, stage, next_date="", people=""):
    header = f"stage: {stage}\n" + (f"next_date: {next_date}\n" if next_date else "")
    rec = support.record(people, slug=slug)
    rec.fields.update(dict(line.split(": ", 1) for line in header.strip().split("\n")))
    rec.fields["company"] = slug.title()
    return rec


class Buckets(unittest.TestCase):
    def test_buckets_around_a_fixed_today(self):
        waiting = "people:\n  - name: Sam\n    requested: 2026-03-05\n"
        records = [
            deal("late", "discovery", "2026-03-09"), deal("now", "contact", "2026-03-14"),
            deal("week", "demo", "2026-03-21"), deal("later", "proposal", "2026-03-22"),
            deal("wait", "referred"), deal("invited", "contact", people=waiting),
            deal("revisit", "parked", "2026-03-19"), deal("asleep", "parked", "2026-06-01"),
            deal("won", "won", "2026-03-01"), deal("prospect", "prospect", "2026-03-01"),
        ]
        got = {k: [r["slug"] for r in v] for k, v in views.buckets(records, TODAY).items()}
        self.assertEqual(got, {"overdue": ["late"], "today": ["now"],
                               "soon": ["revisit", "week"], "later": ["later"],
                               "no_action": ["wait"]})
        requests = views.requests(records + [deal("dead", "lost", people=waiting)], TODAY)
        self.assertEqual([(r["slug"], r["days"]) for r in requests], [("invited", 9)])


class Rollup(unittest.TestCase):
    def test_totals_tables_and_no_timestamp(self):
        records = [deal("a", "contact", "2026-03-20"), deal("b", "proposal"),
                   deal("p", "prospect")]
        records[1].fields["value_eur"] = "€ 12,000"
        text = views.rollup(records)
        self.assertIn("**2 open** · 2 deals · 1 prospects · **€ 12000 pipeline** (1 unsized)",
                      text)
        self.assertIn("## contact (1)", text)
        self.assertNotIn("## prospect", text)
        self.assertNotIn("2026-03-14", text)
        self.assertEqual(text, views.rollup(reversed(records)))


if __name__ == "__main__":
    unittest.main()
