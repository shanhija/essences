---
title: Export all notes as a zip of markdown files
status: done
area: api
repo: webapp
value: medium
effort: S
where:
  - webapp/TODO.md
branch:
  - notes-zip-export
commits:
  - 4377b48
  - 0afa92e
  - 11949b7
  - 2d307ad
created: 2026-12-01
updated: 2026-12-01
---
Let a user download all their notes as one zip file of markdown files, one file per note. It gives a way out
of the service and a backup without touching the storage file.

## Context

The repository's TODO list (`webapp/TODO.md`) lists "export all notes as a zip of markdown files". Today
the only way to read notes is `GET /notes`, which returns the whole store as JSON (`app/server.py`,
`app/store.py`). Nothing exists for the export.

## Decision

A `GET /export` endpoint that builds the archive in memory with `zipfile` and returns it as
`application/zip`; each note becomes `<id>.md` holding its text. The conversion lives in its own module
`app/export.py` so it can be tested without a server.

Built as proposed: `app/export.py` converts, `GET /export` in `app/server.py` serves it, and
`designs/notes-service.md` lists four endpoints. Merged into `main` of `webapp` on 2026-12-01.


## Adoption

Compared on 2026-12-01 against `webapp` `main`: `designs/notes-service.md`, `rules/designs.md` and the code
the design covers. These are the agent's findings; the resolutions marked Robin are judgements recorded
on Robin's behalf for the test run.

- `designs/notes-service.md` §Endpoints says the service serves three endpoints and answers 404 for any
  other path: the design changes as part of the build to four endpoints (Robin, 2026-12-01).
- `app/store.py` `Store.load()` already returns every note as a mapping: the export reuses it and adds no
  storage code, so the proposal's own module only converts (the idea changes: no new store method).
- `rate-limit-login` is `building` and touches the same design (`designs/notes-service.md` §Login, and the
  `do_POST` branch of `app/server.py`): the two builds edit different headings and different branches of
  `do_POST`; whichever merges second rebases and re-reads the design (Robin, 2026-12-01).

## Open

- Whether the export needs the login once sessions exist.
