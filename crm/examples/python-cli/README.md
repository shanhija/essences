# crm: a reference build of the CLI core

This is the `crm` command-line tool of [the essence of an agent-kept CRM](../../ESSENCE.md),
built by a coding agent from the essence and the build brief in [`../../context/`](../../context/)
alone, without access to the system the essence was distilled from. It covers build steps A to G
of §4: the record format, the check, the operations, the command contract of Appendix E, the
pre-commit hook and the rollup, the computed views, and history from git. Python 3.9 or later,
standard library only, so the hook and CI run on a bare Python.

Where the essence left a choice open, was ambiguous or contradicted itself, what was chosen is
in [`DECISIONS.md`](DECISIONS.md).

## Run it

From the root of a records repository (records under `companies/<slug>/company.md`):

```bash
env PYTHONPATH=/abs/path/to/examples/python-cli python3 -m crm due
```

`CRM_TODAY=YYYY-MM-DD` replaces the clock, `CRM_OWNER` is the owner of a new deal, and
`CRM_ROOT` names the repository when it is not found from the working directory (the nearest
folder upwards that holds `companies/`). The commands:

```
crm ls [--all | --prospects | --closed | --stage S ...] [--q TEXT] [--json]
crm show <slug> [--full] [--json]
crm due [--days N] [--json]
crm find <text> [--json]
crm history <slug> [--json]
crm feedback [--json]                          the FEEDBACK markers by theme (an addition)
crm new <slug> --company NAME --source TEXT [--stage S] [--owner O] [--industry I] [--value V] [key=value ...]
crm set <slug> key=value ...
crm person <slug> NAME [key=value ...] [--rm]
crm log <slug> TITLE [--body TEXT] [--date D] [--next ACTION] [--due D] [--stage S]
crm sent <slug> <n | start of label or text> [--date D] [--title T] [--to NAME] [--next ACTION] [--due D]
crm accepted <slug> NAME [--date D]
crm lost <slug> <reason> WHY [--date D]
crm check [<slug> ...] [--staged]
crm fmt [<slug> ...]
crm gen [--check] [--staged]
```

A refused change exits 1 with the reason and leaves every file byte for byte as it was; a usage
error exits 2. The tool never commits.

## The commit hook and CI

[`hooks/pre-commit`](hooks/pre-commit) checks the records as staged (from the index), regenerates
`pipeline.md` from them and stages that file and nothing else. Enable it in a records
repository:

```bash
git config core.hooksPath /abs/path/to/examples/python-cli/hooks
```

CI is three commands on the pushed tree: `crm check`, `crm gen --check`, and the tests below.
No workflow file is included, since the CI system is the deployment's choice.

## Prove it

```bash
cd ../../context
python3 acceptance.py env PYTHONPATH=/abs/path/to/examples/python-cli python3 -m crm
```

It ends with `ACCEPTED`. [`ACCEPTANCE`](ACCEPTANCE) holds the same command with `{here}` for
this folder's absolute path.

The build's own tests (the unit and functional tests of §14 that apply to the CLI) run in a few
seconds, touch no network and need only git:

```bash
python3 -m unittest discover -s tests
```

## Layout

```
crm/schema.py    the reference schema of Appendix B and the texts the operations write
crm/clock.py     the injectable clock, the date forms (YYYY-MM-DD, today, +N), month arithmetic
crm/model.py     parse, render, and the body's structure: fences, sections, notes, drafts
crm/check.py     the rules of Appendix C and the canonical-form check
crm/ops.py       the operations of Appendix D, save (check, then atomic write) and commit
crm/views.py     due buckets, pending invitations, TODO and FEEDBACK markers, the rollup, search
crm/history.py   history by meaning from git, following renames; last activity; stage moves
crm/store.py     the repository: records on disk and in the index, atomic writes, git
crm/cli.py       the commands and their JSON shapes
```

## What it leaves out

The later phases of §16, which the essence says are proved by a week of use rather than a test:
the web UI (`crm serve` only says so), with its batch committer, live refresh and stale-form
digests; the morning briefing and its judgement model; the agent panel and its fence; remote
access with passkeys. The pieces they need from the core are here: the operations, `commit`
(paths) for the batch committer, the views, `last_activity` and `stage_moves` for the weekly
review.
