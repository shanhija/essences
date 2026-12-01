# Build brief: the ideas register

Read **[`../ESSENCE.md`](../ESSENCE.md)** first; it is the spec. Your job is the whole register it
describes, for the two code repositories this context creates.

## The environment

```bash
python3 make_env.py            # creates ./workspace (ignored by git); refuses an existing one
```

`workspace` stands in for a home directory: wherever the essence says `~/` or the home directory, it
means `workspace/`, and `<src>` is `workspace/src`. Run the tool, its tests and your git commands with
`HOME` set to the absolute path of `workspace`. It holds:

- `src/webapp`: a small notes service on `main`, with a bare origin whose HEAD is set. A `TODO.md` of
  ideas; a merged branch `old-cleanup`; `search-index` one commit ahead, last commit 30 days ago;
  `feature/rate-limit` two commits ahead, checked out in the sibling worktree `src/webapp-rate-limit`;
  one commit on `main` not pushed.
- `src/site`: a static site worked directly on `main`, with a bare origin and no remote HEAD set; a
  plan file under `plans/`; one uncommitted edit.

Build the register as a new git repository beside them (§17 asks where; `workspace/src/ideas` is a
good default). The essence tells you to ask the user where a choice is open: do, and write every
choice and its reason into a `DECISIONS.md`. Do not look for another register on the machine; what
the essence leaves out is a finding to report.

## What to build

- **The tool**: the commands of **Appendix D**, the frontmatter of **Appendix A**, the validation
  rules of **Appendix B**, the drift notes of **Appendix C** in their exact wording, and the pages of
  **Appendix E**. A dependency-free build (the language's standard library only) is recommended:
  lesson 16.
- **The instructions**: the register's agent-instructions file (**Appendix F**), and the section and
  the designs rule for each code repository (**Appendix G**).
- **Seeding** from what the repositories hold (**§13**): the TODO list, the plan, the branches and
  the worktree, the uncommitted work.
- **The tests of §14**: unit, functional, and integration tests against throwaway repositories.

The optional extras of §12 (inbound material, a public roadmap) are not needed here.

## Verify

1. **The inventory.** Before any item exists, `review` gives exactly these six notes (the dates are
   those of the day `make_env.py` ran; the register's own checkout adds one while it holds
   uncommitted work):

   ```
   webapp: branch feature/rate-limit (last <today>, 2 ahead of main) is claimed by no open item
   webapp: branch old-cleanup (last <today>, 0 ahead of main) is claimed by no open item
   webapp: branch search-index (last <30 days ago>, 1 ahead of main) is claimed by no open item
   webapp: worktree ~/src/webapp-rate-limit [feature/rate-limit, 0 uncommitted] is claimed by no open item
   webapp: the main checkout ~/src/webapp on main holds 1 unpushed commits
   site: the main checkout ~/src/site on main holds 1 uncommitted files
   ```

2. **Seeding.** Every branch and worktree has an owner item, or stays as a note you can explain (a
   merged branch waiting for the owner's go). The typo fix in the TODO list gets no item (§2.8); the
   idea the TODO says was decided against is `dropped` with that reason.
3. **The build acceptance of §14.** Take one idea (the zip export is a good one) through the whole
   lifecycle: `accepted` with value and effort, `adopting` with at least one real flag and its
   resolution, a branch in a sibling worktree recorded as `building` (no note, and `active` says
   `no commits yet`), commits, the merge, `done` with its commits and the worktree cleared, then the
   worktree and the branch removed. At every step `active` and `review` must describe the disk
   exactly: no missed branch, no false note.
4. **The notes fire.** Leave a branch unclaimed and a worktree dirty, and see both notes appear.

There is no scripted acceptance test for this essence yet: the proof is that run.
