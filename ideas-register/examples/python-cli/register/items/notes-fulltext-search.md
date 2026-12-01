---
title: Full-text search over notes
status: building
area: search
repo: webapp
value: medium
effort: M
where:
  - webapp/TODO.md
branch:
  - search-index
created: 2026-12-01
updated: 2026-12-01
---
Searching the notes by a word is not possible today. A first attempt, a naive substring match over every note,
sits on the branch `search-index` and has not moved since 2026-11-01.

## Context

`app/store.py` keeps every note in one JSON file, so the only way to find a note is to fetch all of them.
The branch `search-index` adds `app/search.py` with `search(notes, word)`, a substring test on each note's
text. It is one commit ahead of `main`, last touched 2026-11-01, with no worktree. The TODO list of the
repository (`webapp/TODO.md`) says: "tried it on branch search-index, stalled, not sure the approach
works".

## Proposal

Undecided. The branch is the first experiment. The question to answer before more code is whether a
substring scan is enough for the expected number of notes, or whether an index is needed (which would also
interact with `notes-sqlite-store`).

## Open

- Whether to continue, park or drop the branch: the owner's call. The register carries it as `building`
  because code exists for it, so `ideas active` keeps asking until it is settled.
- Expected number of notes, which decides whether an index is worth it.
