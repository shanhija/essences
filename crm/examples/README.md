# examples: reference builds

What a coding agent built from [`../ESSENCE.md`](../ESSENCE.md) and [`../context/`](../context/)
alone, without the source system or any other help. Kept out of `context/` so it does not spoil the
exercise: build it yourself first, then compare.

- [`python-cli/`](python-cli/): the command-line core (the record format, the check, the
  operations, the views, history from git) in Python on the standard library, with its own tests,
  the commit hook, and [`DECISIONS.md`](python-cli/DECISIONS.md), every place where the agent had
  to choose. Its first pass found holes in the essence, which were fixed; the choices it lists as
  still open are left to whoever builds it next.
