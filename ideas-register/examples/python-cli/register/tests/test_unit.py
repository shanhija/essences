"""Pure tests: frontmatter, quoting, validation, set operators, sort key, where paths."""
import unittest
from pathlib import Path

from loader import load

T = load()


def item(slug="a-thing", body="Body.", **kw):
    f = {"title": "A thing", "status": "idea", "area": "api", "repo": "webapp",
         "created": "2026-01-01", "updated": "2026-01-01"}
    f.update(kw)
    return T.Item(slug, Path("/x"), False, f, body)


def world(*its):
    return {i.slug: i for i in its}


class Frontmatter(unittest.TestCase):
    def test_roundtrip_and_idempotent(self):
        f = {"title": "Send: mail #1", "status": "building", "priority": "2", "area": "auth",
             "repo": "webapp", "value": "high", "effort": "S", "where": ["a/b.md §X", "~/c"],
             "branch": ["feat/x"], "worktree": ["~/src/w"], "created": "2026-01-01", "updated": "2026-01-02"}
        text = T.dump(f, "Body\n\n## Context\nx")
        f2, b2 = T.parse(text)
        self.assertEqual(f2, f)
        self.assertEqual(b2, "Body\n\n## Context\nx")
        self.assertEqual(T.dump(f2, b2), text)

    def test_inline_and_block_lists_read(self):
        f, _ = T.parse("---\ntitle: t\nwhere: [a, 'b c', \"d, e\"]\nbranch:\n  - x\n  - y\n---\nbody\n")
        self.assertEqual(f["where"], ["a", "b c", "d, e"])
        self.assertEqual(f["branch"], ["x", "y"])

    def test_scalar_for_list_reads_as_one_element(self):
        f, _ = T.parse("---\ntitle: t\nbranch: solo\n---\nb\n")
        self.assertEqual(f["branch"], ["solo"])

    def test_single_and_double_quotes(self):
        f, _ = T.parse("---\ntitle: 'it''s'\narea: \"a\\\"b\"\n---\nb\n")
        self.assertEqual(f["title"], "it's")
        self.assertEqual(f["area"], 'a"b')

    def test_errors(self):
        for text in ["no front\n", "---\ntitle: t\nbody\n", "---\ntitle: t\n  - x\n---\nb\n",
                     "---\nthis is not a line\n---\nb\n"]:
            with self.assertRaises(T.ParseError, msg=text):
                T.parse(text)

    def test_order_unknown_sorted_and_empty_omitted(self):
        text = T.dump({"zeta": "1", "updated": "d", "title": "t", "alpha": "2", "value": "", "branch": []}, "b")
        self.assertEqual(text, "---\ntitle: t\nupdated: d\nalpha: 2\nzeta: 1\n---\nb\n")

    def test_body_trimmed(self):
        _, b = T.parse("---\ntitle: t\n---\n\n\nbody\n\n\n")
        self.assertEqual(b, "body")


class Quoting(unittest.TestCase):
    def test_golden(self):
        quoted = ["", "-x", "[x", "]x", "{x", "}x", "#x", "&x", "*x", "!x", "|x", ">x", "'x", '"x', "%x",
                  "@x", "`x", ",x", "?x", ":x", "a: b", "a #b", "a:", "yes", "No", "TRUE", "false", "null",
                  "On", "OFF", "~", " lead"]
        for s in quoted:
            q = T.quote(s)
            self.assertTrue(q.startswith('"'), (s, q))
            self.assertEqual(T.read_scalar(q), s)
        for s in ["plain", "a-b", "~/src/x", "2026-03-02", "a:b", "a#b", "yesterday", "x [y]", "webapp#12"]:
            self.assertEqual(T.quote(s), s)
            self.assertEqual(T.read_scalar(T.quote(s)), s)


class Validation(unittest.TestCase):
    """One failing fixture per rule of Appendix B, and one valid item per status."""

    def problems(self, it, *others):
        return T.validate(it, world(it, *others))

    def has(self, it, needle, *others):
        ps = self.problems(it, *others)
        self.assertTrue(any(needle in p for p in ps), (needle, ps))

    def build(self, **kw):
        base = dict(status="building", value="high", effort="S", branch=["feat"], worktree=["~/src/w"])
        base.update(kw)
        return item(**base)

    def test_rules(self):
        self.has(item(slug="Bad_Slug"), "kebab-case")                                       # 1
        self.has(item(extra="1"), "unknown field")                                          # 2
        for k in T.REQUIRED:                                                                # 3
            it = item()
            del it.fields[k]
            self.has(it, f"missing required field '{k}'")
        self.has(item(status="weird"), "status")                                            # 4
        self.has(item(value="huge"), "value")
        self.has(item(effort="XXL"), "effort")
        self.has(item(repo="nowhere"), "repo")
        self.has(item(status="accepted"), "needs both value and effort")                    # 5
        self.has(item(status="building", value="low", effort="S"), "needs a branch")        # 6
        self.has(self.build(branch=["/home/x/y"]), "bare branch name")                      # 7
        self.has(self.build(worktree=["/abs/path"]), "must start with ~/")                  # 8
        self.has(item(status="parked", worktree=["~/w"]), "needs a branch")                 # 9
        for st in ("idea", "studying", "accepted", "adopting"):                             # 10
            self.has(item(status=st, value="low", effort="S", branch=["b"],
                          body="x\n\n## Adoption\n- a"), "holds no branch")
        self.has(item(status="done", branch=["b"], worktree=["~/w"]), "holds no worktree")  # 11
        self.has(item(status="dropped", branch=["b"], worktree=["~/w"], body="## Why dropped\nx"),
                 "holds no worktree")
        self.has(item(status="adopting", value="low", effort="S"), "## Adoption")           # 12
        self.has(item(status="dropped"), "## Why dropped")                                  # 13
        self.has(item(priority="0"), "positive integer")                                    # 14
        self.has(item(priority="x"), "positive integer")
        self.has(item(status="done", priority="1"), "holds no priority")
        self.has(item(parent="a-thing"), "the item itself")                                 # 15
        self.has(item(parent="ghost"), "is not an item")
        other = item(slug="other", parent="a-thing")
        self.has(item(parent="other"), "names this item as its own parent", other)
        self.has(item(blocked_by=["ghost"]), "blocked_by")                                  # 16
        self.has(item(issues=["bad"]), "<repo>#<number>")                                   # 17
        self.has(item(body=""), "body is empty")                                            # 18

    def test_valid_one_per_status(self):
        ok = {
            "idea": item(),
            "studying": item(status="studying"),
            "accepted": item(status="accepted", value="low", effort="M"),
            "adopting": item(status="adopting", value="low", effort="M", body="x\n\n## Adoption\n- a"),
            "building": self.build(),
            "parked": item(status="parked", branch=["b"], worktree=["~/w"]),
            "done": item(status="done", branch=["b"], commits=["abc1234"]),
            "dropped": item(status="dropped", body="x\n\n## Why dropped\nno"),
        }
        self.assertEqual(set(ok), set(T.STATUSES))
        for st, it in ok.items():
            self.assertEqual(self.problems(it), [], st)

    def test_parent_and_blockers_resolve(self):
        p = item(slug="parent-one")
        c = item(slug="child", parent="parent-one", blocked_by=["parent-one"])
        self.assertEqual(T.validate(c, world(p, c)), [])


class SetOperators(unittest.TestCase):
    base = {"title": "t", "status": "idea", "branch": ["a"], "priority": "3"}

    def test_ops(self):
        f = T.apply_changes(self.base, ["status=accepted", "branch+=b", "branch-=a", "priority="])
        self.assertEqual(f["status"], "accepted")
        self.assertEqual(f["branch"], ["b"])
        self.assertEqual(f["priority"], "")

    def test_list_equals_and_clear(self):
        self.assertEqual(T.apply_changes(self.base, ["branch=z"])["branch"], ["z"])
        self.assertEqual(T.apply_changes(self.base, ["branch="])["branch"], [])

    def test_plus_equals_dedups(self):
        self.assertEqual(T.apply_changes(self.base, ["branch+=a"])["branch"], ["a"])

    def test_refusals(self):
        for tok in ["title+=x", "title-=x", "bogus=1", "nonsense", "branch-=zzz"]:
            with self.assertRaises(T.SetError, msg=tok):
                T.apply_changes(self.base, [tok])

    def test_does_not_mutate_input(self):
        T.apply_changes(self.base, ["branch+=q"])
        self.assertEqual(self.base["branch"], ["a"])

    def test_value_may_contain_equals(self):
        self.assertEqual(T.apply_changes(self.base, ["pr=a=b"])["pr"], "a=b")


class Sorting(unittest.TestCase):
    def test_order(self):
        its = [item(slug="z-idea"), item(slug="b-build", status="building", value="low", effort="S", branch=["x"]),
               item(slug="a-build-hi", status="building", value="high", effort="S", branch=["y"]),
               item(slug="ranked", priority="1"), item(slug="ranked2", priority="2", status="studying"),
               item(slug="done-1", status="done"), item(slug="acc", status="accepted", value="low", effort="S"),
               item(slug="dropped-1", status="dropped", body="## Why dropped\nx")]
        got = [i.slug for i in sorted(its, key=T.sort_key)]
        self.assertEqual(got, ["ranked", "ranked2", "a-build-hi", "b-build", "acc", "z-idea", "done-1",
                               "dropped-1"])

    def test_area_then_slug(self):
        a = item(slug="b", area="api")
        b = item(slug="a", area="web")
        c = item(slug="c", area="api")
        self.assertEqual([i.slug for i in sorted([b, c, a], key=T.sort_key)], ["b", "c", "a"])


class WherePaths(unittest.TestCase):
    def setUp(self):
        T.SRC = Path("/s/src")
        T.CHECKOUT_OVERRIDES = {}

    def r(self, entry, repo="webapp"):
        p = T.where_resolve(entry, item(repo=repo), Path("/s/src/ideas"))
        return str(p) if p else None

    def test_forms(self):
        self.assertEqual(self.r("items/x/idea.md"), "/s/src/ideas/items/x/idea.md")
        self.assertEqual(self.r("webapp/designs/a.md §Sec"), "/s/src/webapp/designs/a.md")
        self.assertEqual(self.r("site/index.html (note)"), "/s/src/site/index.html")
        self.assertEqual(self.r("app/x.py"), "/s/src/webapp/app/x.py")
        self.assertEqual(self.r("app/x.py", repo="site"), "/s/src/site/app/x.py")

    def test_home_form_uses_HOME(self):
        import os
        old = os.environ.get("HOME")
        os.environ["HOME"] = "/h"
        try:
            self.assertEqual(self.r("~/notes/x.md"), "/h/notes/x.md")
        finally:
            if old is not None:
                os.environ["HOME"] = old

    def test_skipped(self):
        self.assertIsNone(self.r("app/x.py @ feature"))
        self.assertIsNone(self.r("https://x.example/y"))
        self.assertIsNone(self.r("app/*.py"))
        self.assertIsNone(self.r("app/x.py", repo="all"))


if __name__ == "__main__":
    unittest.main()
