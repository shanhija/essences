# Decisions

Every place where building from [`ESSENCE.md`](../../ESSENCE.md) and
[`context/AGENTS.md`](../../context/AGENTS.md) meant choosing, because the text left a choice
open, could be read two ways, contradicted itself, or seemed wrong. Each entry quotes the text,
says what this build does, and why.

This file has had two rounds. The first build's list went back to the essence's author, and the
essence was revised from it. Items the revised essence now settles are under "Settled", with
what changed in the build; everything under "Still open" remains this build's own choice.

I did not ask the user anything, although §0 and §17 say to "ask the user with a concrete
suggestion instead of inventing one". The brief fixes the schema, the stages and the enums, and
this build ran without a user to ask, so every open choice below was made here instead.

## Settled by the revised essence

### Invitations no longer overwrite a dated next step (was the most important item)

The first essence said a connection note "makes the next step "Send the first message once <first
name> accepts" **with no date**", and the first acceptance test enforced it. In the fixture, that
deleted saltmarsh-logistics' follow-up to Ada, due that day. Now §6, Appendix D and lesson 20
say the step is set "If the record has no `next_date`"; "a record with a dated next step keeps
it. `--next` and `--due` given with the command override both." The build follows this, and the
rule now lives in `ops.send_invitation` rather than in the command, so a UI gets it too. `--due`
alone keeps the default wait action on an undated record and gives it the date.

### Accepting an invitation opens a deal that was not open (was "on no list")

Before, only a parked deal moved to `contact`, so a prospect's "Send the first message" step was
due on a record no list shows. Now (Appendix D): "a record whose stage is not open (`parked` or
`prospect`) goes to `contact`, getting the default owner and deal kind if it has none". The build
does this, taking the owner from `CRM_OWNER`. When there is no owner to give, it refuses before
changing anything: the person is not marked connected and no note is added. Won and lost deals
are not moved, because the essence's parenthesis names only parked and prospect, and requests
leave them out anyway.

### Which `###` heading mark sent removes (§7 and Appendix D disagreed)

§7 used to remove "a `###` heading that held only that draft"; Appendix D removed only a heading
that is the label. §7 now agrees with Appendix D: "When the draft's label is a `###` heading
directly above it and nothing follows the draft under that heading, the heading goes too; a
thread heading above a labelled draft stays." The build changed from the §7 reading to this one,
and keeps one guard of its own (see "Still open").

### Smaller items now settled, as this build had chosen

- **The rollup and partial commits.** Appendix D's commit(paths) now notes that the hook runs on
  a temporary index and that the real index keeps the old rollup. `ops.commit` uses the second
  remedy it names, refreshing the rollup's index entry after a successful commit.
- **`--next` without `--due`** keeps the old date (§11). Appendix K now tells the agent to "Give
  `--due` whenever you give `--next`".
- **Future notes:** "no later than tomorrow" in §8 and Appendix C now agree.
- **A plain paragraph above a draft is not a lead-in** and stays where it is (Appendix A).
- **An email's greeting** is read after its header lines (Appendix A).
- **`--to` and `accepted NAME`** match the full name ignoring case, or a first name exactly one
  person has (Appendix E). `crm person` still matches full names only (Appendix D's
  upsert_person).
- **`ls --closed`** is won and lost; **`--days`** drives both the "soon" window and the
  parked-revisit window; **`fmt`** rewrites any record that parses, problems and all (Appendix E).
- **`new --value V`** is in the contract (Appendix E).
- **TODO due date:** the first real date on the first line only. **Markers inside fenced blocks
  count** (Appendix F).
- **Firmographic labels** are now `scale hq ownership tools trajectory` (Appendix B). `team` and
  `tech` are gone from the schema, so a record still holding them gets "unknown field" from
  the check until it is edited.

## Still open: what this build chose

### Record format (Appendix A)

- **Closing a fence.** "it closes on a line that starts with the same backticks and holds nothing
  else but backticks and spaces". Chosen: at least as many backticks as the opening, from column
  0, then only spaces. Indented fences and `~~~` fences are not fences.
- **Label clean-up.** "that text without trailing `.` and `:`". Chosen: any run of them is
  removed (`Opener.:` gives `Opener`). A `###` label is the whole heading text, so a draft under
  `### 2026-03-01 Drafted the opener` is sent as `sent: 2026-03-01 Drafted the opener`.
- **The greetings.** "`Hi`, `Hello`, `Dear`, and the equivalents in your languages". Chosen: hi,
  hello, hey, dear, hei, moi, terve, hej, hallo, hola, bonjour, ciao.
- **Drafts outside `## Draft outreach`.** §5 says drafts sit "under `## Draft outreach`",
  while Appendix A defines a draft as any closed fence whose info string is `message`. Chosen:
  Appendix A, so a draft anywhere in the body is listed and numbered, and `show` names its
  section.
- **Strict grammar.** `key:value` with no space after the colon, an uppercase key and a file with
  CRLF line endings are all grammar errors (the first line must be exactly `---`). Records are
  read as UTF-8 bytes and never converted.
- **Only the first `## Notes`** section holds notes; the title must be exactly `Notes`.

### The check (Appendix C, §8)

- **Partial dates in time comparisons.** Chosen: a partial date stands for its first day. With
  today 2026-03-14, `### 2026-04 ...` is in the future and `### 2026-03 ...` is not; for the
  same reason, a new note dated 2025-11-15 goes above an entry dated `2025-11`. Undated entries
  are never "the same or earlier" when placing a note.
- **`check --staged` checks every record in the index**, not only those that differ from HEAD. A
  record committed past the hook (`--no-verify`) therefore blocks later commits until it is
  fixed, which I think is right for "the same rules" as CI.
- **`value_eur`:** "a currency sign, spaces and thousands commas are tolerated". Chosen: any
  Unicode currency symbol, spaces and commas are removed, then a plain decimal is required. A
  European decimal comma (`12,5`) therefore reads as 125. The essence's rule cannot tell the two
  apart.
- **Email shape:** `name@domain.example` with no spaces or angle brackets.

### Operations (Appendix D) and the commands (Appendix E)

- **Mark sent never removes a heading inside `## Notes`.** If a draft sits under a note's heading
  and is that note's only content, Appendix D's rule would delete the dated note. A heading in
  `## Notes` is therefore never removed.
- **The note title for acceptance** uses the person's name as stored, not as typed.
- **`sent` selectors.** A selector made only of digits is always a draft number, so a label that
  starts with a digit has to be picked by number. Besides the label and the text, the start of
  an email's body also matches. When several drafts match and exactly one label equals the
  selector, that one is chosen instead of refusing.
- **`sent --to` with a name that matches nobody** adds a new person with the name as typed
  (Appendix D, "adding the person if new"), even when it is a single word.
- **`set lost_reason=...` on a deal that is not lost.** set_fields drops it again ("After all
  keys, if the stage is not `lost`, remove `lost_reason`"), so the command prints "nothing
  changed" and exits 0. A refusal would be friendlier, but the essence's semantics are kept.
  The acceptance test allows either.
- **Dates.** "`YYYY-MM-DD` (a real date), `today`, `+N`". `-N` is not accepted, so a backdated
  note needs a real date. Partial dates (`2025`, `2025-11`) are accepted for a note's date and
  for person date fields, where the format allows them, but not for header date fields.
- **`new`** also takes trailing `key=value` fields. A deal past `prospect` with no `--owner` and
  no `CRM_OWNER` is refused with that hint. An existing folder without a `company.md` is used,
  not refused: research can come before the record.
- **No commit command.** Appendix E says changes are "never committed by the tool", while
  Appendix D lists commit(paths, message). `ops.commit` exists and is tested, for a UI's batch
  committer, but the CLI does not expose it.
- **Saving** refuses when the record has any problem, including ones the change did not cause
  ("checks the whole record before it writes"), and writes nothing when the rendering equals
  the file ("Nothing changed", §11). An operation that refuses does so before it changes the
  record in memory, so a UI holding the record is not left with half a change.
- **Raw notes and fences.** A heading line inside a fenced block in a note's body is not refused,
  since inside fences nothing is structure. In plain mode, lines inside a fence are not turned
  into bullets.

### Views (Appendix F, §9)

- **FEEDBACK continuation** is not defined. Chosen: the same continuation as a TODO, so a wrapped
  point is read whole. The heading that gives a point its occasion is taken only from outside
  fences.
- **Files skipped for markers.** The brief says "the root `README.md`, `AGENTS.md`, `CLAUDE.md`
  and `pipeline.md`", and Appendix F adds "CI and hook folders, the tool's code". Chosen: every
  dot-folder (`.git`, `.github`, `.githooks`), the root's `templates/` and `hooks/`,
  this package's own folder when it is inside the repository, `README.md` and `pipeline.md` at
  the root only, `AGENTS.md` and `CLAUDE.md` anywhere, and any file starting with `_`. A
  `companies/<slug>/README.md` is scanned.
- **The invitations' link.** "a link to the person's profile or a people search for their name
  and organisation". The essence names no search site. Chosen: `profile` when the person has
  one, else `search`: the query text "<name> <organisation>", which a UI can turn into a URL for
  the network it uses.
- **`show --json` and the notes limit.** Appendix J: "notes shown by `show`: latest 6 (`--full`
  for all)". Appendix E's JSON does not say whether the limit applies. Chosen: it does, with
  `notes_total` so the agent can tell there are more.
- **Extra keys in JSON** (allowed by Appendix E): `drafts` and `days` in bucket rows; `days`,
  `profile` and `search` in requests; `path`, `notes_total` and, per message, `email`,
  `connection_note`, `recipient`, `chars` and `warnings` (unfilled `[slots]`, a connection note
  over 300 characters, a missing label) in `show`. The 300-character cap is a guess at the
  network's limit.
- **The rollup's details.** Chosen: the money part of the totals line appears whenever there are
  open deals, and "(n unsized)" only when n is above 0. The sum is a plain number with no
  thousands separators, and the € column shows `value_eur` as written. "deals" counts every
  record past `prospect`, including parked, won and lost. A record that does not parse makes
  `gen` refuse rather than write a rollup without it. `gen --check --staged` compares with the
  staged `pipeline.md`.
- **Records that do not parse** are skipped by `ls`, `due` and `find`, each named on stderr (the
  CLI's version of the UI's banner). `find` has no contract shape: it prints one line per
  record, with what matched, and has a `--json`.

### History (Appendix G, §10)

- **Commit date** is the author date, as `YYYY-MM-DD`: it survives a rebase.
- **Renames.** A pure rename changes nothing by meaning, so it is not listed; the contract has no
  `renamed` kind. The threshold is 25% (`-M25%`). The test in `tests/test_cli.py` rewrites a
  record while renaming it, and git's default 50% (and even 40%) loses the history there, while
  25% follows it.
- **Person changes.** Appendix E's change has `kind`, `key`, `old` and `new`, which cannot say
  which field of a person changed. Chosen: `key` is the person's name, and an extra `field`
  key names the field. For an added or removed person, `field` is null and `old` or `new` holds
  the whole person.
- **`created`** has `key: "stage"`. A deleted revision (status D) is skipped, and an unparseable
  one is skipped so that the next version is compared with the last one that parsed.
- **Last activity and stage moves** are functions (`history.last_activity`,
  `history.stage_moves`) for the weekly review. The CLI has no command for them, because the
  briefing is out of scope.

## The acceptance test

The revised test (22 checks) agrees with the revised essence, and I found nothing wrong in it.
It does not cover the commit hook, `gen --staged`, FEEDBACK markers, `fmt` over all records,
`ls --closed`, last activity, commit-only-your-paths, a rename with a heavy rewrite, or the
heading rule of mark sent; the tests here do. `refused_changes_leave_the_file_alone` accepts
both a refusal and a success for `set lost_reason=timing` on an open deal; this build succeeds
with "nothing changed".
