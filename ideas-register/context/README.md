# The ideas-register context

A starting environment for building the ideas register from [`../ESSENCE.md`](../ESSENCE.md): a
build brief for the coding agent ([`AGENTS.md`](AGENTS.md)) and a script
([`make_env.py`](make_env.py)) that creates two small code repositories, with bare origins, in the
states the register's drift checks have to read correctly: a merged branch, a branch idle for 30
days, a feature branch in a sibling worktree, an unpushed commit, a repository worked directly on
`main` with uncommitted work, a TODO list and a plan file to seed from. The repositories are made by
a script rather than kept here because their state is git's own: branches, worktrees, commit dates
and upstreams. Everything in them is invented.
