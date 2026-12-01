# DECISIONS (test harness; the owner is Robin, there is no user to ask)

Format: question, options, recommendation taken. "Judgement" entries are Robin's calls made by the agent on
Robin's behalf for the test; they are not Robin's words.

## Questions the essence says to ask (§0, §17), answered with the recommendation taken

1. **Which repositories does the register cover?** Options: webapp and site only; add the register itself.
   Taken: `webapp`, `site`, `ideas` (the register, worked on main, as the reference design covers its own
   register) plus `all`. `webapp-rate-limit` is a worktree of `webapp`, not a repository.
2. **Where does the register live and what is it called?** Taken: `<src>/ideas` (ENV/src/ideas), a new git
   repository beside the others, base branch `main`, no remote (nothing to push to; the forge rendering of
   frontmatter and relative links could not be checked here).
3. **Who is the owner?** Robin (they/them). Decisions are attributed "Robin, <date>" only when they are the
   owner's words; everything made up for this test is marked a judgement on Robin's behalf.
4. **Base branches and shared branches.** `webapp` and `site`: `main`, taken from `refs/remotes/origin/HEAD`.
   Shared branches no item owns: `dev main master prod` (reference default).
5. **Which repositories are worked directly on main (builds carry `branch=main`)?** Options: none; site;
   site and the register. Taken: `site` and `ideas`. `webapp` uses feature branches (it has a
   `feature/rate-limit` worktree).
6. **Where do feature worktrees go?** Taken: sibling `<src>/<repo>-<feature>`, as `webapp-rate-limit` already is.
7. **Which agent-instruction file?** The repositories have none. Options: `AGENTS.md` (tool neutral),
   `CLAUDE.md`. Taken: `CLAUDE.md` in the register, `webapp` and `site`, because the coding agent in use
   reads that name.
8. **Do the code repositories have designs?** No. Options: adopt a `designs/` convention, or compare ideas
   against docs and code. Taken: `webapp` adopts it (`designs/notes-service.md` covering `app/server.py` and
   `app/store.py`, with `designs/check.py` validating headers and listing uncovered code); `site` does not
   (one static page, no subsystems), its `rules/designs.md` says so and adoption compares against the files.
9. **The designs rule file path.** Taken: `rules/designs.md` in each of `webapp` and `site`.
10. **Starting areas.** Drawn from the TODO list and the site: `auth`, `search`, `storage`, `api`, `content`,
    `blog`.
11. **Idle threshold, value and effort scales, commit message convention.** Reference defaults: 14 days,
    high/medium/low, S/M/L/XL, `<slug>: what changed`.
12. **Public roadmap projection (§12) and inbound material.** Not wanted: the site is one static page with
    no roadmap rendering, and no inbound material exists. Not built.
13. **Issue tracker.** None exists (the repositories have only bare origins). No `issues` folded.
14. **Should the TODO bullets be removed from `webapp/TODO.md` after seeding?** Options: remove, leave.
    Taken: leave; it is the owner's file, and the items cite it in `where`.
15. **Should the conventions commits be pushed to the bare origins?** Taken: no. The commits stay unpushed
    (the drift notes show them) so the unpushed-commit note stays testable; pushing is Robin's call.
16. **Should the draft `index.html` change in `site` be committed?** Taken: no, it stays uncommitted and is
    carried by `site-pricing-section` (`building`, `branch=main`).
17. **Where do the checkout paths go in `where` entries?** `webapp/...` and `site/...` (repository-name form).

## Judgements made on Robin's behalf for the test (not Robin's words)

- `rate-limit-login`: status `building`, value `high`, effort `S` (the code exists on `feature/rate-limit`;
  someone is hammering `/login` per `webapp/TODO.md`).
- `notes-fulltext-search`: status `building` with `branch=search-index` (code exists on the branch).
  Alternative was `parked` ("worth doing, deliberately waiting"), not chosen because the TODO says only
  "stalled, not sure the approach works": the idle note stays on as a question to Robin. Value `medium`,
  effort `M`.
- `site-pricing-section`: `building`, `branch=main`, value `low`, effort `S`.
- `per-user-accounts`: `dropped`, reason quoted from `webapp/TODO.md` ("decided against for now: one
  user"); speaker and date of that decision are not in the source and are not invented.
- `notes-sqlite-store`, `notes-zip-export` (at the start), `blog-redesign`: left at `idea` (not yet judged).
- `notes-zip-export`: accepted on 2026-12-01 with value `medium`, effort `S`.
- `notes-zip-export` adoption flags settled by Robin, 2026-12-01 (judgement for the test): the design
  `designs/notes-service.md` changes to four endpoints as part of the build; the idea changes to reuse
  `Store.load()`; the overlap with `rate-limit-login` is handled by rebasing whichever merges second.
- Merge of `notes-zip-export` into `webapp` `main` with `--no-ff` (go to merge).
- The go to remove the worktree `~/src/webapp-notes-zip-export` and the merged branch `notes-zip-export`:
  given (test judgement) after the item was `done`. The agent did not remove them before that.
- `old-cleanup` (merged, claimed by no item) was left alone: removal needs Robin's go and none was
  given for it. Its note stays on purpose.
- The unclaimed-branch and dirty-worktree trial (§14) used two throwaway branches/worktrees made by the
  agent itself (`trial-unclaimed`, `trial-other`, `~/src/webapp-trial`); removing its own throwaways
  needed no go.
- `site/plans/blog-redesign.md` was moved (verbatim) into `items/blog-redesign/blog-redesign-plan.md` and
  removed from `site` (§13.5). Named `blog-redesign-plan.md`, not `plan.md`, so that `review` does not
  report a plan in a non-build item.

## Deviations from the essence text, with reason

- The "merged into base with nothing ahead" note does not fire for a branch that was never committed to
  (at the base tip, reflog holds only its creation). Without this the note is false right after a branch is
  created and the item set to `building` (see the report).
- `branch` entries starting with `/` or containing `..` are refused (the appendix regex alone accepts an
  absolute path).
- Worktree values given as absolute paths under `$HOME` are rewritten to `~/...` (a shell expands an
  unquoted `~` before the tool sees it).
- `area` must be a plain word (it becomes a page file name).
- `active` prints `no upstream` for a branch without one.
