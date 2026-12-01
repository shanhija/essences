"""Unit tests of the check (Appendix C): one fabricated record per rule, and the canonical-form
rule that applies only when nothing else is wrong."""

import unittest

import support
from crm.check import check, check_text, number
from crm.model import parse, render

TODAY = support.TODAY


def problems(header="", body="\n## Notes\n", slug="acme"):
    return check(support.record(header, body, slug), TODAY)


def with_fields(text):
    """A record from the given header lines alone."""
    return check(parse(f"---\n{text}---\n", "acme"), TODAY)


class Rules(unittest.TestCase):
    def test_a_valid_record_has_no_problems(self):
        self.assertEqual(problems("priority: 1\nvalue_eur: € 12,000\npeople:\n  - name: A B\n"
                                  "    email: a@b.example\n    profile: https://x.example/a\n"
                                  "    requested: 2026-02\n    in_role_since: 2019\n"), [])

    def test_each_rule_reports_a_problem(self):
        cases = {
            "1 slug": dict(slug="Bad Slug"),
            "2 unknown field": dict(header="colour: blue\n"),
            "4 enum": dict(header="value: lots\n"),
            "6 reason without lost": dict(header="lost_reason: timing\n"),
            "7 date not real": dict(header="next_date: 2026-02-30\n"),
            "7 date not ISO": dict(header="next_date: 14.3.2026\n"),
            "8 not a number": dict(header="value_eur: twelve\n"),
            "9 unknown person field": dict(header="people:\n  - name: A\n    shoe: 42\n"),
            "9 person enum": dict(header="people:\n  - name: A\n    role: boss\n"),
            "9 listed twice": dict(header="people:\n  - name: Ada\n  - name: ADA\n"),
            "9 no name": dict(header="people:\n  - name:\n    title: T\n"),
            "9 partial date not real":
                dict(header="people:\n  - name: A\n    connected: 2026-13\n"),
            "9 email": dict(header="people:\n  - name: A\n    email: Ada at work\n"),
            "9 profile": dict(header="people:\n  - name: A\n    profile: network/ada\n"),
            "10 fence never closed": dict(body="\n## Notes\n\n```message\nHi\n"),
            "11 undated note": dict(body="\n## Notes\n\n### Call with Ada\n"),
            "11 note date not real": dict(body="\n## Notes\n\n### 2026-02-30 Call\n"),
            "11 note after tomorrow": dict(body="\n## Notes\n\n### 2026-03-16 Call\n"),
        }
        for what, kwargs in cases.items():
            with self.subTest(what):
                self.assertTrue(problems(**kwargs), f"{what} passed the check")

    def test_required_fields_owner_and_lost(self):
        self.assertTrue(with_fields("stage: prospect\nsource: x\n"), "company missing")
        self.assertTrue(with_fields("company: A\nstage: contact\nsource: x\n"), "no owner")
        self.assertFalse(with_fields("company: A\nstage: prospect\nsource: x\n"))
        self.assertTrue(with_fields("company: A\nstage: lost\nowner: o\nsource: x\n"))

    def test_a_note_dated_tomorrow_is_allowed(self):
        self.assertEqual(problems(body="\n## Notes\n\n### 2026-03-15 Call booked\n"), [])

    def test_problems_name_their_line(self):
        line, message = problems("value: lots\n")[0]
        self.assertEqual(line, 6)
        self.assertIn("lots", message)

    def test_value_eur_tolerates_currency_spaces_and_commas(self):
        self.assertEqual(number("€ 12,000"), 12000)
        self.assertEqual(number("1 500.50"), 1500.5)
        self.assertIsNone(number("12k"))


class Canonical(unittest.TestCase):
    def test_out_of_order_is_reported_only_when_nothing_else_is(self):
        text = "---\nstage: contact\ncompany: A\nowner: o\nsource: x\n---\n"
        self.assertEqual(check_text(text, "a", "p", TODAY), [(None, "not canonical: run crm fmt")])
        broken = text.replace("contact", "dreaming")
        self.assertNotIn((None, "not canonical: run crm fmt"), check_text(broken, "a", "p", TODAY))
        self.assertEqual(check_text(render(parse(text)), "a", "p", TODAY), [])

    def test_grammar_errors_come_back_as_problems(self):
        self.assertEqual(check_text("---\ncompany A\n---\n", "a", "p", TODAY)[0][0], 2)


if __name__ == "__main__":
    unittest.main()
