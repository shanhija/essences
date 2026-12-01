# Essences

**An essence is a transplantable definition of a whole system: hand it to a coding agent with
access to your environment, and it regrows the system in your stack.**

> The distilled functional core of a working system: its invariants, contracts, state model and
> hard-won lessons, with every vendor or tool abstracted to a *role*, written so an LLM with access
> to your environment can regrow the system in your stack. Not a tutorial, not a product, not a
> project-bound spec: a *transplantable* definition.

Each essence here was distilled from a system in real use. The systems themselves stay private; the
essences carry their behaviour, their invariants and what was learned building them, and nothing of
the business they serve.

| Essence | What it regrows | Prove a build with |
|---|---|---|
| [watchdog/](watchdog/) | A service that watches your logs, clusters errors into incidents, drafts a small tested fix in a sandbox and opens it as a pull request for a human to approve. | `demo` in a stdlib [context](watchdog/contexts/): a wiring check with stand-in services, in Python and in TypeScript |
| [crm/](crm/) | A sales CRM kept as plain-text records in git, edited mostly by an AI coding agent through a validating tool, read by the human in a live web UI, with a morning briefing. | [crm/context/acceptance.py](crm/context/acceptance.py) against the built command-line tool |
| [ideas-register/](ideas-register/) | An ideas register for a set of code repositories: one plain-text file per improvement idea in its own git repository, read and written by coding agents through a validating tool, carried from first mention through study, adoption against the code and build to closure, and checked against the branches and worktrees on disk. | the live run in [ideas-register/context/](ideas-register/context/AGENTS.md): one idea driven to `done`, with the drift checks matching the disk at every step |

## Using one

**In a context.** Each essence comes with a small starting environment. Open it in your coding
agent and say *"build me a service from this essence in this context"*, then run the proof in the
table above. The `examples/` folder beside a context holds what an agent built from the essence
alone, kept apart so it does not spoil the exercise.

**In your own environment.** Hand the agent the essence alone, in your repository. Every essence
starts by telling the agent to read your environment, map each *role* (a log store, a version
control system, a model) to what you already run, and ask you, with a concrete suggestion, wherever
a role is missing or a choice is open. Expect the bulk of the system from the first build and a few
rounds of running it for real to finish it: each essence says what "done" means for it.

## The format

An essence is one markdown file, `ESSENCE.md`, in this order:

- **§0 How to read it**, including how to map it to your environment and when the build is done;
- **§1 What it is, in one paragraph**;
- **§2 Operating principles**: the invariants that make it the same system whatever you change;
- **§3 Core concepts**: the vocabulary, with roles in ***bold italic*** standing for whatever you run;
- **§4 onwards**: the build order, then the detail of each part;
- **Testing**, **Lessons learned**, **A phased way to build it**, **Adaptation checklist**;
- **Appendices**: the implementable detail (data shapes, exact algorithms, prompts and schemas,
  command contracts, reference defaults, a worked example).

Concrete products appear only as *e.g.* illustrations, and the few design choices that are taste
rather than principle are marked as preferences.

## Layout

```
<essence>/
├── ESSENCE.md       the spec
├── README.md        what it is and how to try it
├── context/         a starting environment: a build brief (AGENTS.md), fixtures, an acceptance test
└── examples/        reference builds made by an agent from the essence alone
```

(The watchdog keeps its original layout, with three `contexts/`.)

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Standard library only. The suite checks that every essence has the format's skeleton, that every
relative link resolves, that no text has the shape of personal data (the fixtures use reserved
example domains), and that every reference build with an `ACCEPTANCE` file passes its essence's
acceptance test and its own tests. CI runs it on Python 3.9 and 3.12.

## Security

Report a vulnerability privately, not in an issue: see [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE).
