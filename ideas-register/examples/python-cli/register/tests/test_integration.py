"""Integration tests: drift notes against throwaway git repositories, never the real ones."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from loader import load

T = load()
TODAY = "2026-12-01"
RECENT = "2026-11-28T12:00:00"
OLD = "2026-10-01T12:00:00"


class Repos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmpdir = os.path.realpath(self.tmp.name)
        self.saved = {k: os.environ.get(k) for k in ("HOME", "IDEAS_TODAY")}
        os.environ["HOME"] = self.tmpdir
        os.environ["IDEAS_TODAY"] = TODAY
        self.addCleanup(self.restore)
        T.SRC = Path(self.tmpdir) / "src"
        T.REPOS = ["app", "ideas"]
        T.CHECKOUT_OVERRIDES = {}
        (T.SRC / "ideas" / "items").mkdir(parents=True)
        self.reg = T.Register(T.SRC / "ideas")

    def restore(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def git(self, repo, *a, date=RECENT):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@x", GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        r = subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, (a, r.stderr))
        return r.stdout

    def commit(self, repo, name="f.txt", date=RECENT):
        p = Path(repo) / name
        p.write_text(p.read_text() + "x\n" if p.exists() else "x\n")
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", f"c {name}", date=date)

    def mkrepo(self, name="app", main="main", remote=True):
        path = T.SRC / name
        path.mkdir(parents=True)
        self.git(path, "init", "-q", "-b", main)
        self.commit(path, date=RECENT)
        if remote:
            bare = Path(self.tmpdir) / "remotes" / f"{name}.git"
            subprocess.run(["git", "init", "-q", "--bare", "-b", main, str(bare)], check=True)
            self.git(path, "remote", "add", "origin", str(bare))
            self.git(path, "push", "-q", "-u", "origin", main)
            self.git(path, "remote", "set-head", "origin", main)
        return path

    def item(self, slug, **kw):
        f = {"title": slug, "status": "building", "area": "api", "repo": "app", "value": "low",
             "effort": "S", "created": "2026-11-01", "updated": "2026-11-01"}
        f.update(kw)
        it = T.Item(slug, self.reg.items_dir / f"{slug}.md", False, f, "Body.")
        self.reg.save(it)

    def notes(self):
        items, errs = self.reg.load()
        self.assertEqual(T.check_all(items, errs), [])
        return T.drift(items, T.read_states())[1]

    def branch(self, app, name, commits=1, date=RECENT, start="main"):
        self.git(app, "checkout", "-q", "-b", name, start)
        for i in range(commits):
            self.commit(app, f"{name.replace('/', '_')}-{i}.txt", date=date)
        self.git(app, "checkout", "-q", "main")


class BaseDetection(Repos):
    def base(self, **kw):
        s = T.RepoState("app")
        return s.base

    def test_remote_default_wins(self):
        app = self.mkrepo(main="trunk")
        self.git(app, "branch", "dev")
        self.assertEqual(self.base(), "trunk")

    def test_dev_main_master_order(self):
        app = self.mkrepo(main="master", remote=False)
        self.assertEqual(self.base(), "master")
        self.git(app, "branch", "main")
        self.assertEqual(self.base(), "main")
        self.git(app, "branch", "dev")
        self.assertEqual(self.base(), "dev")

    def test_missing_repo_yields_nothing(self):
        self.assertFalse(T.RepoState("app").ok)
        self.assertEqual(self.notes(), [])


class DriftNotes(Repos):
    def build_world(self):
        app = self.mkrepo()
        wt = lambda n: T.SRC / f"app-{n}"
        # feat-a: pushed, then one more local commit; a worktree on it the item does not name
        self.branch(app, "feat-a", 1)
        self.git(app, "push", "-q", "-u", "origin", "feat-a")
        self.git(app, "checkout", "-q", "feat-a")
        self.commit(app, "a2.txt")
        self.git(app, "checkout", "-q", "main")
        self.git(app, "worktree", "add", "-q", str(wt("a")), "feat-a")
        # merged-b: nothing ahead
        self.git(app, "branch", "merged-b")
        # idle-c: one backdated commit
        self.branch(app, "idle-c", 1, date=OLD)
        # ok-e: claimed, worktree named, dirty is fine
        self.branch(app, "ok-e", 1)
        self.git(app, "worktree", "add", "-q", str(wt("e")), "ok-e")
        (wt("e") / "wip.txt").write_text("w")
        # stray branch named by a non-build item
        self.branch(app, "stray", 1)
        # unclaimed worktree on branch lone, one dirty file
        self.branch(app, "lone", 1)
        self.git(app, "worktree", "add", "-q", str(wt("lone")), "lone")
        (wt("lone") / "dirty.txt").write_text("d")
        # detached worktree
        self.git(app, "worktree", "add", "-q", "--detach", str(wt("det")), "main")
        # main checkout: one uncommitted file and one unpushed commit
        self.commit(app, "local.txt")
        (app / "untracked.txt").write_text("u")
        self.item("feat-a-item", branch=["feat-a"], worktree=[])
        self.item("merged-item", branch=["merged-b"])
        self.item("idle-item", branch=["idle-c"])
        self.item("ok-item", branch=["ok-e"], worktree=["~/src/app-e"])
        self.item("ghost-item", branch=["nonexistent"], worktree=["~/src/nope"])
        self.item("stray-idea", status="idea", value="", effort="", branch=[])
        it = self.reg.load()[0]["stray-idea"]
        it.fields["status"] = "done"
        it.fields["branch"] = ["stray"]
        for k in ("value", "effort"):
            it.fields.pop(k, None)
        self.reg.save(it)
        return app

    def test_each_note_fires_exactly_once(self):
        self.build_world()
        h = self.tmpdir
        self.assertEqual(sorted(self.notes()), sorted([
            "feat-a-item: worktree ~/src/app-a holds branch feat-a: worktree+=~/src/app-a",
            "merged-item: branch merged-b is merged into main with nothing ahead: done, or does the build go on elsewhere?",
            "idle-item: branch idle-c idle since 2026-10-01",
            "ghost-item: branch nonexistent does not exist in ~/src/app",
            "ghost-item: worktree ~/src/nope does not exist",
            "app: branch stray (last 2026-11-28, 1 ahead of main) is claimed by no open item; stray-idea is done",
            "app: branch lone (last 2026-11-28, 1 ahead of main) is claimed by no open item",
            "app: worktree ~/src/app-lone [lone, 1 uncommitted] is claimed by no open item",
            "app: worktree ~/src/app-det [detached HEAD, 0 uncommitted] is claimed by no open item",
            "app: the main checkout ~/src/app on main holds 1 uncommitted files and 1 unpushed commits",
        ]))

    def test_active_lists_every_build_branch_with_facts(self):
        self.build_world()
        items, _ = self.reg.load()
        infos, _ = T.drift(items, T.read_states())
        text = "\n".join(T.format_active(infos, items))
        self.assertIn("app / feat-a", text)
        self.assertIn("2 ahead, 1 behind main · 1 unpushed to origin/feat-a", text)
        self.assertIn("~/src/app-e (1 uncommitted)", text)
        self.assertIn("app / idle-c", text)
        self.assertIn("last commit 2026-10-01", text)
        self.assertNotIn("nonexistent", text)
        self.assertNotIn("app / lone", text)

    def test_clean_state_has_no_notes(self):
        app = self.mkrepo()
        self.branch(app, "feat", 1)
        self.git(app, "worktree", "add", "-q", str(T.SRC / "app-feat"), "feat")
        self.item("feat-item", branch=["feat"], worktree=["~/src/app-feat"])
        self.assertEqual(self.notes(), [])

    def test_parked_with_branch_is_a_build_but_never_idle_or_merged(self):
        app = self.mkrepo()
        self.git(app, "branch", "old-park")
        self.item("parked-item", status="parked", branch=["old-park"], value="", effort="")
        self.assertEqual(self.notes(), [])

    def test_branch_main_build_in_a_main_repo(self):
        app = self.mkrepo()
        (app / "draft.txt").write_text("d")
        self.item("main-build", branch=["main"])
        self.assertEqual(self.notes(), ["app: the main checkout ~/src/app on main holds 1 uncommitted files"])

    def test_fresh_branch_is_not_a_merged_branch(self):
        app = self.mkrepo()
        self.git(app, "branch", "fresh-b")
        self.item("fresh-item", branch=["fresh-b"])
        self.assertEqual(self.notes(), [])
        self.git(app, "checkout", "-q", "fresh-b")
        self.commit(app, "w.txt")
        self.git(app, "checkout", "-q", "main")
        self.git(app, "merge", "-q", "--ff-only", "fresh-b")      # now merged for real
        self.assertTrue(any("fresh-item: branch fresh-b is merged into main with nothing ahead" in n
                            for n in self.notes()))

    def test_idle_threshold_boundary(self):
        app = self.mkrepo()
        self.branch(app, "fresh", 1, date="2026-11-17T12:00:00")   # 14 days
        self.branch(app, "stale", 1, date="2026-11-16T12:00:00")   # 15 days
        self.item("fresh-item", branch=["fresh"])
        self.item("stale-item", branch=["stale"])
        self.assertEqual(self.notes(), ["stale-item: branch stale idle since 2026-11-16"])

    def test_review_adds_where_and_plan_notes(self):
        self.mkrepo()
        self.item("idea-one", status="idea", value="", effort="", where=["app/missing.py", "app/f.txt", "app/x.py @ b"])
        it = self.reg.load()[0]["idea-one"]
        self.reg.save(it)
        self.reg_grow("idea-one")
        (self.reg.items_dir / "idea-one" / "plan.md").write_text("p")
        import io, contextlib
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            T.cmd_review(self.reg)
        lines = out.getvalue().splitlines()
        self.assertIn("idea-one: where 'app/missing.py' does not exist", lines)
        self.assertIn("idea-one: plan.md present while idea", lines)
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[-1], "2 notes")

    def reg_grow(self, slug):
        d = self.reg.items_dir / slug
        d.mkdir()
        (self.reg.items_dir / f"{slug}.md").rename(d / "idea.md")

    def test_failing_vcs_yields_no_data_no_error(self):
        (T.SRC / "app").mkdir()           # a directory that is not a repository
        self.item("lost", branch=["x"])
        self.assertEqual(self.notes(), [])


if __name__ == "__main__":
    unittest.main()
