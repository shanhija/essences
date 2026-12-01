---
title: Rate-limit the login endpoint
status: building
area: auth
repo: webapp
value: high
effort: S
where:
  - webapp/TODO.md
branch:
  - feature/rate-limit
worktree:
  - ~/src/webapp-rate-limit
created: 2026-12-01
updated: 2026-12-01
---
The `/login` endpoint of the notes service accepts unlimited password attempts. A sliding-window limiter
(5 attempts per 60 seconds per client address) is written and sits on its own branch, but it is not wired
into the endpoint yet.

## Context

`app/server.py` checks the shared password in `do_POST` for `/login` with no throttling. The TODO list of
the repository (`webapp/TODO.md`) records that someone is hammering `/login`. The branch
`feature/rate-limit` holds `app/ratelimit.py` (`allow(ip)`, a sliding window kept in process memory) and a
note in it that it is "wired into /login next". The checkout of the branch is the worktree
`~/src/webapp-rate-limit`. As of 2026-12-01 the branch is 2 commits ahead of `main` and nothing is
uncommitted in the worktree.

## Proposal

Call `allow(client_address)` at the top of the `/login` branch of `do_POST` and answer 429 when it returns
false. The limiter state stays in memory: a restart resets it, which is acceptable for one process and one
shared password. Tests go in `tests/`.

## Open

- Whether the limit (5 per 60 seconds) is right; it was chosen when the limiter was written.
- Whether a failed login only, or every login attempt, should count.
