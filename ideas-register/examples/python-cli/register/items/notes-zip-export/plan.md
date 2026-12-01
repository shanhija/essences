# Plan: notes-zip-export

Against `webapp` `main` as of 2026-12-01. Branch `notes-zip-export`, worktree `~/src/webapp-notes-zip-export`.

- [x] `app/export.py`: `notes_to_zip(notes) -> bytes`, one `<id>.md` per note, with a test in `tests/`.
- [x] `app/server.py`: `GET /export` answers `application/zip`.
- [x] `designs/notes-service.md`: four endpoints, the `/export` paragraph; the idea slug in `ideas:`.
