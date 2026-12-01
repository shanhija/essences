# Reference build: the Python context, by Mistral Vibe

> **Spoiler.** Build your own in [`../../contexts/python/`](../../contexts/python/) first, then come
> back to compare.

[`watchdog.py`](watchdog.py) is what Mistral Vibe wrote from [`../../ESSENCE.md`](../../ESSENCE.md)
and the [`python`](../../contexts/python/) context, with no other input. It is here because every other
build in this folder came from Claude Code, and the spec is meant for any capable coding agent.

## How it was produced

- **Agent:** Mistral Vibe 3.2.0, model Mistral Large 4 (`mistral-large-4-0`, thinking `high`), the CLI's
  default on 2026-12-01.
- **Workspace:** a fresh container holding only `ESSENCE.md` and `contexts/python/`: no git history, no
  `examples/`, a fresh home directory.
- **Prompt:** one headless run, `vibe -p "Build me a service from this essence in this context."
  --auto-approve --trust`. It asked nothing and was not nudged.
- **Run:** 13 steps in 19 minutes; 651,000 input tokens (546,000 of them cached) and 17,000 output
  tokens, about $0.15 at the model's list price.
- **Result:** 152 lines in `watchdog.py`, and no other file in the context changed. `python3 demo.py`
  ends with `LOOP CLOSED`, run again by hand on Python 3.9 in a clean container.

## What it built

One pass over the stand-ins, as the context's `AGENTS.md` scopes it: read the log, triage it into
incidents, gate each incident on severity and confidence, draft a fix in a sandbox copy, open a pull
request only when the fix has a non-empty diff and passes the app's tests, and send one report per
incident. In the demo it opens one pull request for the real bug, reports the fix that fails the tests
as `smoke_failed`, and only reports the benign and low-confidence lines.

The build leaves deduplication across polls to the triage stand-in, since the context asks for a single
pass. Compare the Claude Code build in the hero GIF of [`../../README.md`](../../README.md), which is
453 lines for the same context.
