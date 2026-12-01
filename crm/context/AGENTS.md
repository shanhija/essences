# Build brief: the agent-kept CRM

Read **[`../ESSENCE.md`](../ESSENCE.md)** first; it is the spec. Your job here is its core: the
**`crm` command-line tool** (build steps A to G of §4), which the acceptance test in this folder
drives as a black box. The web UI, the briefing and the agent panel come after (§16) and are
proved by use, not by this test.

## What to build

A command, in any language, that implements:

- the record grammar, canonical rendering and body structure of **Appendix A**;
- the **reference schema of Appendix B exactly**, with `origin` taking `network list inbound` and
  `value` taking `pilot paid unknown`;
- the validation rules of **Appendix C** (`crm check`, and every save);
- the operations of **Appendix D**;
- the commands and JSON shapes of **Appendix E**;
- the views of **Appendix F** (due buckets, requests, TODO markers, the rollup `pipeline.md`);
- history from git, by meaning, following renames (**Appendix G**).

A dependency-free build (the language's standard library only) is recommended: the commit hook,
CI and the scheduled briefing then run on a bare runtime (lesson 19).

## The environment the test gives it

- The working directory is the root of a git repository holding the records under
  `companies/<slug>/company.md` (a copy of [`fixtures/`](fixtures/), committed once).
- `CRM_TODAY=YYYY-MM-DD` replaces the clock everywhere ("today", `+N`, the future-note rule, the
  due buckets, the revisit date).
- `CRM_OWNER` is the owner a new deal gets when no `--owner` is given; a new deal past `prospect`
  also gets `value: pilot` unless told otherwise.
- `git` is on the path.
- Markers are read from `*.md` and `*.txt`, skipping `.git/`, `templates/`, the root `README.md`,
  `AGENTS.md`, `CLAUDE.md` and `pipeline.md`, and any file whose name starts with `_`.

The texts the operations write are part of the contract: the next step `Revisit` on parking;
`Send the first message once <first name> accepts` after a connection note (only on a deal
with no dated next step);
`Send the first message to <first name>` on acceptance; the note titles `sent: <label>`,
`marked lost: <reason>` and `<Name> accepted the connection request`.

## Verify

```bash
python3 acceptance.py <the command that runs your tool>
# e.g. python3 acceptance.py python3 /abs/path/to/crm.py
#      python3 acceptance.py env PYTHONPATH=/abs/path python3 -m crm
```

It must end with `ACCEPTED`; it exits non-zero on any failure and says which check failed and
why. Each check runs in a fresh temporary repository, so the fixtures here are never changed.

To try the tool by hand, copy `fixtures/` somewhere, `git init` it, and work in it as the agent
would: `crm due`, `crm show saltmarsh-logistics`, `crm sent saltmarsh-logistics "Follow-up" --next
"Park if no reply" --due +6`.
