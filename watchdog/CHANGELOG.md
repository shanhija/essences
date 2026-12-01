# Changelog

The version is in the first lines of [`ESSENCE.md`](ESSENCE.md). A change to a contract in
Appendices A to H raises the major version.

## 1.0.0 (2026-12-01)

The first numbered version. Changes from the unnumbered text of June 2026, after a review that built
from the spec and ran the example against real models:

- **Hostile data at every stage.** The coding agent's prompt holds the incident in one delimited block
  declared untrusted; delimiter tags inside data are neutralized; the per-line cap keeps the head and the
  tail, where runtimes print the exception (§2.8, Appendix D, Appendix H).
- **Data handling.** New principle §2.13: redact at ingest, decide which provider may see logs, and
  expire every copy, not only the log lines.
- **One delivery rule.** The code-host token stays out of the sandbox; the orchestrator checks the diff's
  scope and size (new status `scope_violation`) and does every push, by compare-and-swap against the
  commit it last pushed. A bare `--force-with-lease` from a fresh clone overwrites a person's commits
  (§4E, §4F, §4H).
- **Restart truth.** The statuses `pending`, `running`, `abandoned` and `not_attempted`, and a startup
  sweep that reports any attempt a stop cut short (§4D, §11, §12, Appendix I).
- **Recurrences and budgets.** A fast path that needs no model call for recurrences; candidates retried
  on quiet polls; fix attempts budgeted as attempts (§4A to §4C, §8, Appendix H).
- **Suppression.** A model's benign verdict covers its own incident; only an operator's mute suppresses a
  fingerprint for good (§3, §4B, §7).
- **Headless builds.** With no one to answer, the building agent takes its recommended option, records
  it, and carries on (§2.12).
- The demo contexts changed with it: see [MAKING-OF.md](MAKING-OF.md), section 13.
