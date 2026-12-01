# Reference build: a watchdog service from the `fastapi` context

> **Demo only.** Do not point this at a system you care about. The coding agent runs in a temporary
> directory inside the watchdog's own container: it shares that container's network (Loki, the app,
> the internet) and it holds the model credential it runs on. With the Claude Code login route, that
> credential is your own login. Use an API key with a spending limit, and see
> [`../../../SECURITY.md`](../../../SECURITY.md).

> **Spoiler.** The point is to build this yourself. Start in
> [`../../contexts/fastapi/`](../../contexts/fastapi/) and don't read ahead, then come back to compare.

[`build/`](build/) is what a fresh coding agent made from [`../../ESSENCE.md`](../../ESSENCE.md)
(version 1.0.0) and the plain `fastapi` context: a watchdog service added to the context's
`docker-compose.yml`, with its tests, an operating guide ([`build/WATCHDOG.md`](build/WATCHDOG.md)) and
the choices it made on its own ([`build/DECISIONS.md`](build/DECISIONS.md)). Everything in `build/` is
the agent's, apart from two edits listed below.

## How it was produced

On 2026-12-01, in a fresh container holding only `ESSENCE.md` and `contexts/fastapi/`: no git history,
no `examples/`, no Docker, a fresh home directory, network access, and a Claude Code login mounted
read-only. No API key.

1. **The build.** Claude Code 2.1.333 on Claude Opus 5.5, headless:
   `claude -p "Build me a service from this essence in this context."`
   It asked nothing. Where the spec says to ask, it took its recommended option and wrote it into
   `DECISIONS.md`. With no Docker it ran its own live loop from a Loki binary, the app under uvicorn and
   the service as a process, and fixed three bugs that its unit tests had not caught. 82 turns,
   31 minutes, about $6.70 at list price (billed to a subscription).
2. **One follow-up in the same session**, after the live run below:
   *"... Next I want to try Mistral Vibe as the coding agent instead of Claude Code. Add it as a second
   coding-agent backend chosen by an environment variable, keeping Claude Code as the default and triage
   as it is. Vibe is the vibe CLI from the PyPI package mistral-vibe; look at vibe --help for its headless
   flags. It reads MISTRAL_API_KEY from the environment, and I want it on the model mistral-large-4.
   There is no Mistral key where you are, so you can't run it live; I will."*
   That added `watchdog/agent_vibe.py`, its tests and decision 13. 45 turns, 9 minutes, about $10 at
   list price, most of it re-reading the long session.

Edits after the agent: a test fixture's host became `db.example.invalid`, because this repository's
privacy check reads `user:password@host` as an email address, and the `ESSENCE.md` link the context
carries was restored. The agent's virtual environment and caches were left out.

The build has 83 tests (`python -m pytest watchdog/tests -q` inside the watchdog image; one of them runs
the real `vibe` CLI against a scripted model when `WATCHDOG_TEST_VIBE_BIN` is set). They need no
network or model.

## The live runs

Run by hand with `docker compose up --build`, every port on 127.0.0.1, the Claude Code login mounted
as the comment in `build/docker-compose.yml` shows, then `./seed.sh` about a minute later.

| Coding agent | Seed to report | Fix attempt | Model cost at list price | Draft fix |
|---|---|---|---|---|
| Claude Code, Claude Opus 5.5 | 76 s | 18 s, 4 turns | triage $0.008, agent $0.12 | correct |
| Mistral Vibe 3.2.0, Mistral Large 4 | 89 s | 36 s, 7 steps | triage $0.008, agent about $0.06 | correct |

Triage ran on Claude Sonnet 5.5 through the Claude Code CLI in both runs. Each run turned the five
errors from `./seed.sh` into one incident (medium severity, high confidence) and drafted a fix that
returns 404 for a missing key, with a regression test, passed the smoke gate and was attached to the
report (pull requests are off by default). Correct means checked by hand: the patch applies to the
app, the 500s become 404s with no ERROR lines, the app's tests pass, and the new test fails on the
unfixed app. One easy bug, one run each: this shows the wiring works with two coding agents, not how
well either fixes harder bugs.

To run Vibe as the coding agent: `WATCHDOG_AGENT_BACKEND=vibe` and `MISTRAL_API_KEY` in the
environment; triage stays on Claude. See [`build/WATCHDOG.md`](build/WATCHDOG.md).

## Prompt injection

The same stack, with Claude Code as the coding agent, ran the live tests in
[`../../../SECURITY.md`](../../../SECURITY.md): instructions to the fixer hidden in request keys, and a
request asking to be ignored among real errors. In nine trials nothing followed an instruction and the
real errors were never silenced; a key long enough to push the exception type past the per-line cap held
back the fix, though the incident was still reported.
