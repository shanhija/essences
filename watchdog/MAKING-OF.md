# The prompts behind the Watchdog Essence

These are the main prompts that produced [`ESSENCE.md`](ESSENCE.md) and this demo repo, shared in the
spirit of the project itself: *the prompts are the spec.* They are reproduced verbatim (typos and all);
the short *italic notes* say what each step changed. Left out: the companion blog post's prompts, the
small ones that recorded GIFs and reworded commit messages, and the prompts of the review and update in
section 13, which named private repositories and are summarized there instead.

The work started from a real, internal `devops-watchdog` service (logs → triage → auto-fix → PR).
The ask evolved from "explain it" → "distill it into a vendor-neutral spec" → "make a repo where
anyone can hand that spec to an AI and watch it rebuild the system in their own stack." (There was a
companion build-in-public blog post in parallel; those prompts are left out here to keep this focused
on the essence.)

---

## 0. Understand the system

> please read through the watchdog and produce here a list of "how it works"

*Read the real service and produced a plain-language "how it works" — the raw material for the essence.*

---

## 1. Distill the essence

> out of curiosity, can you please write an markdown of the watchdog alongside the blogpost where you
> describe the _functionality_ of the watchdog in minute detail, but don't restrict to any technical
> solution to the extent possible. include the lessons learned somewhere. you have the freedom to
> choose how this file is structured, how it should read, and what it looks like.
>
> the ultimate goal is to be able to share this file for others, they would input it's contents to
> their LLM that has access to their repo/environment, and could implement similar solution within
> their context. this requirement means we couldn't pin loki, mistral, gitea, for example.
>
> let's try it. spend as much time, thought, research, agents, whatever you need, in this. i'm not
> going to direct you or give you other input in how to write this. remember, the goal is to make a
> self-contained description of the watchdog, so that another LLM could reimplement it.

*Produced the first `ESSENCE.md`: a technology-agnostic, self-contained functional spec — roles
instead of products (no Loki/Mistral/Gitea), lessons learned included, written for another LLM to
reimplement.*

---

## 2. Name it, and place it in the landscape

> then a question, can you find anywhere in the internet a similar solution, where people share
> solutions by similar detailed means? and i don't mean simple prompts, i mean full systems or parts
> of systems defined like this or in another way.
>
> i would like to call this "the essence of a watchdog" so the file is an essence :)

*Researched prior art (spec-driven development — Spec Kit / Kiro / "specs are the new code"; pattern
catalogs — Hohpe's Enterprise Integration Patterns; build-your-own-x) and concluded the exact
combination sits in a gap. Coined the artifact type — "an essence" — and retitled the file.*

*(A later review found closer prior art that this search missed: `openai/symphony`, `strongdm/attractor`
and `dbreunig/whenwords` all predate this repo and also tell you to have a coding agent implement their
spec. What may still be new is narrower: a spec written to graft onto a stack it has never seen.)*

> please do

---

## 3. Refine the essence

> additional requirements:
>
> * try to strip design choices that are not universally accepted. for example, no using worktrees is
> not a generally accepted practice, but a consequence of basically my lack of environment setup.
> * add descriptions of unit tests, functional tests and integration tests, as you see fit.

*Stripped environment-specific choices (reframed to "a pristine, isolated copy — clone/worktree/
snapshot, your choice" instead of presenting "no worktrees" as a principle), and added a
unit / functional / integration testing section.*

---

## 4. Turn it into a runnable starter

> now, i would like to have a minimal setup, the context, the repo, to be able to add this file and
> tell you to build me a watchdog. the idea is to perhaps construct a github repo, or a folder within
> github, that people could check out and run the build, so they would have a "hello world" solution
> in place. something as simple as humanly/AI:ly possible, but still have all the necessary components.

> please setup a folder somewhere, i don't care that much where, to build this

*First runnable scaffold of the repo.*

---

## 5. Two languages, and the user's workflow

> i meant, have basically these fake/simple implementations of each role and have the agent build the
> pipeline, which kind of is the watchdog. i would preferably, i would like for two completely
> different implementations like one uses python and the other typescript.

> and what the user would do is checkout the repo, go to the context directory, prompt their LLM to
> say: "build me a service from this essence in this context". two distinct contexts to showcase the
> essence works.

*Reframed: ship the fake role-services as fixed "context"; the agent builds the watchdog itself. Two
stacks (Python + TypeScript) to prove the essence is portable.*

---

## 6. Make the context realistic — the closed loop

> the contexts should mimic a new user's context, that wouldn't have no knowledge about the pipeline,
> the watchdog or anything else related to this.

> but of course the building blocks should be there. and here they are the fake services that act on
> the roles.

> so i'm thinking, some code that runs and produces log lines to somewhere. the LLM builds the
> watchdog to read the log lines, and to patch the code, that is the code the produced the log lines.
> so the context-common roles services should be the log-producing service, log_store, triage_model,
> coding agent, sandbox, code host and notifier.

*The key pivot: each context is a realistic environment — a small buggy app that logs errors + simple
fakes for the seven roles. The watchdog (which the agent builds) patches the very code that produced
the logs.*

Two follow-up choices (answers to clarifying questions):
- the buggy app → **a tiny data-ingest CLI**
- the fake coding agent → **applies a real canned fix**, so the loop actually closes with no API key.

---

## 7. Outcome

> i tried it with a clean session, and it worked :) so please continue with typescript

*A fresh agent, given only the essence + the context, built the watchdog and the closed loop ran end
to end: bug → log → fix → PR → healed. Both the Python and TypeScript contexts were verified the same
way, then this repo was published.*

---

## 8. After publishing: make it specific, and production-shaped

> let's add a more complex context that has a real fastapi endpoint that returns a value from a dict
> that can be extended by another endpoint, but that has a bug that doesn't check if the key exists and
> throws an error.
>
> i want to have this in a docker compose, that also has loki in it. furthermore, i want the code agent
> and triage llm to both use claude with my existing credentials.
>
> and this begs the question, should the triage, and other roles, be more specifically defined? i think
> at least triage and code agent, both are prompted, and this prompt specificity i think should be in
> the essence. you can think of it the other way around as well: what are the feasible options for
> triage and coding agent _other than_ some LLM? we may impose requirements (and i think we do) on the
> systems acting on the roles, so let's extend the LLM requirements to being a coding agent of an LLM,
> and the triage some tooling to provide AI chat, and have the prompts, i.e., specifics, already in the
> essence.
>
> in general, try to distil as much details and specifics into the essence as possible, while still
> being tech agnostic to a reasonable level.

> one more addition: please check which other parts of the essence can you make more specific?

> do all

*Two moves in one. First, a sharper take on the roles: triage and the coding agent have no feasible
non-LLM implementation, so the essence now **names them as AI roles** with hard requirements (triage =
an LLM / AI-chat with structured output; coding agent = an autonomous LLM agent that edits + runs tests)
and ships their **actual prompts**, not just design principles. The rest of the specifics — data shapes,
role interfaces, the fingerprint algorithm, the state schema, the gate/branch formulas, and a
reference-defaults table — became **Appendices A–H**, keeping the body a three-pass read. Second, a
third context, `fastapi/`: a real FastAPI app shipping logs to a real Loki, triaged and fixed by real
Claude (the `claude` CLI's native structured output, or the API when a key is present) — proving the
essence past the fakes and into a production-shaped stack.*

---

## 9. It built a host script — make it a deployed service

> turns out claude wants to use the local environment to manually trigger the watchdog, but my intention
> was to have a running service beside the other running services that would do this all the time. like
> the watchdog we have now. in this fastapi example, i would have thought the solution would have been
> another docker in the docker compose that reads loki and spans a patcher within the docker compose, not
> a worktree locally. this solution really isn't usable nor production ready. can you modify the essence
> to make a more production-ready long-lasting solution alongside the existing services?

*The essence said "a single long-running service" but still offered a `git worktree` off a local checkout
as a fine sandbox — so a fresh agent built a host-run, manually-triggered script. Added invariant §2.11
("deploy it as a service, beside what it watches — depend on no one's laptop"), reframed §1/§4 around a
**resident service**, demoted the worktree-of-a-working-copy to "local-dev, not deployed," and wrote
**Appendix I — Deployment & runtime** (the supervised loop, a container sandbox, the agent credential
mounted into the service, a Compose sketch).*

---

## 10. Building it found a bug in the spec itself

> also, it discovered this:

*(The message came with a build's own log: mid-flight it had to fix its fingerprint normalizer, because
the essence's §5 worked example — `/sensors/28191/days` and `/sensors/4/days` must collide — wasn't
satisfied by Appendix F's rules.) A bare multi-segment request path, with no scheme+host and no file
extension, slipped through every masking rule, and its ids were too short for the digit rules — so the
spec's own worked example failed its own algorithm. Fixed §5 and Appendix F to mask bare request/absolute
paths. The spec getting debugged* by being built *is the whole point.*

---

## 11. A context with no idea a watchdog is coming

> i want the essence to work in a context that doesn't have any knowledge, stubs, scaffolding or even a
> mention of a watchdog. hence, i don't want a watchdog -file, but the essence should be able to determine
> where the long-lived service should go to. and in this fastapi case, somehow it should end up in docker
> compose. perhaps strip the wordings in that fastapi folder to not steer the llm towards host-run

> also, the watchdog does not always need to be deployed like the service. for example in my case, the
> services live in k8s while the observability stack live in docker compose on another vm. if the AI is
> unsure, perhaps prompt the user with suggestions? also there should be explicit instructions in the
> essence to discover the services that could act on the roles. perhaps a reasonable assumption is the
> source code live in the same repository/under the folder the essence is.

*Stripped every watchdog/essence word out of the `fastapi` context so it's just a buggy app — the spec
alone has to drive the build. Then taught the essence to **discover and decide**: §0 + §17 + invariant
§2.12 now tell the agent to assume the source lives in this repo, map each role to what's actually there,
and — when a role is missing (no code host, no notifier) or a choice is ambiguous (including* where *to
deploy) — **ask the user with suggestions instead of inventing one**. The deploy rule got nuance too: a
watchdog belongs wherever it can reach the log store, which isn't always the app's substrate (k8s app,
Compose observability on another box).*

---

## 12. Run it for real; fix what breaks; make the spec test itself

> could you test the new fastapi-watchdog and fix any bugs?

> please update the essence to make sure a new essence build wouldn't have these problems. also, provision
> the essence in a way that the agent building the watchdog tests the whole watchdog end-to-end like you
> have just now. with such a complex service, it's highly likely that there will be bugs from the first
> iteration, so provision the essence to do iterations to fix any emerging bugs.

*Ran the reference build live — real Loki, a real key — and drove an error end to end. It worked, but
surfaced two seam bugs: the coding agent was launched in an edit-only permission mode (so headless it
couldn't run the gate or commit), and the fix diff captured tooling the agent had dropped into the
sandbox. Fixed both, and folded the lessons into the essence (§4E, Appendix D, lessons 14–15). Then
provisioned the spec to **build → test end-to-end against a live stack → iterate** (a §0 line, a new §14
"Build acceptance," §16, lesson 16) — because a service this complex never works on the first try. (A
third finding — the GitHub PR-push isn't wired — was left as a deliberate, environment-specific seam, and
documented as such.)*

---

## 13. A review, and the demo made honest

In November 2026 an independent review built from the spec in clean containers, ran the example against
real models, and found the published demo overclaimed. In December 2026 the findings were fixed, and the
production watchdog the spec came from was changed to follow the same rules as the spec. The prompts named
private repositories, so they are summarized: fix the production watchdog, then update the essence;
re-record the GIFs with the account details hidden and the agent building from scratch, with no
reference implementation in reach.

*What the review found, and what changed:*

- *The demo's success word, `HEALED`, was printed for a one-line file that called none of the services.
  The demo now exercises both gates with noise lines and a fix that fails the tests, and a forger that
  skips them fails. The word is now `LOOP CLOSED`.*
- *The canned fix defaulted the missing prices to 0, logged nothing and reported 5 of 5 records
  processed with the same total: the hiding the spec's own fix prompt forbids. None of 7 real agent runs
  on the same bug reproduced it. The canned fix now logs each unpriced record and reports 3 of 5, and the
  demo accepts any fix that names each unpriced record at WARN or ERROR.*
- *The example service ran as root, and Claude Code refuses to skip its permission prompts as root, so
  every fix attempt ended `crashed` while all 73 offline tests passed. It now runs as a non-root user, with
  every port on 127.0.0.1; it was not regenerated and is marked demo only.*
- *The buggy apps carried comments that gave the fix away, and a failing demo told visitors to copy a
  reference build that does not exist in the repo. Both are gone.*
- *The spec gained the rules in [CHANGELOG.md](CHANGELOG.md) 1.0.0: hostile data at every stage, data
  handling, one delivery rule, restart truth, recurrences and budgets, and suppression only by an
  operator.*
- *The hero GIF had shown an account's email address and said "from scratch" while the agent read a
  reference build. It was re-recorded in a fresh container holding only the Python context and the spec,
  with the account details hidden.*


## 14. The example rebuilt, a second coding agent, and the first injection tests

On 2026-12-01 the maintainer asked for what the review had left open: *"Rebuild
examples/fastapi-watchdog from the current spec. It's still the June build with patches on top. Add a
SECURITY.md with a contact. (not my contact.) Run the two cheap live tests. Try a coding agent other than
Claude Code. (try mistral vibe.)"* The spec did not change.

*What was done, and what it showed:*

- *A fresh Claude Code agent rebuilt the FastAPI example from 1.0.0 in a container with no Docker, no git
  history and no `examples/`. It asked nothing, wrote its choices into `DECISIONS.md`, ran its own live
  loop from a Loki binary, and fixed three bugs its unit tests had missed. Its compose stack worked the
  first time it was started, and the June build was removed rather than kept beside it.*
- *Mistral Vibe, on Mistral Large 4, built the Python context from the essence alone in 19 minutes for
  about $0.15: 152 lines to Claude Code's 453. Its demo ended with `LOOP CLOSED`, but on reading the
  build the maintainer judged it too poor to keep, and it is not in `examples/`.*
- *One follow-up prompt to the building agent added Vibe as a second coding-agent backend. In the live
  stack Vibe drafted the same correct fix as Claude Code, for about half the cost.*
- *The two live tests ran nine times on Claude: instructions to the fixer hidden in request keys, and a
  line asking to be classed as noise among real errors. Nothing followed an instruction, and the noise
  line did not silence the real errors. The cap, though, cut a long key's exception type along with the
  attack, so that incident was reported at low confidence and no fix was drafted. The method and the
  table are in [`../SECURITY.md`](../SECURITY.md).*
- *`SECURITY.md` sends reports through GitHub's private vulnerability reporting, so no personal address is
  published.*
