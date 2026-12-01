# The CRM context

A starting environment for building the agent-kept CRM from [`../ESSENCE.md`](../ESSENCE.md):
a small records repository of eleven fictional organisations at every stage of a deal
([`fixtures/`](fixtures/)), a build brief for the coding agent ([`AGENTS.md`](AGENTS.md)), and an
acceptance test ([`acceptance.py`](acceptance.py)) that drives the built command-line tool as a
black box through the command contract of the essence's Appendix E.

The fixtures cover what the contract has to get right: a deal due today with a follow-up and a
connection note drafted, an overdue one with an email draft, deals due soon and later, one waiting
on its referral with no date on purpose, one waiting on an invitation, two parked deals (one
coming back within the week), a prospect, a lost deal and a won one, and TODO markers in the
places that count and the places that do not. Everything in them is invented.
