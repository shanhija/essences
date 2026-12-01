# Watchdog Essence

**A spec that a coding agent turns into a log watchdog. The watchdog drafts small, tested fixes as
pull requests, and a person merges them.**

This folder demonstrates an **essence**: a technology-agnostic spec of a whole system, written so you
can hand it to a coding agent and have it rebuild the system in your own environment. The spec is
[`ESSENCE.md`](ESSENCE.md), version 1.0.0 ([changes](CHANGELOG.md)).

<p align="center">
  <img src="claude.gif" alt="Claude Code reads ESSENCE.md, writes the watchdog for the Python context, and runs the demo" width="820">
</p>

<p align="center"><em>Claude Code, in a fresh container with no earlier build anywhere on disk, reads
<code>ESSENCE.md</code>, writes the Python context's watchdog, and runs the demo.</em></p>

## What is real here, and what is a stand-in

- **The two stdlib contexts** ([`python/`](contexts/python/), [`typescript/`](contexts/typescript/))
  check the wiring. The app, its bug, its tests and the git work are real. The log store, the triage
  model, the coding agent, the code host and the notifier are small stand-ins, so the demo needs no API
  key and runs in about a second. Triage is a string match and the fix is looked up, so a passing demo
  says your pipeline is wired the way the spec asks; it does not say a model found or fixed anything.
- **The [`fastapi/`](contexts/fastapi/) context** has no stand-ins: a FastAPI app logging to Loki,
  and a model for triage and fixes. One fresh agent's build of it is in
  [`examples/fastapi-watchdog/`](examples/fastapi-watchdog/), marked demo only.
- **Building from the spec has been shown with Claude Code only.** Claude Code and Mistral Vibe have
  both run as the watchdog's coding agent ([`examples/fastapi-watchdog/`](examples/fastapi-watchdog/)).
  Triage has only run on Claude.

## The demo

<p align="center">
  <img src="demo_python.gif" alt="The demo in the Python context" width="760"><br>
  <em>The Python context.</em>
</p>

<p align="center">
  <img src="demo_typescript.gif" alt="The demo in the TypeScript context" width="760"><br>
  <em>The same spec, built in TypeScript.</em>
</p>

Each stdlib context ships a small data-ingest job with a bug, its tests, and the stand-ins, but no
watchdog. `demo` runs the whole loop against the watchdog you built:

1. **Before.** The job logs a `KeyError` for each of two records that have no price, among some noise
   lines.
2. **The watchdog.** It must open exactly one PR, for the real bug; none for the noise, and none for a
   fix that fails the app's tests. It must send one report per incident and leave the working tree
   untouched.
3. **Merge, then after.** The `KeyError` must be gone, each record without a price must be named in the
   log at WARN or ERROR (no fix can price them), the app's tests must pass, and a second watchdog pass
   must open no PR and no medium or high incident.

It prints `LOOP CLOSED` when all of that holds.

## Try it

`cd` into a context and tell your coding agent:

> **"Build me a service from this essence in this context."**

| Context | Stack | Build target | Check it |
|---|---|---|---|
| [`contexts/python/`](contexts/python/) | Python 3.9+, standard library only | `watchdog.py` | `python3 demo.py` |
| [`contexts/typescript/`](contexts/typescript/) | Node 22.18+, no install (22.6+ with `--experimental-strip-types`) | `watchdog.ts` | `node demo.ts` |
| [`contexts/fastapi/`](contexts/fastapi/) | Python, FastAPI, Loki in Docker Compose, model access | a watchdog service in `docker-compose.yml` | drive a real error through it end to end |

What to expect:

- **The stdlib build is small on purpose.** Each stdlib context's `AGENTS.md` scopes the build to a
  one-pass wiring exercise of a few hundred lines. Delete it and the same spec gives a much larger build:
  in two runs, 635 and 870 lines, with a datastore, budgets and restart safety.
- **The agent may ask before it builds.** The spec tells it to map each role to what your environment
  has and to ask, with suggestions, where something is missing. Answer, or tell it to go with its
  recommendations.
- **A real build costs real money.** On 2026-12-01 a fresh agent given the fastapi context wrote about
  3,300 lines plus 1,100 lines of tests in 31 minutes, for about $6.70 at list price on Claude Opus 5.5,
  its own live test calls included, and its compose stack worked on the first run.

## Security

The watchdog reads your logs, so anyone who can make your service log a line can put text into its
prompts. The spec treats every log line as hostile data ([§2.8](ESSENCE.md)): delimited and
neutralized in every prompt, and redacted before it is stored or sent anywhere (§2.13). The coding agent
runs with its tools approved, so what limits the damage is what its sandbox can reach (§4E): no
code-host token, no route to production, a diff the orchestrator checks before it pushes anything
(§4F, §4H), and a person who merges. A model's verdict that a line is benign covers only its own
incident; only an operator's mute suppresses a pattern for good, because in the review a log line that
asked to be ignored was classed as benign three times out of three.

The example in [`examples/fastapi-watchdog/`](examples/fastapi-watchdog/) was rebuilt from 1.0.0 and is
still **demo only**: its coding agent runs as an unprivileged user inside the watchdog's own container, so
it shares that container's network and holds the model credential. Every port in the compose files here
is published on 127.0.0.1 only, since Loki has no authentication and Grafana lets anonymous visitors in as
Admin. How to report a vulnerability, and the prompt-injection tests run against that example, are in
[`../SECURITY.md`](../SECURITY.md).

## How a context is laid out

```
contexts/<stack>/
├── app/            # the buggy log-producing job (watched AND patched)
├── services/       # stand-ins for what you already run:
│                   #   log_store · triage_model · sandbox · coding_agent · code_host · notifier
├── run_app.*       # produce some logs
├── watchdog.*      # ← BUILD ME (the agent writes this, from the essence)
├── demo.*          # the check: BEFORE → watchdog → merge the PR → AFTER
└── README · AGENTS
```

The [`fastapi/`](contexts/fastapi/) context is a FastAPI app with a `docker-compose.yml` running Loki and
Grafana, with no stand-ins and no stub: the agent builds a watchdog service into the compose.

## Where it comes from

The spec was distilled from a log watchdog in production use, and the appendices started from its code.
[MAKING-OF.md](MAKING-OF.md) has the main prompts that produced the spec and this folder, and what a
later review changed.

## License

[MIT](../LICENSE). This folder was moved here from `shanhija/watchdog-essence` with its git
history; [the repository's README](../README.md) lists the other essences.
