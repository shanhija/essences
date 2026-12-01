"""Unit tests of the record format (Appendix A): round trip, grammar errors, literal values,
unknown fields, and the body's structure: labels, fences, notes, email drafts, recipients."""

import unittest

import support
from crm.model import ParseError, parse, read_body, recipient, render


class RoundTrip(unittest.TestCase):
    def test_every_fixture_renders_back_to_itself(self):
        paths = sorted(support.FIXTURES.glob("companies/*/company.md"))
        self.assertTrue(paths, "the fixtures are found")
        for path in paths:
            with self.subTest(path.parent.name):
                text = path.read_text(encoding="utf-8")
                self.assertEqual(render(parse(text, path.parent.name)), text)

    def test_a_non_canonical_header_renders_canonical(self):
        text = "---\nstage: contact\nsource: x\ncompany: A\nowner: o\n---\nbody\n"
        self.assertEqual(render(parse(text)),
                         "---\ncompany: A\nstage: contact\nowner: o\nsource: x\n---\nbody\n")

    def test_values_are_literal(self):
        text = ("---\ncompany: \"Quoted\" & Co: the # not a comment\nstage: contact\n"
                "next_action: Ask: 'why?' # still the value\nowner: o\nsource: x\n---\n")
        rec = parse(text)
        self.assertEqual(rec.fields["company"], "\"Quoted\" & Co: the # not a comment")
        self.assertEqual(rec.fields["next_action"], "Ask: 'why?' # still the value")
        self.assertEqual(render(rec), text)

    def test_unknown_fields_are_kept_after_the_known_ones(self):
        text = ("---\ncolour: blue\ncompany: A\nstage: contact\nsource: x\npeople:\n"
                "  - name: P\n    shoe: 42\n    title: T\n---\n")
        self.assertEqual(render(parse(text)),
                         "---\ncompany: A\nstage: contact\nsource: x\npeople:\n  - name: P\n"
                         "    title: T\n    shoe: 42\ncolour: blue\n---\n")

    def test_empty_values_are_dropped(self):
        rec = parse("---\ncompany: A\nstage:\npeople:\n  - name: P\n    title:\n---\n")
        self.assertNotIn("stage", rec.fields)
        self.assertEqual(rec.people, [{"name": "P"}])


class GrammarErrors(unittest.TestCase):
    CASES = {
        "not key: value": ("---\ncompany: A\nthis is prose\n---\n", 3),
        "a key twice": ("---\ncompany: A\ncompany: B\n---\n", 3),
        "never closed": ("---\ncompany: A\n", 1),
        "people with a value": ("---\npeople: Ada\n---\n", 2),
        "a person not starting with name": ("---\npeople:\n  - title: T\n---\n", 3),
        "a person line before any name": ("---\npeople:\n    title: T\n---\n", 3),
        "a person field twice": ("---\npeople:\n  - name: A\n    role: user\n    role: other\n"
                                 "---\n", 5),
        "no opening line": ("company: A\n---\n", 1),
        "no space after the colon": ("---\ncompany:A\n---\n", 2),
    }

    def test_each_error_names_its_line(self):
        for what, (text, line) in self.CASES.items():
            with self.subTest(what):
                with self.assertRaises(ParseError) as cm:
                    parse(text)
                self.assertEqual(cm.exception.errors[0][0], line)


BODY = """
## Notes

### 2026-03-03/04 Two-day workshop
- held

### 2025 autumn, met at a fair

## Draft outreach

### Ada

**Opener, the first:**

```message
Hi Ada,

Line two.
```

### Connection note to Ravi:

```message
Hi Ravi, glad to connect.
```
```message
Back to back, no label.
```

**Not the label**

Plain paragraph above.

```message
To: ada@example.com
Subject: Hello

Dear Ada, the body.
```

```text
## not a section
### not a note
```
"""


class BodyStructure(unittest.TestCase):
    def setUp(self):
        self.body = read_body(BODY)

    def test_sections_and_notes_skip_fences(self):
        self.assertEqual([s.title for s in self.body.sections], ["Notes", "Draft outreach"])
        self.assertEqual([(n.date, n.title) for n in self.body.notes],
                         [("2026-03-03", "Two-day workshop"), ("2025", "autumn, met at a fair")])

    def test_labels(self):
        drafts = self.body.drafts
        self.assertEqual([d.label for d in drafts],
                         ["Opener, the first", "Connection note to Ravi", None, None])
        self.assertEqual(drafts[0].heading, "Ada")
        self.assertIsNotNone(drafts[0].leadin)
        self.assertIsNotNone(drafts[1].label_heading)
        self.assertTrue(drafts[1].is_connection_note)

    def test_an_email_draft_splits_into_headers_and_body(self):
        email = self.body.drafts[3].email
        self.assertEqual((email["to"], email["subject"]), ("ada@example.com", "Hello"))
        self.assertEqual(email["body"], "Dear Ada, the body.")
        self.assertIsNone(self.body.drafts[0].email)

    def test_an_unclosed_fence_is_not_a_draft(self):
        body = read_body("## Draft outreach\n\n**Opener:**\n\n```message\nHi\n")
        self.assertEqual(body.drafts, [])
        self.assertIsNone(body.fences[0].end)

    def test_recipient_is_the_one_person_with_the_greeted_first_name(self):
        rec = support.record("people:\n  - name: Ada Lovelace\n  - name: Ravi Okafor\n"
                             "  - name: Ravi Shankar\n", BODY)
        drafts = read_body(rec.body).drafts
        self.assertEqual(recipient(rec, drafts[0])["name"], "Ada Lovelace")
        self.assertIsNone(recipient(rec, drafts[1]), "two people are called Ravi")
        self.assertEqual(recipient(rec, drafts[3])["name"], "Ada Lovelace", "an email's body")
        self.assertIsNone(recipient(rec, drafts[2]))


if __name__ == "__main__":
    unittest.main()
