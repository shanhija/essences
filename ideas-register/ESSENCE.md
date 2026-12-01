# The essence of an ideas register

> **What "an essence" is:** the distilled functional core of a working system: its invariants,
> contracts, state model and hard-won lessons, with every vendor or tool abstracted to a *role*,
> written so an LLM with access to your environment can regrow the system in your stack. Not a
> tutorial, not a product, not a project-bound spec: a *transplantable* definition. This is one
> instance of the format ("the essence of X"); [the essence of a watchdog](../watchdog/ESSENCE.md)
> and [the essence of an agent-kept CRM](../crm/ESSENCE.md) are others.

## 0. How to read this document

This describes the **behaviour** of an *ideas register*: the one place where every bigger improvement
idea for a set of code repositories lives, from the first time it is mentioned, through its study, the
owner's judgement, its comparison against the code, its build and its closure, and afterwards as the
memory of what was decided and why. It is built for one human owner working with coding agents across
many sessions, branches and checkouts at once: the agents read and write the register, the owner
decides.

It is written so you can hand it to a coding agent that has access to *your* repositories and say:
*"build me an ideas register from this essence, for these repos."* It therefore describes **roles,
contracts and invariants**, not products. Wherever you see a role in **bold-italic** (***version
control***, ***code forge***, ***coding agent***), map it to what you already run. Concrete tools
appear only as *"e.g."* illustrations. A few choices are flagged as *preferences, not principles*:
adopt or drop those freely.

Read it in passes:

1. §1 to §3 for the philosophy and the vocabulary.
2. §4 to §8 for the lifecycle, the item, the tool and its pages: this is the build order.
3. §9 to §13 for how agents work with it, the contract with the code repositories, concurrency,
   optional extras and seeding; §14 for testing; §16 for a phased start.
4. **Appendices A to I** for the implementable detail: the exact frontmatter schema, the validation
   rules, the drift checks against the disk, the command contract, the generated pages, the agent
   instructions to install, reference defaults and a worked example item.

**Before you build, map the essence to this environment (§17).** Assume the repositories the register
will cover sit beside the folder this file is in, or are named by the user. Look for where ideas live
today (an issue tracker, plan files, TODO notes, agent memory, branches nobody remembers), which
instruction files the coding agents already read, which branch is each repo's base, and where a new
small repository can live. Where a choice is not obvious (which repos, where the register lives, who
the owner is, which areas to start with), **ask the user with a concrete suggestion instead of
inventing one.** When no one can be asked (a headless run), write the question, the options and your
recommendation into a decisions file, and proceed with the recommendation.

**You are not done when the tool passes its tests; you are done when the register tells the truth.**
Build it, seed it, then take one real idea through a real session to a branch, commits, a merge and
closure, and confirm at every step that the register's view of work in flight matches the disk
exactly (§14).

---

## 1. What it is, in one paragraph

A small repository of its own, outside every working copy of the code, holds one plain-text file per
idea: a frontmatter block (status, area, target repository, value, effort, the branches that carry its
code, and so on) and a description that stands on its own. A single dependency-free command-line tool
is the way agents read and write it: it lists with filters, shows, adds, updates, validates, grows an
item into a folder when it gathers a study, a draft design, experiments or a build plan, and
regenerates small title-only index pages that a ***code forge*** renders for humans. An idea moves
through a fixed lifecycle (idea, studying, accepted, adopting, building, then done, parked or
dropped); the owner makes the judgement calls, the agents record them, and validation refuses states
that cannot be true. The tool also reads the code repositories on disk and reports where the register
and reality disagree: a branch no idea claims, a build whose branch has merged or gone idle, work that
exists only uncommitted on one machine. Done and dropped ideas stay forever: they answer *"did we
already discuss this, and what did we decide?"*

---

## 2. Operating principles (the invariants that matter most)

These are the load-bearing decisions. Keep these and change everything else, and you have the same
system. Drop one to save effort, and you will rebuild it after the first month of drift.

1. **One idea, one file, and its description stands alone.** Someone who never saw the conversation
   behind an idea can read its file, understand it, judge it and pick it up. An item never depends on
   a chat transcript, a session id or anyone's memory: the context is written into the item.

2. **One register, outside every working copy.** The register is its own repository beside the code
   repositories, never inside one of them, so every branch, worktree and session sees the same
   register. A `repo` field names the repository an idea targets, so one register covers a product
   repository and all its siblings, plus the working conventions that span them.

3. **One tool reads and writes it, and validates every write.** Agents do not hand-edit frontmatter
   or generated pages. The tool canonicalizes formatting, refuses invalid states, and regenerates the
   indexes at every commit. It uses only the language's standard library, so it runs from any
   directory, worktree or machine without setup.

4. **Read narrowly.** The generated pages carry titles and fields, never bodies, and they are split
   (one page per status, one per area, one for work in flight) so that no session reads the whole
   register to find one list. Bodies are searched by query, not read in bulk. A session starts from
   the page of active work.

5. **An idea is only an idea.** Items may contradict each other, be obsolete, moot or unjustified,
   and that is fine: the register is where directions are explored, not where they are reconciled.
   Reconciling happens once, when an idea is adopted, against what the target repository actually
   holds. Alternatives studied side by side sit under one parent item.

6. **Status follows evidence, not intention.** An idea is *active* exactly when code exists for it:
   a branch, a worktree, commits, uncommitted files in a checkout or an open pull request, experiments
   included. Research, studies and plans are never active, however much of them there is. Every
   branch has an owner item, and the tool compares the register against the disk and names every
   disagreement.

7. **The owner decides; the agent records.** Judgement (worth doing, value and effort, priority,
   settling a conflict with a design or rule, dropping) belongs to the human owner. A decision
   recorded as the owner's is what they said, quoted or closely paraphrased, with the date. Whatever
   follows from it or fills a gap in it is written as the agent's reading or proposal, never as the
   owner's decision.

8. **Record unasked, in the same session.** When a session discusses a bigger improvement it does
   not finish (proposed, deferred, paused, or rejected for a reason), it writes or updates the item
   before it ends. A session that creates a branch or worktree for an idea, commits its code or merges
   it, updates the item then. Small things (a review point, a wording, a question settled on the spot)
   get no item: noise in the register costs more than it saves.

9. **Nothing is deleted.** Done and dropped items stay, with their decision or their reason. Before
   proposing anything, an agent searches the whole register, closed items included, so a dropped idea
   comes back with its reason instead of as new.

10. **Three homes, never mixed.** The register holds ideas with their studies, draft designs,
    experiments and build plans. Each code repository holds *designs* that describe its built code in
    the present tense and nothing unbuilt. Working material (environment setup, runbooks, agent
    conventions) lives in the repository's docs. A build plan is transient and never stored in a code
    repository.

11. **Strict on its own state, advisory on the world.** Validation of the register's own files blocks
    a commit. Checks that read other repositories on disk, which can be in any state, only advise and
    never block.

---

## 3. Core concepts (the vocabulary)

| Concept | What it is |
|---|---|
| **Register** | The repository of ideas: `items/`, the tool, the register's agent-instructions file and the generated pages. |
| **Item** | One idea: `items/<slug>.md`, or `items/<slug>/idea.md` once it has grown a folder. |
| **Slug** | The item's stable kebab-case id. Other items, commit messages, designs and code comments cite it, so it is never renamed. |
| **Frontmatter** | The item's fields (Appendix A), in a strict subset of YAML that the tool parses and writes canonically. |
| **Description** | The item's body, in a fixed shape: summary, Context, Proposal (or Decision, or Why dropped), Adoption, Open (§5). |
| **Status** | Where the idea is in its lifecycle (§4). Open: `building`, `adopting`, `accepted`, `studying`, `idea`, `parked`. Closed: `done`, `dropped`. |
| **Area** | The subsystem an idea touches: a free word from a list that grows slowly (reuse one before adding one). |
| **Repo** | The repository the idea's code would go to, from a fixed configured list, or `all` for working conventions that span them. |
| **Parent / direction** | An item under which alternatives or parts are studied side by side. The directions page lists each parent with the items under it. |
| **Folder** | What an item grows into when it holds more than its description: a draft design, experiments, a plan, imported sources. |
| **Where** | Other places that hold part of the idea: a path in the register, in another repository or in the home directory, optionally with a section and a branch. |
| **Branch / worktree** | The branches that carry an item's code and the checkouts that hold them. Only builds have them. |
| **Owner** *(human role)* | The person who judges, ranks and settles. One per register in the reference design. |
| ***Coding agent*** *(AI role)* | The LLM coding agent that holds sessions with the owner, writes code in the repositories, and reads and writes the register through the tool. Several sessions may run at once. |
| ***Version control*** | Branches, worktrees (several checkouts of one repository), commits, upstreams (e.g. git). The register is itself a repository in it. |
| ***Code forge*** | Hosts the repositories and renders markdown with relative links, ideally frontmatter too: where humans browse the register (e.g. any self-hosted or hosted forge). |
| ***Issue tracker*** *(optional)* | Where ideas used to live. Its issues are folded into items and cited as `<repo>#<number>`. |
| **Generated pages** | `README.md`, `ACTIVE.md` and `index/`, written by the tool from the items and never edited by hand. |
| **Design** *(in a code repository)* | A file in the repository's `designs/` that describes how built code works, with a header naming the paths it `covers` and the idea slugs it came from (§10). |
| **Adoption flag** | One disagreement between an idea and the target repository's designs, rules or code, or an overlap with another build. Each flag gets a resolution. |
| **Plan** | The steps of one build against the code as it is that day, ticked off with their commits. It lives in the item's folder. |
| **Experiment** | The write-up of one run, opening with its method. Evidence of its moment, never refreshed. |
| **Value / effort** | The owner's judgement from `accepted` on. Value `high` (quality of the product's core output, a customer outcome, a recurring cost removed), `medium`, `low`. Effort `S` half a day, `M` a few days, `L` a week or two, `XL` more. |
| **Priority** | The owner's rank for the few items that come first, `1` highest, whatever their status. |
| **Note** | An advisory finding of the drift checks (§8): the register and the disk disagree. Settled by changing the register or by asking the owner. |

---

## 4. The lifecycle

```
  idea ──► studying ──► accepted ──► adopting ──► building ──► done
   │           │            │            │           │  ▲
   │           │            │            │           ▼  │
   │           │            │            │         parked          (a paused build keeps its branch)
   │           │            │            │           │
   └───────────┴────────────┴────────────┴───────────┴──────► dropped   (from any open status)
```

`studying` is optional: an idea the owner judges at once goes straight to `accepted`. `parked` also
holds ideas that are worth doing and deliberately waiting without any code.

| status | means | what exists | branch / worktree |
|---|---|---|---|
| `idea` | not yet judged | the description | none |
| `studying` | being studied or designed | experiments, a draft `design.md` in the folder | none |
| `accepted` | the owner judged it worth doing | `value` and `effort` | none |
| `adopting` | being compared against the target repository | a `## Adoption` section with its flags | none |
| `building` | being built: **active** | `branch` (and `worktree`), `plan.md` in the folder; listed on the active page | required |
| `parked` | worth doing, deliberately waiting | a paused build keeps its `branch` and `worktree` | allowed |
| `done` | merged, or decided | `commits`; the design now lives in the repository's `designs/` | branch kept as record, no worktree |
| `dropped` | decided against | a `## Why dropped` section | no worktree |

**Code makes a build.** A study whose experiments run as code on a branch is `building`, not
`studying`. In repositories worked directly on their main branch (documents, decks, the register
itself), an idea whose code is committed there, or sits uncommitted in the main checkout, is
`building` with `branch=main`.

**Adopting** is the one place where ideas are reconciled. Before building, the agent reads what the
target repository holds on its base branch: the designs whose `covers` the idea touches, the rules
files, then the code they cover. Every finding goes into the item's `## Adoption` section, one bullet
each, saying what disagrees and where:

- the idea contradicts a design or a rule (name the file and the heading);
- the code already does it, or does it differently (name the path);
- the idea is moot or obsolete given the current code;
- another item that is `adopting` or `building` touches the same designs (name its slug).

Each bullet ends with its resolution once there is one: the idea changes, the design or rule changes
as part of the build, or the idea is dropped. A disagreement with a rule or a design is the owner's to
settle. When every bullet is resolved, the build starts: a new branch from the base, by default in a
sibling worktree, and the item set to `status=building branch=<branch> worktree=<path>`. The same
comparison runs again before the merge, because the base moved meanwhile.

**Building.** The plan is `items/<slug>/plan.md`: the steps of this build against the code as it is
that day, ticked off with their commits as they land. It is never stored in the code repository. On
the branch, the idea's design is written into the repository's design files that own the code it
touches, harmonized with what they already say; the designs cite the idea by slug and hold no
experiments.

**Closing.** When the branch has merged and the build is finished: `status=done`, the commits on the
base recorded, `worktree` cleared, and the worktree and the merged branch removed with the owner's go.
The branch name stays on the item as the record. The draft `design.md` can go, since the repository's
designs now hold it; the experiments stay, because they justify the choice; the plan stays as the
record of the build. Parts left open become items of their own. A closed item loses its `priority`.

**Two paths for a change.** When the owner asks for a change, the agent asks whether it goes through
the idea process or straight to a branch. Either path can carry a large change and the answer is the
owner's. A branch made straight away still gets its item (status `building`) so that it has an owner.

---

## 5. An item

```
items/
├── <slug>.md                        an item that is only its description
└── <slug>/                          an item that has grown (the tool's `grow`)
    ├── idea.md                      the description, frontmatter and body
    ├── design.md                    the draft design while the idea is studied
    ├── experiments/
    │   ├── <date>-<name>.md         one write-up per run
    │   └── <small scripts>          beside the write-up they produced
    ├── plan.md                      while building, and as the record afterwards
    └── <imported sources>           files moved in, keeping their names and section numbers
```

An imported source keeps its file name unless that name is `plan.md`, which is reserved for the build
plan (`review` reports a `plan.md` in an item that is not a build).

**Frontmatter** (exact schema: Appendix A): `title`, `status`, `priority`, `parent`, `area`, `repo`,
`value`, `effort`, `blocked_by`, `where`, `branch`, `worktree`, `pr`, `commits`, `issues`, `created`,
`updated`.

**The description stands alone.** Its shape:

```
<Summary: two to four sentences saying what changes and why.>

## Context
What exists today and the problem: components and files, what was observed or measured, who asked
and when (dates, issue numbers).

## Proposal          (## Decision once done, ## Why dropped once dropped)
The change, its steps and numbers, the alternatives and why they lost.

## Adoption          (while adopting and building)
- One flag per bullet, with its resolution.

## Open
- What is undecided, unverified or blocking; left out when nothing is.
```

Usually 12 to 35 lines. A long design goes in the folder's `design.md` and the description
summarises it.

**An experiment write-up** opens with its method (the commit, the data, the parts of the method in
force), then the numbers with every column defined, then what it showed. Outputs too large for version
control stay outside the register (a gitignored folder, a path in the home directory) and are cited by
path. Write-ups and imported sources keep the wording of their moment.

**Prose** *(a preference, not a principle)*: plain present-tense sentences; files and symbols in code
formatting with repository-relative paths; other items cited by slug.

---

## 6. The tool

One executable script at the register's root, standard library only, run as `<interpreter> ideas
<command>` from anywhere. Exact contract: Appendix D.

| command | does |
|---|---|
| `ls` | one line per item, sorted (below); filters by status, area, repo, parent, and a regex over slug, title and body; open items only unless asked; a long form adds parent, where, branch, worktree, PR, blockers and the folder's files |
| `show <slug>...` | prints each item's file and lists its folder |
| `areas` | open and closed counts per repo and area |
| `new <slug> ...` | creates an item (status `idea` by default), validated against the whole register; refuses an existing slug |
| `set <slug> <changes> [--body-file F]` | changes fields with `key=value`, `list+=value`, `list-=value`; an empty value clears a field; replaces the body from a file; bumps `updated`; validates |
| `grow <slug>...` | turns `items/<slug>.md` into `items/<slug>/idea.md`, with a history-preserving move when the file is tracked |
| `fmt` | rewrites every item's frontmatter canonically |
| `check` | validates every item (Appendix B); exits non-zero on any problem |
| `index` | regenerates the pages (§7) and deletes index pages no longer generated |
| `active` | the builds by repository and branch as they are on disk, then the drift notes (§8) |
| `review` | advisory: where paths that do not exist, plans left in items that are not builds, and the drift notes |
| `commit -m <msg>` | `fmt`, then `check` (aborting on any problem), then `index`, then stage everything and commit |

**Every write is validated in context.** `new` and `set` load all items, apply the change, validate
the changed item against the whole set (its parent and blockers must exist), and only then save. Long
bodies come from a file, never from a shell argument.

**One sort order everywhere:** ranked open items first by priority, then status in lifecycle order
(`building`, `adopting`, `accepted`, `studying`, `idea`, `parked`, `done`, `dropped`), then value
(high first), then area, then slug.

---

## 7. The generated pages

Each page opens with a line saying it is generated from `items/` and never edited, and links back to
the README. Every title links to its item file by a relative path, so the forge renders a navigable
register. A ranked item shows `P<n>` before its title. Layouts: Appendix E.

- **`README.md`**: one line of counts per status, each linking to its status page; a *Priority* table
  when any item is ranked; an *Active* table (item, repo, branches); an *Adopting* table; then *Lists*:
  by status, by area with each area's open count, and the directions.
- **`ACTIVE.md`**: the builds grouped by repository, the items of one branch together, with branch,
  worktree, PR, area, value and effort; then *Parked with a branch*. A count line on top: *N building
  on M branches · K parked with a branch*.
- **`index/<status>.md`** for every status but `building` (whose page is `ACTIVE.md`): items grouped
  by area.
- **`index/areas/<area>.md`**: one area's items grouped by status, with open and closed counts.
- **`index/directions.md`**: each parent item with the items under it and their statuses.

Bodies never appear on a generated page.

---

## 8. Keeping the register true: drift against the disk

The tool knows each covered repository's checkout path (by default `<src>/<repo>`, with a small
override map) and finds its base branch: the remote's default branch, else the first of `dev`, `main`,
`master` that exists. From version control it reads the local branches, the worktrees and the branch
each holds, each branch's last commit date, commits ahead of and behind the base, commits not yet
pushed to its upstream, and uncommitted files (untracked included) in each checkout.

**`active`** prints, for every (repository, branch) that a build carries: the last commit date, or
*no commits yet* with the day it was made for a branch made for the build and not yet worked on; ahead
and behind the base (unless the branch is the base); unpushed commits, or *no upstream* when the branch
has never been pushed (it then exists on this machine only); every checkout holding the branch with its
uncommitted count; the PRs; then the items on that branch. Then the notes. (Sample: Appendix E.)

**An item's branches are looked up in the checkout of its `repo`.** An item for `all` repositories
therefore holds no branch (validation refuses one): an idea for all repositories that turns into code
names the repository its branch lives in, or splits into one item per repository.

**The notes** (exact wording: Appendix C), given by both `active` and `review`:

- a build's branch does not exist on disk;
- a `building` item's branch has nothing ahead of the base. Version control cannot tell why: the
  branch was merged (the build is done, or goes on elsewhere), or it was just made for the build and
  has no commits yet. The branch's own reflog settles it when it can. Commits, merges or rebases made
  on the branch mean *merged*, and the note says so. A reflog holding only the branch's creation from
  another branch means *not started*: no note, since that is how every build begins, unless the branch
  was made more than 14 days ago. Anything else (no reflog, a branch taken from its namesake on a
  remote, a reset) gets one note naming both readings. A note must never be false;
- a `building` item's branch has had no commit in the last 14 days;
- a worktree holds a build's branch but the item does not name it (with the `worktree+=` to run);
- an item names a worktree that does not exist;
- a branch that no open build claims (shared long-lived branches and the base excepted), with its last
  commit, its distance from the base, and which non-build items name it;
- a worktree that no build claims, with its branch (or detached state) and its uncommitted count;
- a repository's main checkout holds uncommitted files or unpushed commits. This note stays even when
  a `branch=main` build claims that work: it says the work exists on one machine only, until it is
  committed and pushed.

`review` adds, per open item: `where` paths that do not exist, and a `plan.md` in an item that is not a
build.

**The first `review` is the inventory.** Run on repositories before any item exists, it lists every
branch, worktree and dirty or unpushed main checkout as a note. That list is the starting point of
seeding (§13, step 6).

**A note is settled by changing the register or by asking the owner.** The agent never deletes a
branch or a worktree on its own because a note named it: removal happens with the owner's go.

---

## 9. How agents work with it (the session conventions)

The register only stays true if every session follows the same few rules. Install them in two places
(full text: Appendices F and G): the register's own agent-instructions file, and a short section in
each code repository's agent conventions.

1. **Start from the active page**, not from memory and not from the whole register; run `active` to see
   the branches as they are on disk.
2. **Check before proposing:** `ls --all -q <regex>`, closed items included.
3. **Record unasked** the bigger ideas a session discusses and does not finish, with what was said and
   decided, before the session ends. Small ones get no item.
4. **Write the owner's decisions in their words, with the date.** Inference is marked as the agent's.
5. **Keep builds current in the same session:** a branch or worktree made, code committed, a merge:
   update `status`, `branch`, `worktree` and `commits` then.
6. **Ask which path a requested change takes**: the idea process, or straight to a branch.
7. **Commit through the tool**, after checking what else is pending (§11).

---

## 10. The contract with the code repositories: designs

Adoption needs something to compare an idea against. Each code repository keeps a `designs/` folder:

- **One design per subsystem**, split along the code's boundaries. Its header names its `title`, the
  paths it `covers`, and the `ideas` (register slugs) it came from, which hold the evidence.
- **A design describes the code on its branch**, in the present tense, with no experiments, history,
  progress tables, to-do lists or plan steps. Unbuilt work never sits in a design.
- **A change that alters what a design says updates it in the same commit.**
- **Code cites designs by path and heading**, never by section number; an unbuilt direction is cited
  as an idea slug.
- A small script in the repository validates the headers (every `covers` path exists on this branch,
  every idea slug exists in the register when it is checked out beside the repository) and
  regenerates the designs index; it can also list code that no design covers.

`covers` is what lets the adopting agent find, from the paths an idea touches, the designs it must
read. If a repository has no designs yet, ask the owner: adopt this convention, or compare ideas
directly against its docs and code. *(The principle is "a per-subsystem description of built code,
kept current with it"; the folder name and the header format are preferences.)*

---

## 11. Concurrency, safety and formatting

- **Several sessions write at once.** `commit` stages everything in the register's tree, another
  session's edits included. Check the tree's status first, and when files that are not yours are
  pending, say in the commit message that they went in.
- **Generated pages are rewritten whole at every commit**, so a conflict in them is resolved by
  regenerating, never by hand.
- **Canonical frontmatter**: a fixed field order, empty fields omitted, lists in block form, scalars
  quoted only when YAML would misread them (Appendix A), so the forge renders them and `fmt` at commit
  leaves diffs that show only real changes.
- **Slugs are stable.** Renaming breaks citations in other items, commit messages, designs and code.
- **Validation refuses impossible states**: a build without a branch, a branch on an idea that is not
  a build, a branch on an item for all repositories, a worktree on a closed item, a priority on a
  closed item, a dangling parent or blocker.
- **Drift checks never fail because of the world.** A sibling repository that is missing, or a
  version-control query that fails, yields no data and no error.
- **Commit messages** *(a preference)*: `<slug>: what changed`, with the owner's decisions and their
  date; several slugs separated by `;`.

---

## 12. Optional: inbound material and a public roadmap

- **Inbound.** Raw material from outside (a partner's notes, an exported tracker) is kept as received
  under `inbound/<source>/`, then folded into items, which cite it in `where`.
- **A public roadmap and changelog, projected from the register.** A hand-curated `roadmap.md` in the
  register with three sections, *Shipped*, *In progress* and *Next*. Each entry is a heading (under
  *Shipped*: `YYYY-MM · <title>`, newest first, dated by the month it reached production), an
  `items: <slug>, <slug>` line naming the register items it comes from, and one paragraph. `check`
  validates it; a `roadmap` command writes a JSON copy into the website's repository, which renders it
  at build time, and `roadmap --check` only compares. Entries are customer-visible, so each one is the
  owner's or approved by them; only changes a customer would notice without being told are listed;
  *Next* never names the customer who asked; nothing the site already states as available is listed as
  in progress or next.

---

## 13. Seeding a register from scattered sources

A register is only useful once it already holds the ideas. The first pass:

1. **Sweep every source**: agent session transcripts, plan files in the repositories, branches and
   worktrees, agent memory, the issue tracker, TODO notes. Cheap parallel agents each extract candidate
   ideas with their evidence.
2. **Consolidate** the candidates into items, checking each status against version control and the
   plans. Expect heavy duplication: in the source system about 2,400 candidates became about 440 items.
3. **Judge the open tracker issues**: a new item, folded into an existing item (its `issues` field),
   or irrelevant. Close the folded ones only with the owner's agreement.
4. **Write every description so it stands alone**, from the conversations, the plans and the code.
   Then drop any reference back to sessions: the descriptions carry the context.
5. **Import plan files** from the code repositories into their owner items' folders, verbatim, keeping
   their file names (renamed only when the name is `plan.md`) and section numbers, and rewrite every
   citation to point at the new place.
6. **Inventory the work in flight** with the drift checks (§8): every branch and worktree gets an owner
   item, or becomes a question for the owner.

---

## 14. Testing strategy

The tool is small and almost entirely pure: parse, validate, sort, render. Test that exhaustively and
fast. The only impure part is the reading of version control, which is tested against throwaway
repositories, never against the real ones.

### Unit tests (pure, no I/O)

- **Frontmatter round-trip**: writing then reading returns the same fields; writing is idempotent;
  block lists and inline `[a, b]` lists both read; single- and double-quoted scalars both read.
- **Quoting golden cases**: an empty value, a leading `-` `[` `#` `:` `'` `"` and the rest of the
  special set, a `: ` or ` #` inside, a trailing `:`, and the words `yes no true false null on off ~` in
  any case are double-quoted; everything else stays plain; reading inverts writing.
- **Every validation rule of Appendix B**, table-driven: one failing fixture per rule, and one valid
  item per status.
- **`set` operators**: `=`, `=` with an empty value (clears), `+=`, `-=`, and `+=` on a scalar refused.
- **The sort key**, and the **`where` path resolution** (each path form of Appendix A, and the forms
  that are skipped as uncheckable).

### Functional tests (a temporary register)

- `new` and `set` refuse an invalid change and leave the file untouched; `new` refuses an existing slug.
- `index` against a fixture register matches golden pages; a page no longer generated is deleted;
  every relative link resolves to a file.
- `grow` moves the file and keeps its history when tracked.
- `commit` with one invalid item aborts and commits nothing.

### Integration tests (temporary repositories)

- Build throwaway repositories holding: a base branch; a feature branch ahead; a merged branch; a
  branch with a backdated last commit; a worktree on a claimed branch the item does not name; a worktree
  on an unclaimed branch; a detached worktree; uncommitted files in the main checkout; an unpushed
  commit on a branch with an upstream; a branch with no upstream; branches with nothing ahead of the
  base that were merged after commits of their own, made a moment ago, made weeks ago (backdate the
  reflog entry) and never worked on, stripped of their reflog, and taken from their namesake on a
  remote. Assert each note of Appendix C fires exactly once with the right reading (merged, not
  started, or both), the fresh branch gets none, and nothing else does.
- Base detection: the remote's default branch when set, else `dev`, `main`, `master` in that order.

### Build acceptance: drive a real idea through, and iterate

The real proof is a live run. Seed the register (or create a handful of items), then take one real
idea through a real session: `idea`, the owner's `accepted` with value and effort, `adopting` with at
least one real flag and its resolution, a branch and a worktree (`building`, listed on the active page),
commits, the merge, and `done` with its commits and the worktree cleared. At every step, `active` and
`review` must describe the disk exactly: no missed branch, no false note. The step most likely to
produce a false note is the one right after the branch is made and recorded, before its first commit. Then leave a branch unclaimed
and a worktree dirty, and confirm the notes appear. Expect several build, run, fix iterations: the bugs
live in the seams (base detection, worktree listing, path resolution, how the forge renders frontmatter
and relative links).

---

## 15. Lessons learned (worth not re-learning)

1. **An issue tracker is the wrong store for an agent.** A network call for every read and write,
   often behind a permission prompt, bulky responses and no search across issues made it too slow.
   Plain files in version control, read through a local tool, are fast, searchable and reviewable as
   diffs.
2. **One big file does not scale; one file per idea does.** A single ideas document grows past what
   anyone reads.
3. **Keep the register out of the code repository.** An index inside a product repository drifts
   between branches and away from the items. One register outside every checkout looks the same from
   all of them.
4. **Write descriptions, not references.** Linking items to session transcripts, and keeping an
   archive of them, made items depend on conversations nobody would read again. Writing the context
   into the description removed both the archive and the dependency.
5. **Generated indexes get read whole.** A single generated overview grew to about 750 lines, and
   sessions read all of it to find one list. Split the pages, keep them to titles, and give work in
   flight a page of its own.
6. **Statuses rot unless they are tied to evidence.** An inventory found a third of the items marked
   as being built not being built (two had merged a week earlier, four were paused), two items marked
   done whose commits never merged, code on branches no item named, and work that existed only on one
   machine. Defining "active" by what version control holds, giving every branch an owner and having
   the tool compare the register to the disk fixed the class of error, not just its instances.
7. **Planned is not active.** A folder full of research and plans makes an idea feel in progress.
   Counting only code as active keeps the active page short and true.
8. **Recorded decisions drift into things nobody decided.** A plan's table of decisions carried, for
   days, a decision the owner never made, and a paraphrase narrowed what the owner had actually said.
   Record the owner's words with the date, and write everything else as the agent's reading.
9. **Record only the bigger ideas unasked.** Recording every review point and wording makes the
   register noisy. The threshold is a bigger or significant improvement that the session does not
   finish.
10. **Keep the dropped ones.** Without them, a rejected idea returns as new and is argued again from
    the start.
11. **Reconcile late, once, against the code.** Forcing ideas to agree while they are explored spends
    effort on ideas that will never be built. Reconciling at adoption against the repository's designs
    and code, and again before the merge, catches what actually moved.
12. **Plans rot inside code repositories.** A plan describes the code as it was on one day; kept in
    the repository, it outlives its build and contradicts the designs. Keep it in the item's folder as
    the record of the build.
13. **Experiments are evidence of their moment.** Refreshing them rewrites history. Keep them, with
    their method, as the justification of the choice made then.
14. **Concurrent sessions share one tree.** The commit takes everything pending, another session's
    edits included. Check first and say so in the message, rather than discover a half-committed change
    set later.
15. **Strict where it can be, advisory where it must be.** Blocking a commit because a sibling
    repository is in an odd state stalls every session; blocking an invalid item never does harm.
16. **Zero setup or it will not be used.** One file on the standard library runs from any worktree,
    repository or machine. Anything that needs an install step gets bypassed by hand edits.
17. **A fresh branch looks merged.** Version control cannot tell a branch made a minute ago from one
    merged a week ago: both have nothing ahead of the base. A drift note that says "merged" fires at
    the very moment the rules tell the agent to record a new branch, and a false note teaches everyone
    to ignore the notes. Read the branch's own reflog: commits made on it mean merged, its creation
    alone means not started (no news), and when it cannot tell, offer both readings.

---

## 16. A phased way to build it

Each phase is useful on its own.

1. **Items and the core tool**: `new`, `set`, `show`, `ls`, `check`, `fmt`, `commit`, and a README
   index. Write the register's agent-instructions file. There is now one place for ideas.
2. **Seed it** (§13), and install the convention in each code repository: record unasked, check before
   proposing.
3. **The lifecycle in full**: all statuses with their validation, value and effort, `grow` and folders,
   parents and the directions page, priority, the split index pages.
4. **The contract with the code**: `designs/` with `covers` headers in each repository, adoption flags,
   plans in item folders.
5. **Drift against the disk**: `active`, `review`, the active page, and the session rule that keeps
   builds current.
6. **Optional extras**: inbound material, the public roadmap projection.

Verify each phase in a real session, not only in its tests (§14).

---

## 17. Adaptation checklist (map these to your environment)

**Start by reading the environment; do not assume it.** Map each item below to what you find, and
where something is missing or ambiguous, **propose options with a recommendation and let the user
choose** (e.g. *"your repos have no designs folder; I can add the designs convention to the main
repository, or compare ideas against its docs and code directly; which do you want?"*). When no one
can be asked, record the question and your recommendation in a decisions file and proceed with it.

- The **repositories** the register covers, their names for the `repo` field (plus `all`), and each
  one's checkout path when it is not `<src>/<repo>`.
- Each repository's **base branch**, and the **shared long-lived branches** no item owns (e.g. `dev`,
  `main`, `master`, `prod`).
- The repositories **worked directly on their main branch**, where builds carry `branch=main`.
- Where **feature worktrees** go (e.g. a sibling checkout `<src>/<repo>-<feature>`).
- Where the **register** lives (a new repository beside the others), and the ***code forge*** that
  renders it: check that it renders frontmatter and relative links.
- The **owner**, and how their decisions are attributed in items.
- The **agent-instruction files** each repository already has, where the conventions go.
- The **existing sources of ideas** to seed from, and the issue reference format of the tracker.
- Whether the code repositories have **designs** or an equivalent; if not, propose the convention.
- The starting **areas**: a few, drawn from the repositories' subsystems.
- A **version-control identity** on the machine: `commit` and the integration tests commit with it,
  and fail without one.
- Decisions to make: the idle threshold (14 days), the value and effort scales, the commit message
  convention, and whether the public roadmap projection is wanted.

*If you keep §2's invariants and fill in §17, you have rebuilt this register in your own environment,
whatever tools you run. That filled-in artifact is the essence of your ideas register.*

---

# Appendices: the implementable detail

These turn the essence into something an agent can implement almost verbatim. They are lifted from a
working register and kept tool-agnostic. Treat the **schemas and rules** as the interface, the
**instruction texts** as starting text to tune, and the **defaults** as sane starting values.

## Appendix A: Frontmatter schema

The file starts with a `---` line, the fields, a closing `---` line, then the body.

| field | type | rules |
|---|---|---|
| `title` | string | required; the change as a short phrase |
| `status` | enum | required; one of the eight statuses |
| `priority` | positive integer | set only when the owner ranks the item; open items only; cleared (`priority=`) when it closes |
| `parent` | slug | an existing item other than this one, which does not name this item as its own parent |
| `area` | kebab-case word | required; it names a page in `index/areas/` |
| `repo` | enum | required; one of the configured repositories, or `all` (an `all` item holds no `branch` or `worktree`) |
| `value` | `high` · `medium` · `low` | required on `accepted`, `adopting`, `building` |
| `effort` | `S` · `M` · `L` · `XL` | required on `accepted`, `adopting`, `building` |
| `blocked_by` | list of slugs | each an existing item that must land first |
| `where` | list | `<path> [§section] [@ branch]` (below) |
| `branch` | list of bare branch names | `^[A-Za-z0-9._/-]+$`, not starting with `/` and without `..` (so a path given by mistake is refused); required on `building`; forbidden on `idea`, `studying`, `accepted`, `adopting` |
| `worktree` | list of paths | each written starting `~/`; needs a `branch`; forbidden on the statuses that hold no branch, and on `done` and `dropped`. A shell expands an unquoted `~`, so the tool turns an absolute path under the home directory back into its `~/` form before validating |
| `pr` | string | a PR number (rendered `#<n>`) or a URL |
| `commits` | list | short hashes on the base; `<repo>@<hash>` for a commit in another repository |
| `issues` | list | `<repo>#<number>`, matching `^[a-z][a-z0-9-]*#\d+$` |
| `created`, `updated` | ISO date | kept by the tool; `updated` is bumped by every `set` |

**`where` path forms.** `~/...` is a home-directory path; `items/...` is a register path;
`<repo-name>/...` is a path in that repository's checkout; anything else is relative to the item's own
`repo` (unchecked when that is `all`). What follows the path (`§section`, `(note)`) names a part of the
file. Entries containing ` @ ` (a branch), `://` (a URL) or `*` (a glob) are not checked on disk.

**Reading.** Lines are `key: value`. A list field is either inline (`key: [a, b]`) or a block
(`key:` followed by `  - value` lines); a single scalar given for a list field reads as a one-element
list. A value in double quotes is a JSON string; a value in single quotes has `''` as an escaped quote.
A list entry under a non-list key, an unreadable line, or a missing closing `---` is an error.

**Writing (canonical).** Fields in the order of the table above, then any unknown ones sorted (which
`check` then reports); empty fields omitted; lists always in block form. A scalar is written in JSON
double quotes when it is empty, starts with one of `` [ ] { } # & * ! | > ' " % @ ` , ? : - ``,
contains `: ` or ` #`, ends with `:`, or is, in any case, one of `yes no true false null on off ~`;
otherwise it is written plain. The body follows the closing `---`, without leading or trailing blank
lines, ending with one newline.

**Slugs** match `^[a-z0-9]+(-[a-z0-9]+)*$`. An item exists either as `items/<slug>.md` or as
`items/<slug>/idea.md`, never both (loading refuses the register when both exist).

## Appendix B: Validation rules (`check`, and every `new` and `set`)

An item has a problem when:

1. its slug is not kebab-case;
2. it has a field not in the schema;
3. a required field (`title`, `status`, `area`, `repo`, `created`, `updated`) is missing;
4. its `status`, `value`, `effort` or `repo` is not one of the allowed values;
5. it is `accepted`, `adopting` or `building` without both `value` and `effort`;
6. it is `building` without a `branch`;
7. a `branch` entry is not a bare branch name, or starts with `/` or contains `..` (*a worktree path
   goes in worktree*);
8. a `worktree` entry does not start with `~/`;
9. it has a `worktree` but no `branch`;
10. it is `idea`, `studying`, `accepted` or `adopting` and has a `branch` or a `worktree` (*a build is
    building, parked when paused, experiments included; otherwise clear them*);
11. it is `done` or `dropped` and has a `worktree` (*remove the worktree and clear the field*);
12. its `repo` is `all` and it has a `branch` or a `worktree` (*a build names the repository its
    branch lives in, or splits into an item per repository*);
13. it is `adopting` without a `## Adoption` section;
14. it is `dropped` without a `## Why dropped` section;
15. its `priority` is not a positive integer, or it is closed and has one;
16. its `parent` is itself, is not an item, or names this item as its own parent;
17. a `blocked_by` entry is not an item;
18. an `issues` entry is not `<repo>#<number>`;
19. its body is empty.

Deliberately not checked: `commits` on a `done` item, since an idea can be done by a decision with no
code.

`check` prints `<slug>: <problem>` per problem, then `<n> items, <m> problems`, and exits non-zero when
`m > 0`. When the optional roadmap exists, its problems are reported with the same exit rule (§12).

## Appendix C: Drift notes (`active` and `review`)

A *build* is an item that is `building`, or `parked` with a `branch`. For each repository with a
checkout on disk:

| note | when |
|---|---|
| `<slug>: branch <b> does not exist in <checkout>` | a build names a branch the checkout does not have |
| `<slug>: branch <b> is merged into <base> with nothing ahead: done, or does the build go on elsewhere?` | `building`, the branch is not the base, 0 commits ahead, and its reflog holds work done on it (below) |
| `<slug>: branch <b> has had no commits since it was made on <date>` | the same, but the reflog holds only the branch's creation, more than 14 days ago (made more recently: no note) |
| `<slug>: branch <b> has nothing ahead of <base>: merged (done, or does the build go on elsewhere?), or no commits yet?` | the same, and the reflog settles neither |
| `<slug>: branch <b> idle since <date>` | `building`, 1 or more commits ahead, no commit in the last 14 days (the idle threshold) |
| `<slug>: worktree <path> holds branch <b>: worktree+=<path>` | a worktree (not the main checkout) holds a build's branch that the item does not list |
| `<slug>: worktree <path> does not exist` | a build names a worktree path that is not on disk |
| `<repo>: branch <b> (last <date>, <n> ahead of <base>) is claimed by no open item[; <slug> is <status>]` | a local branch that is not shared, not the base, and not named by any build; items naming it that are not builds are listed |
| `<repo>: worktree <path> [<branch or detached HEAD>, <n> uncommitted] is claimed by no open item` | a worktree that no build names and whose branch no build carries |
| `<repo>: the main checkout <path> on <branch> holds <n> uncommitted files and <m> unpushed commits` | either count is non-zero (only the non-zero part is said); it stays while a `branch=main` build claims that work |

Branches are matched in the checkout of the item's `repo` (an `all` item holds none, Appendix B).

**Reading a branch's reflog** (`reflog show --date=unix --format=%gd|%gs refs/heads/b`; the
selector `%gd` carries the entry's time as `b@{<epoch>}`): the branch was *worked* when any entry's
subject starts with `commit`, `merge`, `rebase`, `cherry-pick`, `pull`, `am:` or `revert`. It is
*fresh*, made on the date of its one entry, when that one entry is `branch: Created from <source>` and
the source is neither the branch's own name nor ends in `/<branch>` (a branch taken from its namesake
on a remote may carry someone else's merged work). Anything else settles nothing. Reflogs are local and
expire, so a missing one is normal.

`review` adds, for open items only: `<slug>: where '<entry>' does not exist`, and `<slug>: plan.md
present while <status>` when the item is not a build. It ends with `<n> notes`; it never exits
non-zero.

**The version-control queries** (git shown as the example): the base is the short name of
`refs/remotes/origin/HEAD`, else the first of `dev`, `main`, `master` that `rev-parse --verify`
finds; branches from `for-each-ref refs/heads`; worktrees from `worktree list --porcelain`, skipping
the first entry (the main checkout); last commit from `log -1 --format=%cs`; ahead, behind and unpushed
from `rev-list --count base..b`, `b..base` and `b@{upstream}..b`, where `b` is the **short** branch name
(`refs/heads/b@{upstream}` does not resolve, and a silent zero hides unpushed work); *no upstream* when
`b@{upstream}` does not resolve; uncommitted from the line count of `status --porcelain` (an untracked
directory counts once; counting files with `--untracked-files=all` is as good). A failing query yields
empty output, never an error.

## Appendix D: Command contract

```
ideas ls [-s S1,S2] [-a AREA] [-r REPO] [-p PARENT] [-q REGEX] [--all] [-l]
ideas areas
ideas show <slug>...
ideas new <slug> --title T --area A --repo R [--status S] [--parent P] [--value V] [--effort E]
          [--priority N] [--where W]... [--branch B]... [--worktree W]... (--body TEXT | --body-file F)
ideas set <slug> [key=value | list+=value | list-=value]... [--body-file F]
ideas grow <slug>...
ideas fmt
ideas check
ideas index
ideas active
ideas review
ideas commit -m MESSAGE
ideas roadmap [--out PATH] [--check]          (optional, §12)
```

- **`ls`**: default statuses are the open ones; `--all` adds `done` and `dropped`; `-s` takes an
  explicit list; `-p` lists the parent and the items under it, and combines with the status filter
  like every other filter; `-q` is a case-insensitive regex over slug, title and body. One line per
  item:
  `<slug, padded to 44> <status, 8> <area, 13> <repo, 17> <value initial or -><effort or -, 2> [P<n> ]<title>`.
  `-l` adds an indented line for each of `parent`, `where`, `branch`, `worktree`, `pr`, `blocked_by`
  that is set, and `folder:` with the folder's files.
- **`show`**: prints the file as it is, then `Folder:` and the folder's files relative to the register.
- **`areas`**: a table of repo, area, open count, closed count.
- **`new`** and **`set`** print the item's long `ls` line on success, and on failure print
  `<slug>: <problem>; <problem>` and change nothing. Each `set` change matches
  `^([a-z_]+)(=|\+=|-=)(.*)$` (so `branch-=x` is the key `branch` with `-=`); `+=` or `-=` on a
  non-list field is an error.
- **`active`**: the layout is in Appendix E.
- **`grow`** prints `<slug>: items/<slug>/idea.md`, or `<slug>: already a folder`.
- **`index`** prints which pages it wrote and the item count.
- **`commit`** stages all changes in the register (`add -A`) and commits with the message.

## Appendix E: Generated page layouts

`README.md`:

```
# Ideas register

Generated by `ideas index` from `items/`; never edit it. How the register works: <instructions file>.
What is being built now: [ACTIVE.md](ACTIVE.md).

[3 building](ACTIVE.md) · [1 adopting](index/adopting.md) · ... · 0 parked · [40 done](index/done.md) · ...

## Priority
| # | item | status | area | repo | value | effort |

## Active
| item | repo | branch |

## Adopting                       (only when any item is adopting)
| item | area | repo | value | effort |

## Lists
- By status: [adopting](index/adopting.md) 1 · [accepted](index/accepted.md) 4 · ...
- By area, with the open items of each: [api](index/areas/api.md) 7 · ...
- [Directions](index/directions.md): <n> items with the alternatives studied under them
```

The *By status* line lists every status with items except `building`, which the *Active* section and
`ACTIVE.md` cover; `<n>` in the directions line is the number of parent items.

The output of `active` (plain text, one block per repository and branch that a build carries, then the
notes):

```
webapp · feature/rate-limit  last 2026-11-28 · 2 ahead, 6 behind main · no upstream · ~/src/webapp-rate-limit (1 uncommitted) · PR #12
  rate-limit-login                             building P2 Rate-limit the login endpoint
webapp · notes-zip-export  no commits yet, made 2026-12-01 · 0 ahead, 0 behind main · no upstream · ~/src/webapp-notes-zip-export
  notes-zip-export                             building Export all notes as a zip of markdown files
site · main  last 2026-12-01 · 1 unpushed · ~/src/site (1 uncommitted)
  site-pricing-section                         building Add a pricing section to the front page

Notes:
  webapp: branch old-cleanup (last 2026-11-02, 0 ahead of main) is claimed by no open item
  site: the main checkout ~/src/site on main holds 1 uncommitted files and 1 unpushed commits
```

`ACTIVE.md`:

```
# Active ideas

Generated ...; never edit it. <one paragraph: what active means, where the rest is, that `ideas
active` shows the branches as they are on disk>

<n> building on <m> branches · <k> parked with a branch

## <repo>                         (one section per repository with builds, in configured order)
| item | branch | worktree | PR | area | value |

## Parked with a branch
| item | repo | branch | worktree | PR | area | value |
```

Within a section, the items of one branch sit together, branches ordered by their best-sorted item.
`index/<status>.md` has one `## <area>` table (item, repo, value, effort) per area;
`index/areas/<area>.md` has one `## <Status>` table per status; `index/directions.md` is a nested list,
`- [parent title](<item path>) (status)` with `  - [child title](<item path>) (status)` under it.

## Appendix F: The register's agent-instructions file (starting text)

Install as the register's instructions file (e.g. `CLAUDE.md` or `AGENTS.md`). Replace the angle
brackets.

```markdown
# <register name>

The ideas register for <repos>, and their study ground: every bigger or significant improvement
discussed (product, code, infrastructure, docs, the working conventions; a small one needs no item),
its status, a description that stands on its own and, once it grows, its study, its draft design, its
experiments and the plan of its build. Read and written through `<interpreter> ideas`. `ideas index`
generates the pages for the forge, titles only and never bodies, and none of them is edited by hand:
`README.md`, `ACTIVE.md` and `index/`. Read `ACTIVE.md` and the one page a question needs, not all of
them; `ideas ls -q` searches the bodies. How an idea becomes code in a repository: <designs rule file>.

## An idea is only an idea

An item may contradict another, be obsolete, moot or unjustified, and that is fine: the register is
where directions are explored, not where they are reconciled. Reconciling happens once, when an idea
is adopted into a repository. Alternatives studied side by side sit under one parent item (`parent:`).

## Active ideas

An idea is active while it is being built: a branch, a worktree, commits, uncommitted code in a
checkout or an open PR carry its code, experiments included. An active idea has status `building` and
is listed in `ACTIVE.md`. An idea that is only researched, studied or planned is not active.

- Every branch has an owner. A branch or worktree made for an idea goes on its item when it is made:
  `ideas set <slug> status=building branch=<branch> worktree=<path>`. A build paused with its branch
  kept is `parked`. `idea`, `studying`, `accepted` and `adopting` hold no branch.
- Work on a main branch counts too. In the repositories worked on `main` (<list>), an idea whose code
  is committed there, or sits uncommitted in a checkout, is `building` with `branch=main`.
- Closing. When the branch has merged and the build is finished: `status=done`, the commits on the
  base, `worktree=` cleared, and the worktree and the merged branch removed with <owner>'s go.
- Keeping track. A session starts from `ACTIVE.md`. `ideas active` shows each branch as it is on disk
  and the notes; a note is settled by changing the register or by asking <owner>.

## The way an idea becomes code

<the status table of §4>

Adopting: <the paragraph and four bullets of §4>. Building: <the plan and designs paragraph>.
Done: <the closing paragraph>.

## An item

<the folder layout and description shape of §5; the frontmatter table of Appendix A>

## Rules

- When a session discusses an idea, write or update its item then, with what was said and decided,
  so nothing has to be recovered from the conversation later.
- A session that creates a branch or a worktree, commits an item's code or merges it updates the
  item's status, branch, worktree and commits in the same session, so `ACTIVE.md` stays true.
- Done and dropped items stay. `ls` hides them unless `--all` or `-s`.
- Slugs are stable kebab-case.
- Commit with `ideas commit -m`. It commits every pending change in the tree, another session's
  included: run the status first, and when files that are not yours are pending, say so in the message.
```

## Appendix G: The section for each code repository (starting text)

Add to each covered repository's agent conventions:

```markdown
## The ideas register

- The bigger improvement ideas live in the register, <path>: one item per idea with a description
  that stands alone, read and written through `<interpreter> <path>/ideas`. It covers this repository
  and its siblings and sits outside every worktree, so all branches see one register.
- Record the bigger ideas unasked. When a session discusses a bigger or significant improvement it
  does not finish (proposed, deferred, paused, or rejected for a reason), add or update its item before
  the session ends, with what was said and decided. A small one (a review point, a wording, a question
  settled in the session) needs no item. Work that lands marks its item `done` with the commits in the
  same session.
- A decision recorded as <owner>'s is what they said: their words, quoted or closely paraphrased, with
  the date. What follows from them or fills a gap is written as the agent's reading or proposal.
- Check before proposing: `ideas ls --all -q <regex>`, so a dropped idea comes back with its reason.
- Work in flight is resumed from the register, not from memory: `ACTIVE.md`, and `ideas active` for
  the branches as they are on disk.
- When <owner> asks for a change, ask whether it goes through the idea process or straight to a
  branch.
```

And the designs rule file for each code repository:

```markdown
# Ideas, designs and plans

- Three homes. The ideas register holds every idea with its study, its draft design, its experiments
  and the plan of its build. `designs/` holds how the code on its branch is built and why. `docs/`
  holds working material only.
- The way in: idea, studying, accepted (<owner>'s call), adopting, building, done. Adopting compares
  the idea against the base branch's designs, rules and code; every discrepancy, and every overlap with
  another idea being built, is a flag in the idea's `## Adoption`, and <owner> settles the
  disagreements. Before the merge the comparison runs again.
- A design describes the code on its branch, in the present tense, with no experiments, history,
  progress tables, to-do lists or plan steps. One design per subsystem, split along the code's
  boundaries; its header names the code it `covers` and the `ideas` it came from. A change that alters
  what a design says updates it in the same commit.
- Code cites designs by path and heading, never by section number; an unbuilt direction is cited as
  an idea slug.
- A plan is transient: the steps of one build against the code as it is that day. It lives in the
  idea's folder in the register, never in this repository.
- Experiments are evidence of their moment and are not refreshed afterwards.
```

## Appendix H: Reference defaults

| setting | default |
|---|---|
| statuses, in sort and page order | `building`, `adopting`, `accepted`, `studying`, `idea`, `parked`, `done`, `dropped` |
| open statuses (listed by default) | all but `done` and `dropped` |
| statuses requiring value and effort | `accepted`, `adopting`, `building` |
| statuses that hold no branch | `idea`, `studying`, `accepted`, `adopting` |
| value scale | `high`, `medium`, `low` |
| effort scale | `S` half a day, `M` a few days, `L` a week or two, `XL` more |
| idle threshold for a building branch | 14 days |
| base branch candidates | the remote's default branch, else `dev`, `main`, `master` |
| shared branches no item owns | `dev`, `main`, `master`, `prod` |
| checkout path of a repository | `<src>/<repo>`, with an override map |
| feature worktree path | a sibling checkout, `<src>/<repo>-<feature>` |
| description length | usually 12 to 35 lines |
| tool dependencies | the standard library only |

## Appendix I: A worked example item

An invented idea, shown at `adopting`:

```markdown
---
title: Send password-reset emails through the job queue
status: adopting
area: auth
repo: webapp
value: medium
effort: S
where:
  - webapp/designs/auth.md §Password reset
created: 2026-03-02
updated: 2026-03-09
---
The password-reset endpoint sends its email inside the request, so a slow mail relay holds the
request open and a relay outage turns into failed resets. Sending through the existing job queue
returns at once and retries the email.

## Context

`app/auth/reset.py` calls the mail client synchronously. On 2026-03-01 the relay's latency rose for an
hour; reset requests in that hour took up to 30 s and 12% timed out (the access log of that day). The
owner asked on 2026-03-02 for resets not to depend on the relay being up.

## Proposal

Enqueue a `send_reset_email` job with the token's id, not the token; the worker renders and sends it,
retrying three times with backoff. The endpoint answers 202 whether or not the address exists, as it
does today. Rejected: sending in a background thread of the web process, which loses the email on a
restart.

## Adoption

- `designs/auth.md` §Password reset says the email is sent before the response: the design changes as
  part of the build (the owner, 2026-03-09).
- `app/jobs/mail.py` already has a retrying mail job for invitations: reuse it, the idea changes.

## Open

- How long a queued reset email stays worth sending once the token is near expiry.
```

At `building` it gains `branch: [reset-email-queue]`, `worktree: [~/src/webapp-reset-email-queue]` and
a `plan.md` in its folder; at `done`, `commits`, an empty `worktree`, and `## Proposal` becomes
`## Decision`.
