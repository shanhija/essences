"""Functional tests against a temporary register."""
import contextlib
import io
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from loader import load

T = load()
BODY = "A summary.\n\n## Context\nWhat exists."


def run_git(cwd, *a):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@x")
    return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True, env=env).stdout


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old_home = os.environ.get("HOME")
        os.environ["HOME"] = self.tmp.name
        self.addCleanup(lambda: os.environ.__setitem__("HOME", self.old_home) if self.old_home else None)
        T.SRC = Path(self.tmp.name) / "src"
        T.REPOS = ["webapp", "site", "ideas"]
        self.root = T.SRC / "ideas"
        (self.root / "items").mkdir(parents=True)
        run_git(self.root, "init", "-q", "-b", "main")
        run_git(self.root, "config", "user.name", "t")
        run_git(self.root, "config", "user.email", "t@x")
        (self.root / T.INSTRUCTIONS_FILE).write_text("# instructions\n")

    def ideas(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = T.main(list(argv), root=self.root)
        return rc, out.getvalue()

    def body(self, text=BODY):
        p = Path(self.tmp.name) / "body.md"
        p.write_text(text)
        return str(p)

    def new(self, slug, *extra, title=None, area="api", repo="webapp"):
        return self.ideas("new", slug, "--title", title or slug.title(), "--area", area, "--repo", repo,
                          *extra, "--body-file", self.body())

    def text(self, slug):
        return (self.root / "items" / f"{slug}.md").read_text()


class Writes(Base):
    def test_new_creates_and_refuses_existing(self):
        rc, out = self.new("first")
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith("first "))
        rc, out = self.new("first")
        self.assertEqual(rc, 1)
        self.assertIn("first: item exists", out)

    def test_new_invalid_leaves_nothing(self):
        rc, out = self.new("bad", "--status", "accepted")
        self.assertEqual(rc, 1)
        self.assertIn("bad: accepted needs both value and effort", out)
        self.assertFalse((self.root / "items" / "bad.md").exists())
        rc, out = self.new("Bad_Slug")
        self.assertEqual(rc, 1)

    def test_new_dangling_parent_refused(self):
        rc, out = self.new("kid", "--parent", "ghost")
        self.assertEqual(rc, 1)
        self.assertIn("parent 'ghost' is not an item", out)

    def test_set_valid_bumps_updated_and_canonicalizes(self):
        self.new("first")
        before = self.text("first")
        os.environ["IDEAS_TODAY"] = "2030-05-05"
        self.addCleanup(os.environ.pop, "IDEAS_TODAY", None)
        rc, _ = self.ideas("set", "first", "status=accepted", "value=high", "effort=M", "priority=2")
        self.assertEqual(rc, 0)
        after = self.text("first")
        self.assertIn("updated: 2030-05-05", after)
        self.assertIn("priority: 2", after)
        self.assertNotEqual(before, after)

    def test_set_invalid_leaves_file_untouched(self):
        self.new("first")
        before = self.text("first")
        for args in (["status=building"], ["bogus=1"], ["title+=x"], ["worktree+=~/w"], ["status=done", "priority=1"]):
            rc, out = self.ideas("set", "first", *args)
            self.assertEqual(rc, 1, args)
            self.assertEqual(self.text("first"), before, args)

    def test_set_body_file_and_priority_clear_on_close(self):
        self.new("first", "--status", "accepted", "--value", "low", "--effort", "S", "--priority", "1")
        rc, out = self.ideas("set", "first", "status=done", "priority=", "commits+=abc1234",
                             "--body-file", self.body("New body."))
        self.assertEqual(rc, 0, out)
        self.assertIn("New body.", self.text("first"))
        self.assertNotIn("priority", self.text("first"))

    def test_absolute_worktree_under_home_is_converted(self):
        self.ideas("new", "b", "--title", "B", "--area", "api", "--repo", "webapp", "--status", "building",
                   "--value", "low", "--effort", "S", "--branch", "x", "--worktree",
                   os.path.join(self.tmp.name, "src", "webapp-x"), "--body-file", self.body())
        self.assertIn("  - ~/src/webapp-x", self.text("b"))

    def test_both_forms_refused(self):
        self.new("dup")
        (self.root / "items" / "dup").mkdir()
        (self.root / "items" / "dup" / "idea.md").write_text(self.text("dup"))
        rc, out = self.ideas("check")
        self.assertEqual(rc, 2)
        self.assertIn("both", out)


class Reads(Base):
    def test_ls_filters_and_format(self):
        self.new("one", "--status", "accepted", "--value", "high", "--effort", "S", "--priority", "1")
        self.new("two", area="web")
        self.ideas("set", "two", "status=dropped", "--body-file", self.body("x\n\n## Why dropped\nno"))
        rc, out = self.ideas("ls")
        lines = out.splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("one" + " " * 41 + " accepted api"), lines[0])
        self.assertIn("hS  P1 One", lines[0])
        self.assertEqual(len(self.ideas("ls", "--all")[1].splitlines()), 2)
        self.assertEqual(len(self.ideas("ls", "-s", "dropped")[1].splitlines()), 1)
        self.assertEqual(len(self.ideas("ls", "-a", "web", "--all")[1].splitlines()), 1)
        self.assertEqual(len(self.ideas("ls", "-q", "SUMMARY", "--all")[1].splitlines()), 1)
        self.ideas("grow", "one")
        self.assertIn("folder: idea.md", self.ideas("ls", "-l")[1])

    def test_show_and_areas(self):
        self.new("one")
        self.ideas("grow", "one")
        (self.root / "items" / "one" / "plan.md").write_text("p")
        rc, out = self.ideas("show", "one")
        self.assertIn("title: One", out)
        self.assertIn("Folder:", out)
        self.assertIn("items/one/plan.md", out)
        rc, out = self.ideas("areas")
        self.assertIn("webapp", out)

    def test_parent_listing(self):
        self.new("dir-parent")
        self.new("alt-a", "--parent", "dir-parent")
        self.new("other")
        out = self.ideas("ls", "-p", "dir-parent")[1]
        self.assertEqual(sorted(l.split()[0] for l in out.splitlines()), ["alt-a", "dir-parent"])


class Index(Base):
    def seed(self):
        self.new("p-one", "--status", "accepted", "--value", "high", "--effort", "S", "--priority", "1")
        self.new("builder", "--status", "building", "--value", "low", "--effort", "S", "--branch", "feat",
                 "--worktree", "~/src/webapp-feat")
        self.new("alt-1", "--parent", "p-one", area="web")

    def test_pages_and_links(self):
        self.seed()
        self.ideas("index")
        readme = (self.root / "README.md").read_text()
        self.assertIn("[1 building](ACTIVE.md)", readme)
        self.assertIn("[1 accepted](index/accepted.md)", readme)
        self.assertIn("0 parked", readme)
        self.assertIn("## Priority", readme)
        self.assertIn("[Directions](index/directions.md): 1 items", readme)
        active = (self.root / "ACTIVE.md").read_text()
        self.assertIn("1 building on 1 branches · 0 parked with a branch", active)
        self.assertIn("## webapp", active)
        self.assertIn("`~/src/webapp-feat`", active)
        self.assertTrue((self.root / "index" / "areas" / "web.md").exists())
        self.assertIn("  - [Alt-1](../items/alt-1.md) (idea)", (self.root / "index" / "directions.md").read_text())
        self.assertIn("P1 [P-One]", (self.root / "index" / "accepted.md").read_text())
        for page in [self.root / "README.md", self.root / "ACTIVE.md", *(self.root / "index").rglob("*.md")]:
            text = page.read_text()
            self.assertIn("never edit", text.lower().replace("never edited by hand", "never edit"))
            for target in re.findall(r"\]\(([^)#]+)\)", text):
                self.assertTrue((page.parent / target).exists(), (page.name, target))
        for bodytext in ("A summary.", "What exists."):
            for page in self.root.rglob("*.md"):
                if "items" not in page.parts:
                    self.assertNotIn(bodytext, page.read_text())

    def test_stale_page_deleted_and_idempotent(self):
        self.seed()
        self.ideas("index")
        self.assertTrue((self.root / "index" / "areas" / "web.md").exists())
        self.ideas("set", "alt-1", "area=api")
        out = self.ideas("index")[1]
        self.assertIn("deleted index/areas/web.md", out)
        self.assertFalse((self.root / "index" / "areas" / "web.md").exists())
        self.assertIn("0 pages written", self.ideas("index")[1])

    def test_every_status_page_exists_even_when_empty(self):
        self.new("x")
        self.ideas("index")
        for s in T.STATUSES:
            self.assertEqual((self.root / "index" / f"{s}.md").exists(), s != "building", s)


class GrowCommit(Base):
    def test_grow_keeps_history_when_tracked(self):
        self.new("one")
        run_git(self.root, "add", "-A")
        run_git(self.root, "commit", "-qm", "one")
        self.assertIn("one: items/one/idea.md", self.ideas("grow", "one")[1])
        self.assertTrue((self.root / "items" / "one" / "idea.md").exists())
        self.assertFalse((self.root / "items" / "one.md").exists())
        self.assertIn("R", run_git(self.root, "status", "--short"))
        self.assertIn("one: already a folder", self.ideas("grow", "one")[1])

    def test_commit_commits_and_generates(self):
        self.new("one")
        rc, out = self.ideas("commit", "-m", "one: new")
        self.assertEqual(rc, 0, out)
        self.assertIn("one: new", run_git(self.root, "log", "--format=%s"))
        self.assertIn("README.md", run_git(self.root, "ls-files"))
        self.assertEqual(run_git(self.root, "status", "--short").strip(), "")

    def test_commit_aborts_on_invalid_item(self):
        self.new("one")
        self.ideas("commit", "-m", "first")
        (self.root / "items" / "broken.md").write_text("---\ntitle: x\nstatus: building\narea: a\nrepo: webapp\n"
                                                         "created: 2026-01-01\nupdated: 2026-01-01\n---\nb\n")
        (self.root / "items" / "one.md").write_text(self.text("one").replace("Context", "Context2"))
        rc, out = self.ideas("commit", "-m", "second")
        self.assertEqual(rc, 1)
        self.assertIn("aborting, nothing committed", out)
        self.assertEqual(run_git(self.root, "log", "--format=%s").split(), ["first"])

    def test_fmt_canonicalizes(self):
        (self.root / "items" / "a.md").write_text("---\nupdated: 2026-01-01\ncreated: 2026-01-01\nrepo: webapp\n"
                                                    "area: api\nstatus: idea\ntitle: 'Q: x'\n---\n\n\nBody\n\n")
        self.ideas("fmt")
        self.assertEqual(self.text("a"), '---\ntitle: "Q: x"\nstatus: idea\narea: api\nrepo: webapp\n'
                                         'created: 2026-01-01\nupdated: 2026-01-01\n---\nBody\n')

    def test_check_exit_code(self):
        self.new("one")
        self.assertEqual(self.ideas("check")[0], 0)
        (self.root / "items" / "one.md").write_text("---\ntitle: x\n---\nb\n")
        rc, out = self.ideas("check")
        self.assertEqual(rc, 1)
        self.assertIn("one: missing required field 'status'", out)
        self.assertIn("1 items, 5 problems", out)


if __name__ == "__main__":
    unittest.main()
