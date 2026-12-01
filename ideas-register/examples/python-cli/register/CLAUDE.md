# ideas

The ideas register for `webapp`, `site` and this register, and their study ground: every bigger or
significant improvement discussed (product, code, infrastructure, docs, the working conventions; a small
one needs no item), its status, a description that stands on its own and, once it grows, its study, its
draft design, its experiments and the plan of its build. Read and written through `python3 ideas` (standard
library only, runs from any directory). `ideas index` generates the pages for the forge, titles only and
never bodies, and none of them is edited by hand: `README.md`, `ACTIVE.md` and `index/`. Read `ACTIVE.md`
and the one page a question needs, not all of them; `ideas ls -q` searches the bodies. How an idea becomes
code in a repository: `../webapp/rules/designs.md` (and `../site/rules/designs.md`). The owner is Robin.

## Commands

```
I=~/src/ideas/ideas
python3 $I ls [-s building,adopting] [-a area] [-r repo] [-p parent] [-q regex] [--all] [-l]
python3 $I areas                                    counts per repo and area
python3 $I show <slug>...                           the item, and its folder's files
python3 $I new <slug> --title T --area A --repo R [--status S] [--parent P] [--value V] [--effort E]
               [--priority N] [--where W]... [--branch B]... [--worktree W]... --body-file F
python3 $I set <slug> status=done priority= commits+=abc1234 issues+=webapp#12 worktree= [--body-file F]
python3 $I grow <slug>...                           items/<slug>.md becomes items/<slug>/idea.md
python3 $I active                                   each build as it is on disk, then the drift notes
python3 $I review                                   advisory: missing where paths, stray plans, and the notes
python3 $I commit -m "..."                          fmt, check, index, commit
python3 -m unittest discover -s tests               the tool's tests
```

Repositories (the `repo` field): `webapp`, `site`, `ideas` (this register), or `all` for working
conventions. Checkouts are `<src>/<repo>`; feature worktrees are siblings, `<src>/<repo>-<feature>`.
Base branches: the remote's default branch, else `dev`, `main`, `master`. `site` and `ideas` are worked
directly on `main`; `webapp` uses feature branches. Shared branches no item owns: `dev`, `main`, `master`,
`prod`. Write worktrees as `~/...` (quote the tilde so the shell does not expand it, or give the absolute
path: the tool converts a path under the home directory).

## An idea is only an idea

An item may contradict another, be obsolete, moot or unjustified, and that is fine: the register is where
directions are explored, not where they are reconciled. Reconciling happens once, when an idea is adopted
into a repository. Alternatives studied side by side sit under one parent item (`parent:`), and
`index/directions.md` lists each parent with the items under it.

## Active ideas

An idea is active while it is being built: a branch, a worktree, commits, uncommitted code in a checkout or
an open PR carry its code, experiments included. An active idea has status `building` and is listed in
`ACTIVE.md`. An idea that is only researched, studied or planned is not active, whatever its folder holds.

- **Every branch has an owner.** A branch or worktree made for an idea goes on its item when it is made:
  `ideas set <slug> status=building branch=<branch> worktree=<path>`. A study whose experiments run as
  code on a branch is building too. A build paused with its branch kept is `parked`; `idea`, `studying`,
  `accepted` and `adopting` hold no branch, and `ideas check` refuses one there.
- **Work on a main branch counts too.** In the repositories worked on `main` (`site`, this register), an
  idea whose code is committed there is `building` with `branch=main`, and so is one whose code sits
  uncommitted in a checkout.
- **Closing.** When the branch has merged and the build is finished: `status=done`, the commits on the
  base, `worktree=` cleared, `priority=` cleared, and the worktree and the merged branch removed with
  Robin's go. The branch name stays as the record.
- **Keeping track.** A session starts from `ACTIVE.md`, then `ideas active`: each build as it is on disk
  and the drift notes. A note is settled by changing the register or by asking Robin. Never delete a
  branch or a worktree because a note named it.

## The way an idea becomes code

| status | means | what exists |
|---|---|---|
| `idea` | not yet judged | the description |
| `studying` | being studied or designed | experiments, a draft `design.md` in the folder |
| `accepted` | Robin judged it worth doing | `value` and `effort` |
| `adopting` | being compared against the repository | `## Adoption` with its flags |
| `building` | being built: active | `branch`, `worktree`, `plan.md` in the folder; listed in `ACTIVE.md` |
| `parked` | worth doing, deliberately waiting | a paused build keeps its `branch` and `worktree` |
| `done` | merged or decided | `commits`; the design now lives in the repo's `designs/`; no `worktree` |
| `dropped` | decided against | `## Why dropped` |

**Adopting.** Before building, compare the idea against what the target repository holds on its base
branch: its `designs/`, its `rules/` and the code they cover. Read the designs whose `covers` the idea
touches, then the code. Write every finding into the item's `## Adoption` section, one bullet each, with
what disagrees and where:

- the idea contradicts a design or a rule (name the file and heading);
- the code already does it, or does it differently (name the path);
- the idea is moot or obsolete given the current code;
- another item that is `adopting` or `building` touches the same designs (name its slug).

Each bullet ends with its resolution once there is one: the idea changes, the design or rule changes as
part of the build, or the idea is dropped. A disagreement with a rule or a design is Robin's to settle.
When every bullet is resolved, building starts: a new branch from the base, by default a sibling worktree,
and `status=building branch=<branch> worktree=<path>`. The same comparison runs again before the merge.

**Building.** The plan is `items/<slug>/plan.md`: the steps of this build against the code as it is that
day, ticked off with their commits as they land. It is never stored in the repository. On the branch, the
idea's design is written into the repository's `designs/` files that own the code it touches, harmonized
with the rest; designs cite the idea by slug and hold no experiments.

**Done.** The item gets its commits and `status=done`, `## Proposal` becomes `## Decision`; the draft
`design.md` can go, since the repository's designs now hold it. The experiments stay; the plan stays as the
record of the build. Parts left open become items of their own.

**Two paths.** When Robin asks for a change, ask whether it goes through the idea process or straight to a
branch. A branch made straight away still gets its item (`building`) so that it has an owner.

## An item

`items/<slug>.md` while it is only a description; `items/<slug>/idea.md` once it holds more (`ideas
grow`). The folder holds, beside `idea.md`: `design.md` (the draft design), `experiments/<date>-<name>.md`
(one write-up per run, opening with its method), `plan.md` (while building, and as the record), and
imported sources keeping their file names and section numbers.

Frontmatter, in this order:

| field | holds |
|---|---|
| `title` | the change, as a short phrase |
| `status` | one of the table above |
| `priority` | Robin's rank for the few items that come first, `1` highest; open items only |
| `parent` | the item this one is an alternative or a part under |
| `area` | the subsystem (`ideas areas` lists those in use; reuse one before adding one) |
| `repo` | `webapp`, `site`, `ideas`, or `all` |
| `value` | `high` (quality of the product's core output, a customer outcome, a recurring cost removed) · `medium` · `low` |
| `effort` | `S` half a day · `M` a few days · `L` a week or two · `XL` more |
| `blocked_by` | slugs of items that must land first |
| `where` | other places that hold the idea: `<path> [§section] [@ branch]`; a register path starts with `items/`, another repository's path with its name (`webapp/designs/notes-service.md`), a home path with `~/` |
| `branch` | the branches carrying the item's code, bare names |
| `worktree` | the checkouts holding them (`~/src/webapp-<feature>`), cleared when the item closes |
| `pr`, `commits` | the work in git; `commits` are short hashes on the base, `<repo>@<hash>` for another repository |
| `issues` | tracker issues folded into the item: `<repo>#<number>` |
| `created`, `updated` | dates, kept by the tool |

`value` and `effort` are required from `accepted` on; `building` requires `branch`; `idea`, `studying`,
`accepted` and `adopting` hold no `branch` or `worktree`, a closed item no `worktree`, `priority` only
while open; `adopting` requires `## Adoption`, `dropped` requires `## Why dropped`.

The description stands alone: someone who never saw the conversation can understand the idea, judge it and
pick it up. Its shape: a summary of two to four sentences; `## Context` (what exists, the problem, who
asked and when); `## Proposal` (`## Decision` once done, `## Why dropped` once dropped); `## Adoption`
(while adopting and building); `## Open` (left out when nothing is). Usually 12 to 35 lines; a long design
goes in the folder's `design.md`.

## Rules

- When a session discusses an idea, write or update its item then, with what was said and decided, so
  nothing has to be recovered from the conversation later. Only bigger ideas get an item.
- Write Robin's decisions in Robin's words, quoted or closely paraphrased, with the date. What follows
  from them or fills a gap is written as the agent's reading or proposal.
- Check before proposing: `ideas ls --all -q <regex>`.
- A session that creates a branch or a worktree, commits an item's code or merges it updates the item's
  status, `branch`, `worktree` and `commits` in the same session, so `ACTIVE.md` stays true.
- Done and dropped items stay. `ls` hides them unless `--all` or `-s`.
- Slugs are stable kebab-case; other items, commit messages, designs and code cite them.
- Prose: plain present-tense sentences, files and symbols in backticks with repository-relative paths,
  other items by slug. Imported sources and experiment write-ups keep the wording of their moment.
- Commit with `ideas commit -m "<slug>: what changed"`. It commits every pending change in the tree,
  another session's included: run `git status` in the register first, and when files that are not yours
  are pending, say in the message that they went in.
