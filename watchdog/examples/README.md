# examples — reference builds

What coding agents *produced* from [`../ESSENCE.md`](../ESSENCE.md) in a [`../contexts/`](../contexts/)
environment — the *after* to the contexts' *before*. Kept out of `contexts/` so they never spoil the
exercise: build it yourself in a context first, then come here to see what a finished build looks like.

- [`fastapi-watchdog/`](fastapi-watchdog/) — a complete deployable watchdog **service** a fresh Claude
  agent built from the watchdog-agnostic `fastapi` context, including the `DECISIONS.md` it wrote.
  Demo only: see the note at the top of its README.
- [`python-vibe/`](python-vibe/) — the `python` context's `watchdog.py`, written by Mistral Vibe
  (Mistral Large 4) from the essence alone; the demo ends with `LOOP CLOSED`.
