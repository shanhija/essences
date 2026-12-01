# The essence of an agent-kept CRM

> **What "an essence" is:** the distilled functional core of a working system: its invariants,
> contracts, state model and hard-won lessons, with every vendor or tool abstracted to a *role*,
> written so an LLM with access to your environment can regrow the system in your stack. Not a
> tutorial, not a product, not a project-bound spec: a *transplantable* definition. This is one
> instance of the format ("the essence of X"); [the essence of a watchdog](../watchdog/ESSENCE.md)
> is another.

## 0. How to read this document

This describes the **behaviour** of a sales CRM for a very small team (often one person) in which
an AI coding agent makes most of the edits. Every organisation the team sells to, or might, is one
plain-text record in a version-controlled repository. The agent researches, drafts messages, logs
what happened and moves deals along by editing those records through a small validating tool. The
human reads the same records in a web UI, decides, copies a drafted message into the channel it
goes out on, and marks it sent. A morning briefing tells the human what is due. Nothing leaves the
repository towards a prospect without a human pasting it.

It is written so you can hand it to a coding agent with access to *your* environment and say:
*"build me a CRM like this, for the way we sell."* It therefore describes **roles, contracts and
invariants**, not products. Wherever you see a role in **bold-italic** (***version control***,
***coding agent***, ***judgement model***), map it to what you already run. Concrete tools appear
only as *"e.g."* illustrations. A few choices are flagged as *preferences, not principles*: adopt
or drop those freely.

Read it in passes:

1. §1 to §3 for the philosophy and the vocabulary.
2. §4 for the shape of the system and the build order.
3. §5 to §13 for the detail of each part: the record, the life of a deal, drafts and sending,
   validation, the computed views, history, the web UI, the briefing and the agent panel; §14 for
   testing; §16 for a phased start.
4. **Appendices A to L** for the implementable detail: the exact record grammar, a reference
   schema, the validation rules, the operations, the command contract with its JSON shapes, the
   view algorithms, the history algorithm, the briefing prompt, the agent panel's process model
   and fence, reference defaults, the agent's instruction file and a worked example record.

**Before you build, map the essence to this environment (§17).** Look for where the leads live
today (a spreadsheet, a hosted CRM's export, notes files, an inbox), which coding agent the team
uses and which instruction file it reads, where the repository can live, where a small web service
can run, and how a morning email or message could be delivered. Where a choice is not obvious (the
fields worth keeping, the stages of *your* sales motion, who owns deals, whether the UI must be
reachable from a phone), **ask the user with a concrete suggestion instead of inventing one.**

**You are not done when the tests pass; you are done when a real deal moves through it.** Import
the existing leads, let the agent draft a first message for one of them, copy it from the UI, send
it by hand, mark it sent, and check that the follow-up appears in the briefing on the right
morning and that the record's history page tells the story from version control. Budget several
rounds of use and fixes: most of what matters shows up only when the human and the agent both work
in it for a week.

---

## 1. What it is, in one paragraph

One repository holds one folder per organisation, and in it one record file: a strict header of
`key: value` lines (the stage, the next step and its date, the owner, a few firmographic labels,
and the people) followed by a markdown body with a dated log of what happened, the drafted
messages waiting to be sent, and free context. A dependency-free command-line tool is the way the
agent changes records: every operation validates the result before it writes, and the same
validation runs in a pre-commit hook and in CI, so a record that breaks the schema never reaches
the repository. Everything else is computed from the files: the due list, the pending invitations,
the task markers found anywhere in the repository, a generated pipeline rollup, and each record's
history read from version control by meaning rather than by text. A local web UI shows all of it to
the human, follows the files live while the agent works, writes through the same validating
operations, and commits its own edits in batches. A scheduled job emails a briefing each weekday
morning: the computed due list, which is authoritative, then a short prioritised to-do list that a
***judgement model*** writes from those facts. Optionally, the UI carries a chat panel that runs
the coding agent headless in the repository, fenced so that anything reaching outside it is asked
of the human first.

---

## 2. Operating principles (the invariants that matter most)

These are the load-bearing decisions. Keep them and change everything else, and you have the same
system. Drop one to save effort and you will rebuild it after the first month of use.

1. **The files are the database, and there is one copy.** One record per organisation, in plain
   text, in ***version control***. No spreadsheet beside it, no hosted CRM synced to it, no cache
   that can disagree with it. Every view (the due list, the board, the rollup, the briefing) is
   computed from the files each time it is shown. Two stores synced both ways drift within weeks,
   and then nobody knows which one is true.

2. **Laid out for the agent, shown to the human.** The record format is strict and line-oriented
   so an agent can read and edit it reliably with ordinary text tools, and a diff shows exactly
   what changed. The human is not expected to read the raw files: the web UI is the human's view.
   Optimise the format for correct machine edits and minimal diffs, and the UI for reading.

3. **Validate before every write, in one place.** A single operations layer, shared by the
   command-line tool and the web UI, makes every structured change and checks the whole record
   before it writes; a change that would make the record invalid is refused and the file stays
   byte-for-byte as it was. The commit hook checks what is staged and CI checks what is pushed,
   with the same rules. Direct edits by the agent (prose, drafts) are allowed and caught by the
   hook.

4. **One canonical form, so a diff is the change.** The header is always written in one field
   order, with empty fields left out. A record whose header is not in that form fails the check
   until the formatter rewrites it. Then a commit that changes one field changes one line, and
   history can be read off the diffs.

5. **History is version control, read by meaning.** What happened to a deal and when is derived
   from the commits that touched its record, comparing the parsed header field by field, the
   people person by person and the notes by their headings. A commit that only reformats shows no
   change. History follows a record across renames. There is no separate audit table.

6. **Generated views are never edited.** A rollup page for readers outside the repository is
   generated from the records by the commit hook and checked for staleness in CI. It carries no
   timestamp, so it changes only when a deal does.

7. **The tool drafts; a human sends.** Text meant for a prospect sits in the record exactly as it
   will be sent, in a fenced block the UI can copy with one click. The human pastes it into the
   channel and marks it sent; that moves the exact text into a dated note as a quotation. The
   system never sends anything to a prospect itself, and what was sent is on record verbatim.

8. **Computed facts are authoritative; the model only judges.** In the briefing, the due dates,
   the overdue list and the task markers are computed and shown as computed. The model is given
   them, with the records, and writes a short prioritised list. It never computes a date and
   cannot drop or invent a dated item.

9. **Waiting is a decision, not drift.** An open deal with no next date is a deliberate choice to
   wait, not an error. It is listed ("no next step") so it is seen, but the check does not demand
   a date on every deal: that rule produces invented dates.

10. **Nothing is deleted.** A dead deal is marked lost with a reason from a fixed list and a dated
    note. A deal that went quiet is parked with a date to revisit it. The record and its notes stay;
    they are what the next approach to that organisation starts from.

11. **Granular commits, and only your own paths.** One commit per piece of work, with a message
    that names the record and what changed, so the history reads like a log. The agent and the UI
    can have edits in flight at the same time, so each stages only the paths it changed, never the
    whole working tree.

12. **Records describe real people.** Notes stay factual and professional, nothing you could not
    show the person. The repository is private. Anything derived from it for other uses (a
    simulated buyer panel, a report) strips what it does not need.

13. **An agent in the UI is fenced to the repository.** If the UI runs the coding agent for the
    human, every tool call that reaches outside the repository (another folder, the network, the
    system) is put to the human with Allow and Deny, ahead of any automatic approval. Automatic
    approval modes alone are not a fence.

14. **Discover the environment; map the roles to it; ask on every gap.** Read what the team uses
    today before building. Where a role has no obvious filler or a choice is open, put the options
    to the user with a recommendation and let them decide.

---

## 3. Core concepts (the vocabulary)

| Concept | What it is |
|---|---|
| ***Version control*** | The repository that holds the records and their history (e.g. git). Commits are the audit log; a hosted remote is the backup and what scheduled jobs read. |
| ***Coding agent*** | The AI agent that makes most edits: research, drafts, notes, stage moves. Reads an instruction file in the repository (Appendix K) and uses the command-line tool. |
| **Owner** | The human who decides and sends. Reads the web UI, approves the agent's work, pastes messages into channels. |
| **Record** | One organisation: `companies/<slug>/company.md`. A header, then a markdown body. Other files about the same deal (research, a proposal) sit in the same folder. |
| **Slug** | The record's folder name: lowercase letters, digits and dashes, from the organisation's name. |
| **Header** | The `key: value` block between `---` lines at the top of a record. Strict grammar (Appendix A), canonical order. |
| **Person** | An entry in the header's `people` list: a name and fields such as title, role in the deal, whether we are talking to them, a profile URL, an email address. |
| **Stage** | Where the deal is: `prospect`, `contact`, `referred`, `discovery`, `demo`, `proposal`, `parked`, `won`, `lost` (§6). The open stages are `contact` to `proposal`. |
| **Next step** | `next_action` (one line) and `next_date` (its deadline). Blank on an open deal is a choice to wait. |
| **Note** | An entry in the body's `## Notes` log: a `### YYYY-MM-DD what happened` heading and its lines, newest first. `>` lines are messages actually sent or received; `-` lines are points recorded. |
| **Draft** | Text meant for a prospect, in a ` ```message ` fence under `## Draft outreach`, exactly as it will be sent, after a paragraph whose bold lead-in is its **label**. |
| **Mark sent** | Moving a draft out of the drafts into a dated note, quoted, and usually setting the next step (a follow-up a few days out). |
| **Cadence** | The follow-up rhythm at stage `contact`: a first touch, a follow-up after a few days, another after about ten, then park the deal. A *preference*: tune it to your market. |
| **Invitation** | A connection request on a ***professional network*** (e.g. LinkedIn), whose short note is a draft too. It cannot be followed up while pending, so it gets no cadence: the person's `requested` date is set when it goes and `connected` when it is accepted. |
| **Parked** | A deal that went quiet, to be revisited: its next step is "Revisit" a few months out, and it stays off the daily lists until that date is near. |
| **Marker** | A line in any text file of the repository that starts with an allcaps `TODO` (a task; an ISO date on the line is its due date) or `FEEDBACK <theme>:` (a point someone made about the product). Collected into lists by scanning. |
| **Due buckets** | The open deals grouped by next date: overdue, today, the next seven days, later, and no next date. |
| **Rollup** | A generated one-page summary of the pipeline for readers outside the repository. Never edited by hand. |
| **Activity** | The latest date something happened in a deal: a note by its own date, or a commit that moved a deal field. Used to find quiet deals. |
| ***Web UI*** | A small local web service that renders the records for the owner and writes through the operations layer. |
| ***Scheduler*** | Whatever runs the morning briefing and the CI checks (e.g. a CI system's scheduled workflow, cron, a systemd timer). |
| ***Judgement model*** | An LLM that turns the computed facts and the records into a short prioritised list. Any capable chat model. |
| ***Mail transport*** | How the briefing reaches the owner (e.g. SMTP, a chat webhook). |
| ***Agent runtime*** | *(optional)* A way to run the coding agent headless from the UI, with session resume and a hook that sees each tool call before it runs (e.g. the agent's CLI in print mode with streamed JSON). |

---

## 4. The shape of the system, and the build order

```
                 ┌──────────────────────────────────────────────┐
  coding agent ──► CLI (crm …) ──► operations ──► validate ──► write record
       │                                                   ▲
       └─ direct edits to prose and drafts ────────────────┤
                                                           │
  owner ◄── web UI ── reads every view from the files ─────┤
              │  writes through the same operations ───────┘
              │  batches its own edits into commits
              │  (optional) agent panel: the coding agent, headless, fenced to the repo
              ▼
     version control ── pre-commit hook: check what is staged, regenerate the rollup
              │
              ├── CI: check, rollup not stale, tests
              └── scheduler, weekday mornings: briefing = computed facts + judgement model → owner
```

Build it in this order; each step is useful on its own:

- **(A) The record format.** A parser that turns the file into fields, people and a body, and a
  renderer that writes the header back in canonical form. Round-trip on a canonical record is
  exact (§5, Appendix A).
- **(B) The check.** Every rule of Appendix C, as a function from a record to a list of problems,
  plus "the header is not canonical".
- **(C) The operations.** Set fields, add or update or remove a person, add a note, mark a draft
  sent, record an invitation and its acceptance, mark lost, create a record. Each changes the
  record in memory; one `save` checks and writes atomically (§8, Appendix D).
- **(D) The command-line tool.** Reading commands (list, show, due, find, history) and changing
  commands over the operations, with JSON output for the agent (Appendix E).
- **(E) The hook, the rollup and CI.** The hook checks the staged records and regenerates the
  rollup from them; CI runs the check, the staleness check and the tests.
- **(F) The computed views.** Due buckets, pending invitations, TODO and FEEDBACK markers (§9).
- **(G) History.** Per-record history from version control, by meaning (§10).
- **(H) The web UI.** Read-only pages first, then writes through the operations, live refresh and
  batch commits (§11).
- **(I) The briefing.** The computed facts first; the judgement model's list second (§12).
- **(J) Optional.** The agent panel with its fence, and signed-in access from other devices (§13).

---

## 5. The record

A record is `companies/<slug>/company.md`. Its folder holds anything else that belongs to that one
deal: a research file, a proposal, a demo plan, call notes too long for the log.

**The header** is the block between the first line `---` and the next line that is exactly `---`.
Each line is `key: value`; the value is literal to the end of the line, trimmed: no quoting, no
escapes, no comments, no multi-line values. A key given twice is an error. `people:` takes no value
and is followed by the people, each starting `  - name: <name>` and continuing with
`    key: value` lines. Empty values are dropped when the record is read, so writing `key:` with
nothing clears a field. The exact grammar is Appendix A; a reference field set is Appendix B.

Why so strict: the agent edits these lines with ordinary text tools, and the UI parses them on
every page view. YAML would allow quoting, multi-line strings, anchors and type coercion (a bare
`no` becoming false, a date becoming a date object), each of which is a way for an edit to change
something it did not mean to. A line grammar that a regular expression can read leaves one way to
write each value.

**Canonical form.** The renderer writes `---`, then the known fields in the schema's order
(non-empty only), the people last with their known fields in order and any unknown person fields
after, then any unknown header fields in the order they appeared, then `---`, then the body
exactly as read. An unknown field is **kept, never dropped**: the check reports it, but a typo in a
key must not silently delete data.

**The body** is markdown with two structured parts:

- `## Notes`: the log, newest first. Each entry is a `### <date> <what happened>` heading and the
  lines under it until the next `###` or `##`. The date is ISO, or partial (`2025`, `2025-11`)
  when that is all that is known; a range (`2026-03-03/04`) is dated by its first day. `>` lines
  are messages actually sent or received, quoted exactly; `-` lines are points recorded.
- Drafts: each text meant for a prospect is a fenced block with the info string `message`,
  exactly as it will be sent, under `## Draft outreach`. The paragraph right above it opens with a
  bold **label** that names it (`**Follow-up, +4 days (if quiet):**`). A `### heading` directly above
  can serve as the label instead.

Other sections are free: `## Context` (what the agent knows about the organisation and the deal),
call scripts, research summaries. HTML comments in a record (`<!-- warning ... -->`) are kept and
shown by the UI. Sections copied from an earlier research round can be marked as not to be edited.

**Inside fences nothing is structure.** A `## ` or `### ` line inside a fenced block is not a
heading, and the parser skips fenced blocks when it looks for sections, notes and drafts. A fence
that is never closed is not a draft (so nothing can mark it sent) and is a check failure.

---

## 6. Stages and the life of a deal

| Stage | Meaning | Typical next step |
|---|---|---|
| `prospect` | Researched or known, never approached as a deal. Needs no owner. | none |
| `contact` | The deal is being worked: a draft or a first touch, no conversation yet. | the first message, then the follow-ups |
| `referred` | The first contact pointed at someone else, who has not engaged yet. | the message to the new person |
| `discovery` | A real conversation is under way. | the next call |
| `demo` | A demonstration is planned or held. | the demo, then its follow-up |
| `proposal` | An offer is out. | the decision date |
| `parked` | Went quiet; to be revisited. | "Revisit" a few months out |
| `won` | Signed. Gains a start date, a renewal date and a value. | the renewal |
| `lost` | Dead, with a reason from a fixed list. | none |

The stage names are a *reference*; rename and reorder them to match your motion, but keep the two
distinctions that matter: **open** stages (the ones on the daily lists) against the rest, and
`prospect` (nobody has approached them) against everything after.

**The cadence at `contact`** (*a preference*): a first touch, a follow-up about four days later if
there is no reply, another about ten days after the first, then park the deal. When the owner
marks a draft sent, the operation suggests the next step ("Follow up if no reply", due in four
days). The follow-ups are drafted ahead of time in the same record, so the morning the briefing
says a follow-up is due, its text is one click from the clipboard.

**Parking.** Moving a deal to `parked` sets the next step to "Revisit", three months out, for
whichever of `next_action` and `next_date` the same change does not give. A parked deal stays off
the daily lists until its revisit date is a week away; then it is back in the due list and in the
briefing, which suggests a fresh first message rather than another follow-up. The revisit date is
the same day of the month three months on, or that month's last day (30 November gives the end of
February).

**Invitations.** On a professional network, a connection request with a short note cannot be
followed up while it is pending. Drafting one is a draft whose label starts with "Connection
note". Marking it sent asks who it went to (by default the person the note greets, when exactly one
person in the record has that first name), and sets that person's `requested` to the day. If the
deal has no dated next step, the next step becomes "Send the first message once <first name>
accepts" **with no date**: the deal then waits on a list of pending invitations, oldest first, not
among the dated deals and not under "no next step". If the deal already has a dated next step
(another thread is running, say a follow-up due on Thursday), that step stays: replacing it would
hide the other thread, and the invitation is on its own list anyway. When the person accepts, the
owner presses Accepted (or the agent runs the command): their `connected` is set, a note records it,
the next step becomes "Send the first message to <first name>" due that day, and a deal that is not
open (a parked deal, or a prospect the invitation went to) moves to `contact`, so the step is on the
daily lists.

**Lost.** Marking a deal lost takes a reason from a fixed list (`no-budget`, `no-need`,
`competitor`, `timing`, `ghosted`, `other`) and a sentence of why; it clears the next step and
writes a dated note `marked lost: <reason>`. Leaving `lost` for any other stage clears the reason.
A lost record is never deleted.

**Won.** Set the stage, the value, the start and renewal dates, and add a section with the deal's
terms (what was sold, pricing, invoicing, where the contract is) and one for its health (dated
entries: usage, satisfaction, incidents). If the team keeps an invoice ledger elsewhere, a won deal
gets a row there too.

**A new deal** is either a new record (`new`) or a prospect promoted by setting its stage, owner
and value. If the organisation is not known yet (a referral by a person), name the record after the
contact and rename the folder once it is; history follows the rename.

---

## 7. Drafts and sending

A draft is the exact text that will be pasted, so the format serves the paste:

- **One paragraph per line**, a blank line between paragraphs, no leading characters. A line
  wrapped at 100 characters in the file pastes into a messaging site as a literal line break in
  the middle of a sentence.
- **An email is one fence**: `To:` (and `Cc:`) lines with addresses, a `Subject:` line, a blank
  line, then the body. The UI shows the address and the subject as separate fields that copy on a
  click, and Copy on the body gives only the body, so the `To:` line never lands in the mail. Marking
  it sent quotes the whole fence, headers included.
- A draft that still has a slot to fill (`[name of their CFO]`) is flagged when listed.
- Drafts sit under `## Draft outreach`, grouped under a `### <thread>` heading when there are
  several people. Marking one sent takes its bold lead-in paragraph along into the note. When the
  draft's label is a `###` heading directly above it and nothing follows the draft under that
  heading, the heading goes too (Appendix D); a thread heading above a labelled draft stays.

**Mark sent**, exactly: the draft (found by its number in file order, or by the start of its label
or its text, which stays right after other drafts move) is removed with its lead-in; a note
`### <date> sent: <label>` is inserted in date order; its body is the lead-in paragraph, a blank
line, and the draft quoted line by line (`> `, and a bare `>` for a blank line); if the draft sat
under a thread heading that differs from its label, a first line `- Drafted under: <heading>`
records it. Then the next step is set if given (Appendix D).

**Writing rules** are *preferences*, and they belong in the agent's instruction file and the
outreach plan, not in code: the owner's voice, the length of a first message, what a first message
must and must not contain, how it ends, and the phrasings that read as machine-written. Keep the
team's outreach playbook (the motions, templates and what has worked) in a plan file the agent
reads before drafting.

**A note channel's limits** (a connection note's character cap, a subject line's length) are worth
a check in the operation that lists drafts, since an agent will otherwise write one sentence too
many.

---

## 8. Validation, canonical form, the hook and CI

**The check** turns a record into a list of problems, each naming the line where it can (Appendix
C has every rule): the slug's shape; unknown fields (kept, reported); the required fields
(`company`, `stage`, `source`, and an `owner` once the deal is past `prospect`); every enum;
`lost_reason` only with `lost` and required with it; real ISO dates in date fields and real
partial dates in person date fields; a number in the value field; each person named once, with
known fields, valid enums, an address-shaped email and a URL-shaped profile; every fence closed;
every note heading dated, with a real date no later than tomorrow (a day's grace for time zones
and for a call booked first thing). Then, if the record has no problems,
it compares the file with its canonical rendering and reports "not canonical, run fmt" if they
differ.

**The operations** run the check on the changed record before writing and refuse the write with
the problems as the message. The write itself is atomic: a temporary file in the same folder,
then a rename, keeping the file's mode (a new file gets the usual readable mode, not the
owner-only mode that temporary files are created with).

**The pre-commit hook** checks the records **as staged** (read from the index, not the working
tree, so an unstaged fix does not hide a staged error), regenerates the rollup from the staged
records, and stages the rollup and nothing else. Staging a whole folder from a hook sweeps in
half-finished edits.

**CI** runs the check on the pushed tree, verifies the rollup is not stale, and runs the tests.
Scheduled jobs read the pushed default branch, so an unpushed commit is not in the next briefing.

**The formatter** rewrites one record or all of them in canonical form; it changes nothing that
is already canonical.

---

## 9. Views computed from the records

**Due buckets.** Over the open deals, plus the parked ones whose revisit date is within seven days
or past: overdue (`next_date` before today), today, soon (within the next seven days), later, and
no next date. Within a bucket, by date then name; "no next date" by name. A deal with no date that
waits on a pending invitation is left out of "no next date": the invitations list shows it. The
day is injectable (an environment variable in tests), never read from the clock deep inside the
code.

**Pending invitations.** Every person with `requested` and no `connected`, in every record that is
not won or lost (a parked deal's invitation is worth checking too), oldest first, with how long ago
it went and a link to the person's profile or a people search for their name and organisation.

**Markers.** Every text file in the repository is scanned, except the instruction files that
document the markers, generated files, the tool's own code and templates, and files whose name
starts with `_` (drafts of documents). A line is a **TODO** when, after an optional bullet,
heading mark, quote mark, `<!--` or checkbox, it *starts* with the allcaps word `TODO`; a sentence
that only mentions a TODO is not one. An ISO date anywhere on the line is its due date. A TODO
wrapped over several lines runs to the end of its paragraph or list item. A line is **FEEDBACK**
when it starts with `FEEDBACK <theme>: <the point>`, the theme a lowercase word or hyphenated
phrase; the nearest heading above it is the occasion, and a date at the start of that heading
(a dated note) is when it was said. Feedback is listed by theme, newest first. Reuse an existing
theme before making one up.

**The rollup.** A markdown page generated from the records: a line of totals (open deals, all
deals, prospects, the sum of the open deals' values and how many are unsized), then one table per
stage after `prospect` (the deal, its next step and date, its value, its owner, a link to the
record), with a different table for lost deals (the reason). No timestamp.

**Search.** Find a record by name, slug, field values or a person's name or email: the agent's
first move before creating a record, so the same organisation is not entered twice.

---

## 10. History from version control

For one record, take every commit that touched its path, following renames, newest first. For each,
parse the record at that commit and at the commit before, and compare by meaning:

- each header field: changed, added or cleared (`field`, with old and new values);
- each person by name: added, removed, or a field changed (`person`);
- the notes as a set of (date, title): new ones (`note`) and removed ones (`note-removed`);
- the first version of a record is `created`, with its stage.

A commit with no change by this measure (a reformat, a typo fixed in prose) is not listed. If the
working file differs from the last commit by meaning, a first entry dated today, "not committed
yet", shows the difference. Rename detection needs a low similarity threshold if records were ever
moved and rewritten in the same commit; tune it so every record pairs with its own old file and no
other.

**Last activity** of a deal is the latest of its notes' own dates and the dates of commits that
created the record or changed a deal field (stage, next step, value, owner, contract dates). A
commit that only adds a note does not count by its own date: a note written up a week late would
make a quiet deal look active. The weekly review lists open deals with no activity for fourteen
days.

**Stage moves** since a date are read the same way: every `stage` field change, and every record
created at a stage other than `prospect`.

---

## 11. The web UI

The owner's view. It runs as a long-lived local service, started at login and restarted if it
stops, and reads the files on every request, so the agent's edits appear without a restart. It
needs restarting only when its own code changes.

**Pages** (a reference set; the essence is that each list is a computed view of §9):

- **Today**: the due buckets, the pending invitations with an Accepted button each, the dated and
  undated TODO markers, and what happened in the last two weeks.
- **Pipeline**: the open deals as a board by stage; dragging a card changes the stage through the
  operations (moving to `parked` pre-fills the revisit step, editable). Parked deals listed by
  revisit date.
- **Companies** and **People**: every record and every person, filtered and sorted (by stage, by
  priority with blanks last, by text).
- **Feedback**: the FEEDBACK markers by theme, newest first, each linked to the note it came from.
- **A company**: its facts and people (editable), the next step (editable, with a calendar), its
  notes, its drafts as cards with Copy and Mark sent, its other documents as tabs, and its history.
- **Documents**: any markdown file of the repository rendered, so links between records, plans and
  research work in the UI.

**Drafts in the UI.** Each message fence is a card. Clicking the text copies it, unless the click
ends a drag that selected part of it. An email card shows `To` and `Subject` as fields that copy on
a click. **Mark sent** asks for the date (today by default) and offers the next step the cadence
suggests (a follow-up four days out); on a connection note it asks who it went to instead and
offers no follow-up. The result is the same operation the command-line tool runs.

**Dates** are shown and typed as ISO 8601 everywhere, with the UI's own calendar (weeks starting on
the day your locale expects). Browser date inputs follow the browser's locale and turn into
`mm/dd/yyyy` on an English-language machine. The due field stays a text field so `+4` and `today`
still work.

**Writes** go through the operations layer, so the UI can never save what the command-line tool
would refuse. One write runs at a time: load the record fresh from disk, apply the operation, and
if the rendering did not change say "Nothing changed" and write nothing; otherwise save, regenerate
the rollup and queue the path for the batch commit. A refused save re-renders the page with the
check's message beside the form and the typed values kept. A successful one redirects (so a reload
cannot write the same change twice) with a short-lived notice of what was saved and when it will
be committed.

**Stale forms are refused, not merged.** A form that edits header fields carries a digest of the
header as it was drawn; if the header on disk has changed since (the agent edited it), the save is
refused with "changed on disk since this page loaded" and the page is redrawn from disk. Mark sent
carries a digest of the draft's text instead, since draft numbers shift after every send and an old
form would otherwise mark the wrong draft sent. Operations that only append (a note, a new person)
or set their own field (a stage) need no digest. A blank field in Log or Mark sent never clears an
existing next step; only typed values are written.

**A record that does not parse** is left out of the lists and named in a banner on every page;
its own page says so and refuses changes until it is fixed. Lists read a parse cache that is
rebuilt only when some record's modification time or size changes.

**Requests from elsewhere are refused.** A state-changing request must carry an `Origin` (or
`Referer`) whose host matches the `Host` header, and the `Host` must be one the service serves
(a guard against cross-site forms and DNS rebinding). A service bound to every interface refuses to
start without an explicit list of host names.

**Batch commits** (*a preference with a reason*): the UI saves at once and queues the path; a fixed
time after the first queued edit (fifteen minutes is a good default) it commits everything it
changed, with the regenerated rollup, in one commit whose message lists the records. Stopping the
service commits the queue; a queue left by a killed service is kept in a small file inside the
version control directory and committed after the next start. At commit time only the queued
paths that still differ from the last commit are committed: if the agent has committed them in the
meantime, the queue is dropped without an empty commit. A failed commit (a hook refusal, a locked
index) keeps the queue and is retried after the same delay, and each save shows why the last
commit failed until one succeeds. The reason for batching: an owner's
morning of small edits becomes one readable commit instead of thirty, and the agent's own commits,
which stage only their own paths, do not sweep the UI's edits in.

**Live updates.** The page follows the files. The server polls the modification time and size of
every markdown file at most once a second (only while a page is connected) and pushes the changed
paths over a server-sent event stream. Each page knows which paths it shows (a company page its
own folder, the lists the records, Today everything) and re-fetches itself only when one of them
changed, swapping in the new content if it differs and keeping the scroll position, open sections
and the focused field. While the owner is typing in a form, or a form is dirty, the swap is held and
a "changed on disk" notice offers to refresh. A hidden browser tab closes its stream (browsers allow
few connections per host) and refreshes when shown again; a page left open overnight refreshes on
the new day, since every due date moved. The owner can keep a record open while the agent works on
it.

**Finding things.** A jump box on every page (one key focuses it) matches organisation names and
slugs, accent- and case-insensitively, prefix matches first, open deals before others. The tables
filter and sort in the browser, with the state in the query string so a reload or a live refresh
keeps it; blanks sort last whatever the direction.

**Access** (*a preference*): the service listens on the loopback interface only, with no sign-in.
Reaching it from a phone or another machine goes through a private network and a second listener
with TLS and a sign-in (§13).

---

## 12. The daily briefing

A scheduled job on weekday mornings composes an email in two passes, **on purpose**:

1. **Computed, and authoritative.** The open deals in the UI's Today groups (overdue with how many
   days late, due today, this week, no next date), each with its next step and how many drafts its
   record holds; the pending invitations; every TODO marker, dated ones first; anything else the
   team tracks by date. Every item links to where the UI shows
   it, so a drafted follow-up is one tap from its Copy button.
2. **Judgement.** The ***judgement model*** gets the facts block, marked authoritative, and the
   records of the open deals (without long copied research sections) and the team's plan files.
   It writes a numbered list of three to seven actions for today, hardest deadline first, each
   opening with the organisation's name exactly as the facts write it, and two to four lines on
   what is drifting. Its prompt (Appendix H) explains the record conventions: what each stage
   means, that drafts are ready to paste, the cadence, and that a blank next date is a deliberate
   wait. Organisation names in its output are turned into links.

On Mondays (or on demand) a **weekly review** is added, computed from version control: stage moves
in the last seven days, open deals with no activity for fourteen days, the funnel (records per
stage), and prospects with a high-priority contact that nobody has approached.

The job reads the default branch as pushed, needs the full history (for the weekly review), and
takes secrets only from the environment (the model key, the mail password). Without a mail
password, or in dry-run mode, it prints the email instead of sending it, which is how it is tested.

---

## 13. Optional: the agent panel, and access from elsewhere

### The agent panel

A chat beside every page that runs the team's ***coding agent*** headless in the repository, with
its tools and the repository's instruction file, so the owner can say "draft a follow-up for this
one" while looking at the record. Its shape (Appendix I has the detail):

- **One agent process per turn**, in the repository, resuming the chat's session after the first
  turn. The chat's id is the agent's session id, so the same conversation can be continued in a
  terminal.
- **Context with each message**: a short block naming the page that is open, any text selected
  on it, and, once per chat, the output of `show` for the record on screen (or the due list on
  the Today page).
- **Images** pasted or dropped into the box are scaled to the model's limits and sent as images.
- **A turn ends when the agent's work ends**, not at its first result: if the agent started
  background work (sub-agents, long commands), the turn stays open until that work has reported,
  and the final reply is the one given after. Killing the agent process at its first result kills
  the background work with it.
- **A queue**: a message sent while a turn runs waits, shown above the box with a remove button,
  and goes when the turn ends, marked as written while the agent worked. A stopped or failed turn,
  or a service restart, holds the queue until the owner sends the next one by hand.
- **Waiting chats**: a chat waits for the owner when a tool call needs Allow or Deny, when its
  queue is held, or when it has replied and no open panel has shown the reply. Every page shows a
  count of waiting chats and a list to jump to them, and a browser tab whose own chat waits marks
  its title, so the tab strip shows where to go. Each browser tab keeps its own chat.
- **Tool calls fold**: each run of tool calls between the agent's messages is one row (how many
  steps, which tools, which failed or wait for an answer), opened on a click; a call waiting for
  Allow or Deny always stays in view.
- Transcripts live inside the version control directory, not in the working tree.
- **The service is not restarted by an agent working from the panel**: a restart ends the turn
  that asked for it.

**The fence.** Automatic approval modes approve too much on their own (one approved a recursive
delete in the home folder). The panel's sessions therefore get a pre-tool hook of their own, ahead
of any approval mode and any user-level allow rules: a tool call that stays inside the repository
and the system temporary folder is left to the normal approval mode; one that reaches outside it
(a path elsewhere, the network, a system command, a tool the hook does not know) is put to the
owner in the panel with Allow and Deny. The hook reads command lines; it does not see what a
script does once it runs, and it says so. Appendix I.4 has the rules that keep it from asking
about calls that never leave the repository.

### Access from other devices

The loopback listener needs no sign-in because nothing else can reach it. A second listener, bound
only to a private network's address (e.g. a VPN), serves the same app over TLS, and every page on it
needs a session from a **passkey** sign-in. The devices allowed are a committed list of public
credentials (a name, a credential id and a public key, a creation date); a page shows a new device
the entry to add, and the owner (or the agent, on the owner's word, after checking the name's
length, the encodings and the date) commits it. The enrolment page decides nothing and stores
nothing, so it can be open to anyone who reaches the private listener. The service validates the
list at start and refuses to start on a bad entry; it re-reads the list when it changes, and if the
list becomes invalid at runtime no session is valid until it is fixed (fail closed). Removing an
entry ends that device's sessions at once.

Sign-in challenges are single-use, held in memory for two minutes, and require user verification.
A session is a stateless signed cookie (credential id, expiry, and an HMAC over both; secure,
http-only, host-only) that is valid while the signature matches, the expiry is ahead and the
credential is still on the list. The signing key lives outside the repository with owner-only
permissions (the service refuses a key others can read), so sessions survive restarts and deleting
the key ends them all. Which listener a request came in on is decided by the socket, never by a
header. Two details keep the private listener up without attention: bind it with a flag that allows
binding an address not yet present (so it starts while the private network is down and answers once
it is up), and have the service exit cleanly when its certificate file changes, so the supervisor
restarts it with the renewed certificate.

---

## 14. Testing strategy

Most of this system is deterministic text processing, and it should be tested that way: the
default test run touches no network and no model, runs on a bare language runtime, and finishes in
seconds. The parts that are not deterministic (the judgement model, the agent runtime) stay behind
small ports and are faked.

### Unit tests (pure, no I/O)

- **Round trip**: every record in the repository parses and renders back to the same text (this
  doubles as a test of the data). A non-canonical header renders to the canonical one.
- **The grammar's errors** name their line: a line that is not `key: value`, a key given twice, a
  person not starting with `name`, a header never closed, `people:` with a value.
- **Values are literal**: `# not a comment`, quotes and colons survive a round trip.
- **Each validation rule**, one fabricated record per rule, including partial dates that are not
  real (`2026-02-30`) and a note dated tomorrow-plus-one.
- **Labels**: a bold lead-in, a heading directly above, a label scan that stops at a blank line or
  a fence; an unclosed fence is not a draft; an email draft splits into headers and body.
- **The operations**: setting and clearing fields; parking fills only what the change does not
  give, and clamps the month end; leaving `lost` clears the reason; notes go in date order and above
  entries of the same day; a note creates the Notes section if missing; a heading line in a note is
  refused; mark sent moves the draft with its lead-in and removes a heading that held only it;
  an invitation's note sets `requested` and the undated next step; accepting sets `connected`,
  makes the first message due and un-parks.
- **Markers**: lines that start with TODO and sentences that mention one; a wrapped TODO; FEEDBACK
  with a theme and its dated heading.
- **Due buckets** for fabricated records around a fixed "today", including the parked revisit
  window and an undated deal waiting on an invitation.

### Functional tests (temporary repository)

- **The command-line tool** end to end in a fresh temporary repository: create, set, log, mark
  sent by number and by label, record and accept an invitation, mark lost, show and due as JSON.
- **Refusal leaves the file untouched**: a bad enum, an unknown field, a multi-line value.
- **The hook reads the index**: a staged bad record fails the staged check while an unstaged fix
  sits in the working tree; the rollup is regenerated from the staged records.
- **History**: a record committed, reformatted and committed (no entry), a field changed (one
  entry), renamed with a rewrite (history follows), an uncommitted change (listed first). A
  backdated note does not make a deal look active.
- **Commit only your paths**: committing one record leaves another staged edit alone, and a failed
  commit unstages what it staged.
- **The briefing**, dry-run, with a fake model: the facts block is complete and linked, the model's
  output is placed after it, and names become links.

### Web tests

- Each page renders against a fixture repository.
- Every write path goes through the operations and returns the check's message on refusal.
- A save over a file changed since render is refused.
- The batch committer: one commit after the delay, the queue persisted across a simulated kill.
- The panel against a **fake agent runtime** (a small script that emits the runtime's event stream:
  a reply, a permission request, background work that reports late): the turn waits for the
  background work, the queue holds after a stop, a permission request reaches the page.
- The fence as a table of command lines and paths: inside, outside, and the false alarms of
  Appendix I.4.
- Sign-in: no session on the remote listener redirects to sign-in; the loopback listener needs
  none; a malformed allow-list entry fails at start.

### Acceptance: a real week

The proof is use. Import the real leads, let the agent work a few deals through the tool, use the
UI for a week, read every briefing, and fix what is awkward. The bugs that matter live in the seams:
a draft that pastes with broken lines, a note in the wrong place, a deal missing from Today, a
commit that swept in someone else's edit.

---

## 15. Lessons learned (worth not re-learning)

1. **Two stores synced both ways will drift.** A spreadsheet roster beside per-lead files, synced
   in both directions, needed repairs within days. One file per
   organisation, with everything else computed, ended it.
2. **Requiring a next date on every open deal produces invented dates.** Make the blank a
   deliberate, listed state instead.
3. **Strip the formatting the channel will mangle before it is pasted.** Wrapped lines become
   literal breaks; a long connection note is cut at the network's character cap. Format drafts for
   the paste, and check what can be checked.
4. **A hook that stages a whole folder commits half-finished work.** Stage only what the hook
   generated.
5. **Read history by meaning.** A text diff makes every reformat look like activity; a field-level
   comparison of parsed versions shows only what happened in the deal.
6. **A note written up late is not activity on its own date.** Count notes by the date they
   describe and commits only when they move a deal field, or a quiet deal looks alive.
7. **A pending invitation is neither due nor waiting.** It cannot be followed up, so it needs its
   own list; putting it under "no next step" or giving it a fake date both mislead the briefing.
8. **Models do not compute dates.** Give the judgement model the computed due list as authoritative
   facts and ask only for order and judgement; when it was asked to work out what is due, it
   invented deadlines.
9. **Explain the conventions to the model, or it misreads them.** Without being told that a blank
   date is a deliberate wait and that the cadence ends in parking, the briefing kept proposing a
   fourth follow-up and flagging deliberate waits as drift.
10. **Browser date inputs follow the browser's locale.** Use text fields with your own calendar if
    every date in the system is ISO.
11. **Parking for a year was too long.** Three months brought deals back while the contact still
    remembered the conversation. *(Tune to your sales cycle.)*
12. **Unknown keys must survive a write.** A renderer that writes only known fields deletes data
    on a typo; keep them and let the check complain.
13. **Automatic approval is not a fence.** An agent in auto-approval mode approved a recursive
    delete outside the repository. A pre-tool hook that asks about anything leaving the repository
    is the fence; an OS-level sandbox was tried and dropped because it let the temporary folder
    through anyway and left placeholder files in the repository that broke staging.
14. **A fence that cries wolf gets ignored.** The first version asked about `open(` in inline
    code, sed addresses like `/^## Notes/` and regex patterns, all read as paths outside the
    repository. A word counts as an absolute path only when its top folder exists, and a `(`
    straight after a name is a call, not a subshell.
15. **Do not end an agent turn at its first result.** A turn that started background work gets
    its first result while that work still runs; killing the process then killed the work, and on
    the next resume the runtime first closed an empty turn about it, which was taken for the
    reply. Follow the background work and end the turn when it has reported.
16. **One panel per tab, and a signal for what waits.** With several chats running, the owner
    lost track of which one needed an answer. Each tab keeps its own chat, and every tab shows
    which chats wait and why.
17. **Batch the UI's commits.** Thirty one-line commits from a morning in the UI bury the agent's
    meaningful commits in the history.
18. **Refuse a stale form rather than merge it.** The agent edits the record the owner has open.
    A form drawn before that edit would silently undo it; a digest of what the form was drawn from
    turns that into a refusal and a redraw. Drafts need their own digest, because their numbers
    shift after every send.
19. **Keep the core on the bare runtime.** The hook, CI and the scheduled briefing run where
    nothing is installed; only the web UI needs packages.
20. **One next step per deal, so guard it.** An invitation to a second person once replaced the
    deal's dated follow-up to the first, and the follow-up vanished from every list. A step that an
    operation sets as a side effect (the wait for an invitation) only fills an empty slot; it never
    overwrites a dated step that another thread set. (Parking is different: it ends the old step on
    purpose.) Found by building the system again from this
    document, which is a cheap way to find what a spec leaves wrong.

---

## 16. A phased way to build it

1. **Records and the check.** Convert the existing leads into records (one per organisation,
   merging duplicates, turning activity in old spreadsheet cells into dated notes marked as
   imported), write the parser, renderer and check, and add the hook. The agent can already work
   in the files safely.
2. **The command-line tool and the due list.** The operations and the reading commands. The agent
   now changes records through validation, and `due` answers "what is next".
3. **The briefing.** Computed facts first, emailed each morning; then the judgement model's list.
4. **The web UI, read-only.** Today, the board, the company page with Copy on each draft, history.
5. **The web UI, writing.** Mark sent, the next step, stage, people, through the operations;
   batch commits; live refresh.
6. **Polish and options.** Markers and the Feedback page, invitations, the agent panel with its
   fence, remote access with passkeys.

Use each phase for real before starting the next; the order of the later phases should follow what
the owner misses most.

---

## 17. Adaptation checklist (map these to your environment)

**Start by reading the environment, not assuming it.** Where are the leads now, and in how many
places? Which coding agent does the team use, and which instruction file does it read? Where can a
private repository live, and what runs scheduled jobs against it? Where can a small web service run
for the owner, and does the owner need it on a phone? **When a role is missing or a choice is open,
put the options to the user with a recommendation** (e.g. "there is no scheduler wired to the
repository; I can add a CI workflow on your remote, a cron entry on this machine, or skip the email
and show the briefing in the UI: which do you want?").

- ***Version control*** with a private remote, and the hook enabled in every clone.
- The **field set**: which firmographic labels matter for your market (size, location, ownership,
  the people you sell to, their tools, how they are doing), and which deal fields (value as a kind and
  as a number, contract dates).
- The **stages** of your motion, which of them are open, and the **lost reasons**.
- The **cadence** (follow-up days, when to park) and the **revisit** interval.
- The **channels** drafts go out on (email, a professional network, a chat tool), and their
  limits.
- The ***coding agent*** and its **instruction file** (Appendix K), plus the plan files it reads
  before drafting (the outreach playbook, the ideal customer profile).
- A place for the ***web UI*** to run as a service, and whether it needs remote access.
- A ***scheduler*** and a ***mail transport*** for the briefing, and a ***judgement model*** key.
- Optionally an ***agent runtime*** that can run headless with session resume and a pre-tool hook.
- Decisions: the batch commit delay, the quiet-deal threshold, how many days "soon" covers, who
  owns new deals by default.

*If you keep §2's invariants and fill in §17's roles, you will have rebuilt this system in your own
stack, whatever products you run.*

---

# Appendices: the implementable detail

These turn the essence into something an agent can implement almost verbatim. They are lifted
from a working implementation and kept tool-agnostic. Treat the **grammar, the rules and the
operations** as the interface, the **command contract** as exact for the acceptance kit in
[`context/`](context/) and renameable in your own build, and the **defaults** as starting values.

## Appendix A: The record grammar (exact)

```
record      := "---" NL header "---" NL body
header      := { blank | field | people }
field       := key ":" [ " " value ] NL          key = [a-z_]+ ; value = rest of line, trimmed
people      := "people:" NL { person }            "people:" takes no value
person      := "  - name:" [ " " value ] NL { "    " key ":" [ " " value ] NL }
body        := any text, verbatim (it starts on the line after the closing "---")
```

- The first line must be exactly `---`; the header ends at the next line that is exactly `---`.
  A header never closed is an error at line 1.
- Blank lines inside the header are ignored. A line that is neither a field nor, inside `people`,
  a person line ends the people list and must then be a field.
- Errors, each with its line number: a line that is not `key: value`; a key given twice; `people:`
  with a value; a person line before any `  - name:`; a person whose first key is not `name`; a
  person field given twice.
- Empty values are dropped on read (in fields and in people).
- **Render**: `---`; for each known field in schema order, `key: value` if non-empty, with the
  people block at the position of `people` in the order (the last field) as `people:` and each
  person as `  - name: <name>` followed by `    key: value` for its known fields in order, then
  its unknown fields in their original order; after the known fields, unknown header fields in
  their original order; `---`; then the body exactly. The rendered header ends with a newline, and
  the body follows it.
- **Body structure** (computed outside fenced blocks only):
  - A **fence** opens on a line that starts with three or more backticks; it closes on a line that
    starts with the same backticks and holds nothing else but backticks and spaces. The text after
    the opening backticks, trimmed, is the info string.
  - A **section** starts at a line beginning `## ` and runs to the next one.
  - A **note** is a `### ` line inside `## Notes` and the lines to the next `### ` or the section's
    end. Its heading matches `### (YYYY(-MM(-DD)?)?)(/D{1,2})? <separator> <title>`, where the
    separator is any run of spaces, dashes, commas or colons; the date is the first group.
  - A **draft** is a closed fence whose info string is `message`. Its **label** is found by
    scanning up from the fence past blank lines: a `### ` line there is the label (trailing `.` and
    `:` removed); otherwise, if the paragraph that ends there (scanning up to a blank line, a
    heading or a fence) starts with `**text**`, that paragraph is the draft's **lead-in** and the
    text, without trailing `.` and `:`, is the label. A plain paragraph above a draft is not a
    lead-in and stays where it is when the draft is sent. Drafts are numbered from 1 in file order. Each knows the `##` section and the
    nearest `###` heading it sits under.
  - An **email draft** is a draft whose first lines are `To:`, `Cc:`, `Bcc:` or `Subject:` lines
    (case-insensitive) followed by a blank line; the rest is its body.
  - A draft **greets** the first word after a greeting at the start of its body (`Hi`, `Hello`,
    `Dear`, and the equivalents in your languages; for an email, after the header lines); the
    **recipient** is the one person in the record whose first name is that word, or nobody if none
    or several match.

## Appendix B: A reference schema

Header fields, in canonical order:

| Field | Kind | Notes |
|---|---|---|
| `company` | text | required; the organisation's name |
| `stage` | enum | required; `prospect contact referred discovery demo proposal parked won lost` |
| `lost_reason` | enum | only with `lost`, and required with it: `no-budget no-need competitor timing ghosted other` |
| `priority` | enum | `1 2 3`, how likely the organisation is to buy, 1 best |
| `next_action` | text | one line |
| `next_date` | date | `YYYY-MM-DD` |
| `owner` | text | required unless `prospect` |
| `value` | enum | the kind of deal, e.g. `pilot paid unknown` |
| `value_eur` | number | a plain number (a currency sign, spaces and thousands commas are tolerated) |
| `start_date`, `renewal_date` | date | for won deals |
| `industry` | text | |
| `origin` | enum | which research round or list the record came from (your own values) |
| `source` | text | required; how the organisation came to be in the CRM |
| `scale`, `hq`, `ownership`, `tools`, `trajectory` | text | short firmographic labels; a long version belongs in the body |
| `people` | list | last |

Person fields, in order: `name` (first, required, unique in the record ignoring case), `title`,
`role` (`buyer champion user other unknown`), `thread` (`primary`: actually talking to them;
`bench`: in the account, not contacted), `priority` (`1 2 3`, how good a way in), `profile` (a URL),
`email` (an address only; caveats go in `note`), `requested` and `connected` (the invitation's
days), `in_role_since`, `note`. The person date fields take `YYYY`, `YYYY-MM` or `YYYY-MM-DD`.

Open stages: `contact referred discovery demo proposal`.

## Appendix C: Validation rules (the check, and every save)

For a record, report each of these as a problem:

1. The slug is not `^[a-z0-9]+(-[a-z0-9]+)*$`.
2. A header field not in the schema (it is kept on render).
3. `company`, `stage` or `source` missing.
4. An enum field with a value outside its list.
5. A stage other than `prospect` with no `owner`.
6. `lost` without `lost_reason`; `lost_reason` with any other stage.
7. A date field that is not `YYYY-MM-DD` or not a real date.
8. `value_eur` that is not a number after removing a currency sign, spaces and commas.
9. A person without a name; a name listed twice (ignoring case); an unknown person field; a person
   enum outside its list; a person date field that is not a real `YYYY`, `YYYY-MM` or
   `YYYY-MM-DD`; an `email` that is not address-shaped; a `profile` that does not start with `http`.
10. A fence never closed (reported at the line it opened).
11. A note heading with no date; a date that is not real; a date later than tomorrow.

Then, only if none of the above: the file's text differs from the record's canonical rendering
("not canonical: run fmt").

## Appendix D: The operations (exact semantics)

All dates given to an operation accept `YYYY-MM-DD` (a real date), `today`, `+N` (N days from
today) or empty (none). "Today" comes from one injectable clock.

- **save(record)**: run the check (rules 1 to 11); if any problem, refuse with them all; else write
  atomically (temporary file in the same folder, then rename, keeping the existing file's mode or
  giving a new file the usual readable mode).
- **set_fields(updates)**: if the update moves the stage to `parked` from another stage, add
  `next_action = Revisit` and `next_date = today + 3 months` (same day of month, clamped to the
  month's last day) for whichever of the two the update does not contain. Then for each key: it
  must be a schema field other than `people`; the value must be one line; a date field's value is
  resolved; an empty value removes the field. After all keys, if the stage is not `lost`, remove
  `lost_reason`. Returns the list of changes.
- **upsert_person(name, updates)**: find the person by name ignoring case, or append a new one; each
  key must be a person field; one-line values; empty removes; a name cannot be cleared.
- **remove_person(name)**: the person must exist.
- **add_note(date, title, body, raw=false)**: the date defaults to today; the title is one
  non-empty line; unless raw, each body line that is not already markdown (a bullet, a quote, a
  numbered item, a fence, a bold start, or an indented continuation) becomes `- <line>`, so a
  stray `## ...` line becomes a bullet; in raw mode a line that is a markdown heading is refused
  (it would end the note or the section). The entry
  `### <date> <title>` and its lines go into `## Notes` directly above the first existing entry
  whose date is the same or earlier (so newest first, and a later write on the same day goes on
  top); if there is none, at the end of the section after trimming trailing blank lines; if there
  is no Notes section, one is created at the top of the body.
- **mark_sent(n, date, title)**: draft `n` must exist. Remove from the body its lead-in paragraph
  (if the label came from one) or its `###` label heading (only if the next non-blank line after the
  fence is a heading or the end of the body), and the fence; collapse the doubled blank line this
  leaves. Then `add_note(date or today, title or "sent: <label>" or "sent: message <n>", body,
  raw=true)` where body is: `- Drafted under: <heading>` and a blank line (if the draft sat under a
  `###` heading different from its label), the lead-in lines and a blank line (if moved), and the
  draft's lines each prefixed `> ` (a blank line becomes `>`).
- **send_invitation(n, to, date)**: draft `n` must be a connection note (its label starts with
  "Connection note" or "Connection request", ignoring case); `to` is required; mark it sent; set
  the person's `requested` to the date, adding the person if new. If the record has no
  `next_date`, the command then sets `next_action = Send the first message once <first name>
  accepts` and leaves the date empty; a record with a dated next step keeps it. `--next` and
  `--due` given with the command override both.
- **accept_invitation(name, date)**: the person must have `requested` and no `connected`; set
  `connected`; add the note `<Name> accepted the connection request`; set `next_action = Send the
  first message to <first name>` and `next_date = date`; a record whose stage is not open
  (`parked` or `prospect`) goes to `contact`, getting the default owner and deal kind if it has
  none.
- **set_lost(reason, why, date)**: the reason must be in the list; set stage `lost` and the reason,
  clear the next step, add the note `marked lost: <reason>` with `why` as its body.
- **new(slug, name, fields)**: the slug must be valid and unused; the record gets `company`, then
  the fields with `stage` defaulting to `contact`; a stage other than `prospect` gets the default
  owner and deal kind unless given; the body is the skeleton `## Notes`, `## Draft outreach`,
  `## Context` with blank lines between.
- **commit(paths, message)**: stage exactly these paths and commit only them; if the commit fails,
  unstage them again (left staged, they would ride along in the next commit). A commit limited to
  paths runs the pre-commit hook on a temporary index, so a rollup the hook regenerates is
  committed while the real index keeps the old one (`git status` then shows the rollup as changed
  both ways). Regenerate the rollup first and include it in the paths, as the UI's batch does, or
  refresh its index entry after a successful commit.

## Appendix E: The command contract

The tool works on the repository it is run in (records under `companies/`). Changes are checked
before they are written and never committed by the tool. A refused change exits non-zero with the
reason and leaves every file byte-for-byte unchanged. `CRM_TODAY=YYYY-MM-DD` in the environment
replaces the clock; `CRM_OWNER` is the default owner of new deals.

```
crm ls [--all | --prospects | --closed | --stage S ...] [--q TEXT] [--json]
crm show <slug> [--full] [--json]
crm due [--days N] [--json]
crm find <text>
crm history <slug> [--json]
crm new <slug> --company NAME --source TEXT [--stage S] [--owner O] [--value V] [--industry I]
crm set <slug> key=value ...                 an empty value clears; dates take +N and today
crm person <slug> NAME [key=value ...] [--rm]
crm log <slug> TITLE [--body TEXT] [--date D] [--next ACTION] [--due D] [--stage S]
crm sent <slug> <n | start of label or text> [--date D] [--title T] [--to NAME] [--next ACTION] [--due D]
crm accepted <slug> NAME [--date D]
crm lost <slug> <reason> WHY [--date D]
crm check [--staged]                         exit 1 on any problem, printing each
crm fmt [<slug> ...]                         rewrite in canonical form
crm gen [--check] [--staged]                 write the rollup (pipeline.md); --check exits 1 if stale
crm serve                                    the web UI
```

`sent` picks a draft by its number from `show` or by a unique start of its label or text (ignoring
case); numbers shift after each `sent`. For a connection note, `--to` defaults to the draft's
recipient (Appendix A) and is required when there is none. For other drafts `--to` is an error.
`--to` and `accepted NAME` name a person by full name (ignoring case) or by a first name that
exactly one person in the record has. `ls` lists the open deals by default; `--prospects` the
prospects, `--closed` the won and lost, `--all` everything. `--days` sets both the "soon" window
and how far ahead a parked deal's revisit brings it back. `fmt` rewrites any record that parses,
problems and all (the check still reports them); a record that does not parse is reported, not
touched.

JSON shapes (extra keys are allowed):

```
show --json     {"slug", "fields": {header fields without people}, "people": [{person fields}],
                 "notes": [{"date", "title", "line"}],                  newest first, as in the file
                 "messages": [{"index", "label", "section", "heading", "text"}],
                 "sections": [titles], "comments": [text of HTML comments]}
due --json      {"overdue" | "today" | "soon" | "later" | "no_action":
                   [{"slug", "company", "stage", "next_action", "next_date"}],
                 "requests": [{"slug", "company", "stage", "name", "requested"}],
                 "todos": [{"source", "line", "text", "due"}]}            due is null when undated
history --json  [{"commit", "date", "subject", "author", "path",
                  "changes": [{"kind", "key", "old", "new"}]}]          newest first; "commit": "" when uncommitted
ls --json       [{"slug", <header fields>, "people": <count>}]           by next_date, blanks last, then name
```

`line` in a note is its 1-based line in the file. `kind` in a change is `created`, `field`,
`person`, `note` or `note-removed`; for `field`, `key` is the field and `old`/`new` its values; for
`note`, `key` is the date and `new` the title; for `created`, `new` is the stage.

## Appendix F: The views (exact)

**Buckets(today, days = 7)** over records where the stage is open, or the stage is `parked` and
`next_date` is on or before `today + days`:

```
no next_date             -> no_action, unless a person has requested and not connected (then omitted)
next_date <  today       -> overdue
next_date == today       -> today
next_date <= today+days  -> soon
otherwise                -> later
sort: overdue, today, soon, later by (next_date, name lowercased); no_action by name lowercased
```

**Requests**: for records whose stage is not `won` or `lost`, every person with `requested` and no
`connected`; sorted by (`requested`, organisation name, person name).

**TODO**: strip from the line a leading `<!--` and a trailing `-->`, then any run of `-`, `*`, `#`,
`>` and spaces, then a checkbox `[ ]`/`[x]`; it is a TODO if what is left starts with the word
`TODO`. Its due date is the first real date matching `\d{4}-\d{2}-\d{2}` on its first line (not on a
continuation line). Markers inside fenced blocks count too. Continuation: unless the
line is a heading or ends a comment, the following lines join it until a blank line, a line that
starts a new block (a bullet, a quote, a heading, a table row, a numbered item, a fence, `<!--`),
another TODO or FEEDBACK line, or (for a list item) a line not indented past the item's marker; a
line ending `-->` is the last. Files scanned: `*.md` and `*.txt`, skipping the version control
directory, CI and hook folders, the tool's code, templates, the instruction files that document the
markers, the generated rollup, and names starting with `_`.

**FEEDBACK**: the cleaned line (as for TODO) matches `FEEDBACK <theme>: <text>` with the theme
`[a-z][a-z0-9-]*`. The nearest markdown heading above it gives the occasion; if that heading starts
with a date (`YYYY`, `YYYY-MM` or `YYYY-MM-DD`), that is the feedback's date. Sorted newest first.

**Rollup** (`pipeline.md`):

```
# Pipeline

_Generated from companies/*/company.md by `crm gen`; do not edit._

**<open> open** · <deals> deals · <prospects> prospects[ · **€ <sum> pipeline** (<n> unsized)]

## <stage> (<count>)            for each stage after prospect that has records, in schema order
| Company | Next action | Due | € | Owner | Record |      lost: | Company | Reason | € | Record |
...                                                      rows by (no date last, next_date, name)
```

**Last activity**: the maximum of the record's note dates and the dates of commits whose changes
include `created` or a `field` change to `stage`, `lost_reason`, `next_action`, `next_date`,
`value`, `value_eur`, `owner`, `start_date` or `renewal_date`.

## Appendix G: History (exact)

```
revisions(path) = log --follow (rename threshold low, e.g. 25%) --name-status, newest first:
                  (commit, date, author, subject, path at that commit)
for each revision: state = parse(file at commit)     an unparseable version is skipped
                   (fields, people by name, notes as (date, title) pairs)
entry(n) = diff(state(n+1) or nothing, state(n))     created | field | person | note | note-removed
drop entries with no changes
if the working file exists and differs by meaning from the newest state:
    prepend {"commit": "", "date": today, "subject": "not committed yet", changes}
```

If the records were ever kept in an older format, `parse` should accept that too, so history runs
back past the migration.

## Appendix H: The briefing prompt (starting text)

System prompt for the ***judgement model*** (low temperature):

```
You are a sales chief-of-staff for <company>, <one line on what it sells and to whom>. Each weekday
morning you turn the pipeline into a short, decisive briefing the owner reads first thing.

The DATED FACTS block is computed and authoritative: never reorder its dates, invent due dates, or
claim something is due when the facts don't say so. It lists the open deals by next_date (Overdue,
Due today, This week) and No next date: a blank next_date on an open deal is a deliberate choice to
wait, so raise one only if its record gives a reason to pick it up again. A deal line ending in
'(N drafts)' has N messages drafted in its record, ready to paste. It also lists TODO markers from
the documents, with any date parsed out: treat each as a real task and fold the dated or urgent
ones into today's list. Mention any other dated item only if it is worth acting on this week.

How the records work. Stages: contact (a draft or a first touch, no conversation yet), referred
(the contact pointed at someone else, who has not engaged), discovery (a real conversation is
underway), demo, proposal, and parked (went quiet; next_date is when to revisit it, and it is in
the facts only once that is near: suggest a fresh first message, not a follow-up). People with
'thread: primary' are the ones actually being talked to. '## Notes' is the log, newest first; '>'
quotes are messages actually sent or received. '## Draft outreach' holds the messages not sent yet.
At stage contact the cadence is a first touch, a follow-up at +4 days, another at +10 days, then
the deal is parked: once the last follow-up has gone unanswered, say to park it rather than
suggesting another.

Your job is judgement: what to actually do today and in what order.

Output markdown, no preamble:
## Top to-dos today
A numbered list of 3-7 concrete actions, hardest deadline first. Each opens with the company's
name in bold, exactly as the facts write it, then the action and a one-line why; say when the
message is already drafted. Lead with overdue and due-today items.
## Heads-up
2-4 bullets on what is drifting: deals going quiet, cadences that have run out, anything worth a
nudge this week. Skip if nothing qualifies.

Be specific and brief. No filler, no restating the whole pipeline.
```

User message: `DATED FACTS (authoritative):` and the facts block, then `PIPELINE DETAIL (records +
plans):` and the open records (and parked ones due a revisit), each cut before any copied research
section, then the plan files.

## Appendix I: The agent panel (process model and fence)

**I.1 A turn.** Start the agent runtime in the repository root, headless, with streamed structured
input and output, the chat's id as its session id (and resume after the first turn), the model and
effort from configuration, the panel's own settings (which add the fence hook), and a
permission-prompt channel on stdio so a tool call the settings do not allow becomes a question in
the panel. Send the user message: the context block (I.2), the text, and any images (scaled to the
model's image limits). Read events until the turn is over (I.3). Record every event in the chat's
transcript inside the version control directory.

**I.2 The context block**, before the owner's text:

```
<crm-context>
<if queued: "The owner wrote this at HH:MM, while you were still on the message before; it waited.">
<which page is open: "the page of <organisation>, the <tab> tab, which shows companies/<slug>/<file>;
 the record is companies/<slug>/company.md and its folder also has <files>", or a one-line
 description of a list page, or the document's path>
<the selected text, quoted, if any>
<when the record on screen differs from the one last summarised in this chat: the output of
 `crm show <slug>`; on the Today page, the output of `crm due`>
</crm-context>
```

The panel's system prompt adds: the context block is not the owner's words; replies are rendered
as markdown and tool output is not seen by the owner; link records by repository-relative paths;
follow the repository's instruction file (the tool, the formatter and check, one commit per piece
of work, only your own paths); the fence exists, and a denied call is not retried another way;
never restart the web service; do not ask the owner questions while background work runs. The owner
can switch the context block off for a message.

**I.3 When a turn ends.** A result event ends the turn only when it answers this message and no
background work is running. Track background work from the runtime's task-change events; while any
runs, keep reading and show what the turn waits for ("waiting for 2 agents"). After a result with
nothing running, wait a few seconds (ten is enough) in case the runtime starts another turn by itself
because background work reported; after a result with work running, allow ten minutes of silence
before taking it as hung, unless a question waits for the owner. On resume, ignore a result for an
empty turn (zero turns) that only closes the previous turn's notices. When the turn is over, close
the agent's input, give it a few seconds to exit, then kill it. Stop sends a termination signal at
once. A turn that ends in an error, a stop, or a process exit without a result holds the queue.

**I.4 The fence** (a pre-tool hook given to the panel's sessions only; it runs before the approval
mode and before user-level rules and hooks). Its output is either nothing (leave the call to the
approval mode) or "ask" with a reason ("outside this repository: <why>"). **It fails closed**: any
error in the hook, including unreadable input, is an "ask".

```
roots = the repository, the system temporary folder, and the agent's own memory folder for this
        repository; "inside" is decided on the real path (symlinks and .. resolved, ~ and $HOME
        expanded, relative paths joined to the call's working directory)

file tools (read, write, edit, glob, grep, list): every path argument (default ".") must be inside;
  a glob pattern that starts with /, ~ or $, or climbs with .., is checked up to its first wildcard
shell commands: ask when
  - the call asks to run outside any sandbox, or its working directory is outside
  - a word names a path outside the roots: words split on whitespace, quotes, backticks and shell
    operators; a word counts if it starts with / ~ $HOME or contains a ".." segment; a trailing ":"
    or sentence-ending "." is stripped; /dev/null and the standard streams are harmless; a word
    starting with "/" counts only if its first path component exists on this machine (so a sed
    address "/^## Notes/" or a pattern "/quick check/" is not a path)
  - the command word of any segment is a reaching tool: privilege (sudo, su), services and logs
    (systemctl, journalctl), processes (kill), schedules (crontab), remote access and transfer
    (ssh, scp, rsync, curl, wget, nc), containers and clusters, code-host CLIs, package managers,
    mounts, editors and openers, the agent's own CLI, disk tools, account and key tools, detaching
    (nohup, setsid, screen, tmux), desktop notifications
  - git with a subcommand that talks to a remote or leaves the repository (push, pull, fetch,
    clone, remote, submodule, worktree, send-email, daemon, credential, archive) or changes global
    or system configuration
  segments: split on newline ; && || | & $( backtick ) { } and the keywords then/do/else; split on
    "(" only when it does not follow a name character (so open('x') inside `python3 -c "..."` is a
    call, while "(curl x)" and "<(curl a)" are subshells); the command word is the first word of a
    segment after VAR=value assignments, wrappers (env, time, nice, timeout, xargs, exec) and flags,
    so words inside inline code and here-documents are not taken for commands
other tools: tools that touch nothing themselves, or whose own calls come back through the hook
  (sub-agents, task tracking, web search and fetch, which the approval mode still sees), pass;
  any tool the hook does not know is asked about
```

The hook says what it cannot see: a script's own file access once it runs, paths built in
variables, deletions inside the repository (left to the approval mode). That is why the fence asks
about network and system tools by name, and why the owner reads what a script does before allowing
it. The temporary folder is inside on purpose, so a script can keep scratch files.

**I.5 Questions and answers.** With the permission channel on stdio, an "ask" arrives as a control
request for permission to use a tool; it becomes an entry with Allow and Deny and the reason. Allow
answers with the original input; Deny answers with a refusal message the agent sees ("declined in
the chat"). An answer to a question that has lapsed is refused. A turn never times out while a
question is open, and a denied or blocked call is not retried another way (the panel's system
prompt says so).

**I.6 State.** Each chat is one file (written atomically) inside the version control directory:
its id, title (the first line of its first message), timestamps, the model, the context key, whether
a turn is open, the queue, the hold reason, how many entries a panel has shown, and the entries.
Pasted images are stored content-addressed beside them (accepted by their magic bytes, a few
megabytes at most, a handful per message). A chat loaded with a turn marked open (the service
stopped mid-turn) gets a note that the turn was cut off, and a non-empty queue loaded without a hold
gets the hold "cut", so nothing starts by itself after a restart.

## Appendix J: Reference defaults

| Knob | Default | Why |
|---|---|---|
| first follow-up | +4 days | long enough not to nag, short enough to be remembered |
| second follow-up | +10 days | then park |
| revisit a parked deal | 3 months | the contact still remembers; a year was too long |
| parked deals back on the lists | 7 days before the revisit | time to draft a fresh first message |
| "soon" bucket | 7 days | one working week ahead |
| quiet deal | 14 days without activity | two follow-up cycles |
| UI batch commit | 15 minutes after the first queued edit | a morning's edits in one commit |
| panel background work presumed hung | 10 minutes silent after the result | long sub-agents report well inside it |
| notes shown by `show` | latest 6 (`--full` for all) | enough for the agent's context |
| briefing to-dos | 3 to 7 | a list someone finishes |
| session lifetime (remote sign-in) | 30 days | re-sign monthly on each device |

## Appendix K: The agent's instruction file (starting text)

Put this, adapted, in the file your coding agent reads at the start of each session in the
repository:

```
# <name> CRM

One record per organisation, companies/<slug>/company.md, edited through `crm` or directly, and
viewed by the owner in the web UI. The files are laid out for you, not to be read raw.

## The record
<the header example and the field list from Appendix B, with your stages and enums>
- Values are literal to the end of the line. Empty fields are left out. `crm fmt` rewrites headers
  in canonical order.
- ## Notes is newest first: `### YYYY-MM-DD what happened`, then bullets. `>` quotes are messages
  actually sent or received.
- Text to be pasted to a prospect goes in a ```message fence under ## Draft outreach, after a
  paragraph whose bold lead-in names it. One paragraph per line. An email is one fence: To:,
  Subject:, a blank line, the body.

## Working with the records
<the command contract from Appendix E>
- Use the CLI for structured changes: it validates before it writes. Edit prose directly; after a
  direct edit to a header, the notes or a fence, run `crm fmt <slug>` and `crm check`.
- Search before creating: `crm find <name>`.
- Commit after each piece of work: one commit per request, `<slug>: what changed`, staging only
  your own paths (the UI may have edits waiting for its batch commit).
- A record is never deleted: a dead deal is `crm lost` with a reason.
- After `crm sent`, set the follow-up: `--next "Follow up if no reply" --due +4`. Give `--due`
  whenever you give `--next` (or `--due ""` to clear it): a new action keeps the old date
  otherwise.
- A line starting with TODO (with an optional ISO date) is a task on the owner's Today page.
  A line `- FEEDBACK <theme>: the point` under a dated note is product feedback.

## Drafts
<your writing rules, and a pointer to the outreach plan file>

## Privacy
Records describe real people. Keep notes factual and professional, nothing you could not show the
person.
```

## Appendix L: A worked example record

A fictional organisation, mid-cadence:

````
---
company: Saltmarsh Logistics
stage: contact
priority: 2
next_action: Follow up with Ada if no reply
next_date: 2026-03-14
owner: alex
value: pilot
industry: logistics
source: Met at a regional logistics fair (2026-02)
scale: about 400 staff
hq: Harbourtown
people:
  - name: Ada Fernhill
    title: Head of Operations
    role: buyer
    thread: primary
    priority: 1
    email: ada.fernhill@saltmarsh.example
  - name: Ravi Okafor
    title: IT Manager
    role: user
    thread: bench
---

## Notes

### 2026-03-10 sent: Opener, the first
> Hi Ada,
>
> Thanks for the chat at the fair about dispatch plans on paper. ...

### 2026-02-21 Met Ada at the logistics fair
- Runs dispatch for three depots; paper plans, re-keyed into the ERP.
- Asked for something to read after the fair.

## Draft outreach

**Follow-up, +4 days (if quiet):**

```message
Hi Ada,

One more thought on the paper dispatch plans: ...

Shall we talk next week?
```

## Context

Three depots, one ERP, dispatch planned by hand each evening.
<!-- TODO 2026-03-20 check whether Ravi owns the ERP integration -->
````

`crm due` with `CRM_TODAY=2026-03-14` lists it under *today*; `crm sent saltmarsh-logistics
"Follow-up" --next "Park if no reply" --due +6` moves the follow-up into a note dated 2026-03-14
and sets the next step to 2026-03-20.
