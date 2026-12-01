# ideas-register: a reference build

The `ideas` tool and register of [the essence of an ideas register](../../ESSENCE.md), built by a
coding agent (Claude Sonnet) from the essence and the environment of [`../../context/`](../../context/)
alone, without access to the system the essence was distilled from, and with no user to ask: every
question the essence says to ask went into [`DECISIONS.md`](DECISIONS.md) with the answer taken, and
every owner's judgement it needed is marked there as made on the owner's behalf. In that file, `ENV`
is the environment root (`workspace/` of the context).

[`register/`](register/) is the register repository as it stood after the agent's acceptance run,
without its git history:

- [`register/ideas`](register/ideas): the tool, one file, Python 3.9 or later on the standard library;
  every command of Appendix D but the optional `roadmap`;
- [`register/CLAUDE.md`](register/CLAUDE.md): the register's agent instructions (Appendix F);
- `register/items/`: seven items seeded from the context's repositories (the rate limit and the
  search branch as builds, the uncommitted site edit as a build on `main`, the SQLite store and the
  blog plan as ideas, per-user accounts dropped as the TODO list says, and the zip export driven from
  `idea` to `done`);
- [`register/README.md`](register/README.md), [`register/ACTIVE.md`](register/ACTIVE.md) and
  `register/index/`: the generated pages;
- `register/tests/`: 53 tests, unit, functional and integration against throwaway repositories.

```bash
cd register && python3 -m unittest discover -s tests
```

The tool finds the code repositories beside the register (`<src>` is its parent folder, or
`IDEAS_SRC`). To run it against the context, copy `register/` to `workspace/src/ideas` and run
`HOME=$PWD/workspace python3 workspace/src/ideas/ideas active`.

## Where it differs from the essence as it stands

It was built from the essence's first version, and what it found is what the essence now says:

- **A new branch read as merged.** The first version's note called every build branch with nothing
  ahead of its base merged, so it fired right after a branch was recorded. This build exempts a branch
  whose reflog holds only its creation and that is not behind the base, by its own rule; the essence
  now reads the reflog for three outcomes (merged, not started, or both readings) in §8 and
  Appendix C.
- **`repo: all` builds.** This build looks a branch up in every repository; the essence now refuses a
  branch on an item for all repositories (Appendix B, rule 12).
- **The branch pattern, the `~` the shell expands, the short name in the upstream query, `ls -p`, the
  `set` grammar**: this build settled each one itself; the essence now states them (Appendices A, C
  and D).
- **The output of `active`** has this build's own layout, made before Appendix E had a sample.
