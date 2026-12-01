---
title: Move the notes from the JSON file to SQLite
status: idea
area: storage
repo: webapp
where:
  - webapp/TODO.md
  - webapp/docs/architecture.md
created: 2026-12-01
updated: 2026-12-01
---
Move the notes from one JSON file to SQLite. The file is read and rewritten whole on every request, and two
requests at once can lose a note.

## Context

`app/store.py` keeps every note in one JSON file that is read and rewritten whole on each request
(`docs/architecture.md`). The repository's TODO list (`webapp/TODO.md`) names the failure: two
requests at once lose a note. No code exists for the change.

## Proposal

Replace the JSON file with a SQLite database through the standard `sqlite3` module, behind the same `Store`
interface (`add`, `load`), so `app/server.py` does not change. A one-time import reads the existing JSON
file. Rejected so far: a file lock around the JSON file, which fixes the lost note but not the
rewrite-whole cost.

## Open

- Not yet judged by the owner.
- Interaction with `notes-fulltext-search`, which would be simpler on SQLite.
