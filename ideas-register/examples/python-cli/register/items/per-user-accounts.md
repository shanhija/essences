---
title: Per-user accounts instead of the shared password
status: dropped
area: auth
repo: webapp
where:
  - webapp/TODO.md
created: 2026-12-01
updated: 2026-12-01
---
Replace the single shared password with per-user accounts. Discussed and set aside: the service has one
user.

## Context

`app/server.py` checks every login against one shared password. The repository's TODO list
(`webapp/TODO.md`) holds the question "per-user accounts instead of the shared password? discussed,
decided against for now: one user".

## Proposal

Accounts with their own passwords, notes owned by an account, and a session token.

## Why dropped

Recorded in `webapp/TODO.md` as "decided against for now: one user" (the line predates this register; the
speaker and date are not recorded there). With one user, accounts add storage, sessions and a migration
for no benefit. It returns as a new item if a second user appears; check this item first.
