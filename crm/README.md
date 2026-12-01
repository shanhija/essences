# The essence of an agent-kept CRM

A sales CRM for a very small team, in which an AI coding agent makes most of the edits: one
plain-text record per organisation in a git repository, a dependency-free tool that validates
every change, history read from git, a local web UI for the human that follows the files live, a
morning briefing, and optionally an agent chat panel in the UI fenced to the repository.
[`ESSENCE.md`](ESSENCE.md) is the spec: the invariants, the record format, the life of a deal,
the operations, the views, the UI, the briefing, testing, the lessons, and appendices exact
enough to build from.

## Try it

Open [`context/`](context/) in your coding agent and say:

> **"Build me a CRM from this essence in this context."**

The agent reads the essence and [`context/AGENTS.md`](context/AGENTS.md) and builds the `crm`
command-line tool. Then prove it:

```bash
cd context
python3 acceptance.py <the command that runs the tool>
```

It ends with `ACCEPTED` when the build honours the command contract against the fictional
records in [`context/fixtures/`](context/fixtures/). The web UI, the briefing and the agent panel
are the next phases (§16 of the essence); they are proved by a week of real use, not by a test.

[`examples/python-cli/`](examples/python-cli/) is what an agent built from the essence and the
context alone, with every choice it made in its `DECISIONS.md`; look at it after your own build.

To build it for your own sales instead, hand the agent the essence alone in your own repository:
it starts by reading where your leads live today and asks before choosing fields, stages or where
the UI runs (§17).

## Where it comes from

The essence was distilled from a CRM in daily use by a small company selling to other businesses,
where a coding agent researches prospects, drafts messages and keeps the records. Its
business content (the prospects, the people, the product, the sales playbook) is not part of
it; the fixtures are invented.
