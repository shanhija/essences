# examples: reference builds

What a coding agent built from [`../ESSENCE.md`](../ESSENCE.md) and an environment like
[`../context/`](../context/)'s alone, without the source system or any other help. Kept out of
`context/` so it does not spoil the exercise: build it yourself first, then compare.

- [`python-cli/`](python-cli/): the `ideas` tool in Python on the standard library, with 53 tests,
  and the register it seeded and drove through one full lifecycle, plus
  [`DECISIONS.md`](python-cli/DECISIONS.md), every place where the agent had to choose. It was built
  from the essence's first version; its report is what hardened the essence, so it differs from the
  essence as it stands in the places its README lists.
