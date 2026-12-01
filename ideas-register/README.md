# The essence of an ideas register

The one place where every bigger improvement idea for a set of code repositories lives, from its
first mention through its study, the owner's judgement, its comparison against the code, its build
and its closure, and afterwards as the memory of what was decided and why. One plain-text file per
idea in a git repository of its own, outside every working copy; a dependency-free tool through
which coding agents read and write it and which refuses impossible states; small title-only index
pages for the human; and drift checks that compare the register against the branches, worktrees and
uncommitted work on disk. [`ESSENCE.md`](ESSENCE.md) is the spec: the invariants, the lifecycle,
the item, the tool, the pages, the drift checks, the session conventions, the contract with the
code repositories' designs, testing, the lessons, and appendices exact enough to build from.

It is a sibling of [the agent-kept CRM](../crm/): the same shape (records in git, an agent editing
through a validating tool, a human deciding), applied to ideas and the code they become.

## Try it

Open [`context/`](context/) in your coding agent, run `python3 make_env.py` there, and say:

> **"Build me an ideas register from this essence in this context."**

The agent reads the essence and [`context/AGENTS.md`](context/AGENTS.md), builds the tool and the
register beside the two repositories the script made, seeds it from what they hold, and proves it
the way §14 of the essence says: one idea driven from `idea` to `done` through a real branch,
worktree, commits and merge, with the drift checks describing the disk exactly at every step.

[`examples/python-cli/`](examples/python-cli/) is what an agent built from the essence alone, with
every choice it made in its `DECISIONS.md`; look at it after your own build.

To build one for your own repositories instead, hand the agent the essence alone, beside them: it
starts by reading where your ideas live today and asks before choosing the repositories, the owner,
the areas or where the register lives (§17).

## Where it comes from

The essence was distilled from a register in daily use by one person and their coding agents across
a product repository and its siblings, where it holds several hundred ideas. Its ideas, the product
and its customers are not part of it; the example item and the context are invented.
