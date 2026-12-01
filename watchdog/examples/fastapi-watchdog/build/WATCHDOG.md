# watchdog — first-line incident response for kvstore

A resident service, deployed beside kvstore in `docker-compose.yml`. It polls Loki for kvstore's
error lines and dedups them. It asks a model to cluster them into **incidents**, and for actionable ones
drafts a **small, tested fix** in a throwaway sandbox. Each incident gets **one report**. When enabled, it
also opens a **pull request into the review branch**. A human merges every fix; nothing touches production.

Built from [`ESSENCE.md`](ESSENCE.md). The choices made where the essence says "ask the user"
are in [`DECISIONS.md`](DECISIONS.md).

## Roles → what fills them here

| Role (ESSENCE §3) | Here | Code |
|---|---|---|
| Log store | Loki `query_range`, rule `{service="kvstore",level=~"ERROR\|CRITICAL"}` | `watchdog/logstore.py` |
| Datastore | SQLite (WAL) on the `/data` volume: `log_lines`, `incidents`, `known_noop_patterns`, `tailer_progress` (+ `budget_counters`, `meta`) | `watchdog/store.py` |
| Triage model | Claude via the Claude Code CLI with `--json-schema` (default), or the Messages API with a forced tool call (`WATCHDOG_TRIAGE_BACKEND=anthropic`) | `watchdog/llm.py`, `watchdog/triage.py` |
| Coding agent | Claude Code CLI by default: headless, `--dangerously-skip-permissions` **inside the sandbox only**, bounded by turns and wall clock. Alternatively Mistral Vibe (`WATCHDOG_AGENT_BACKEND=vibe`, see below) | `watchdog/agent.py`, `watchdog/agent_vibe.py` |
| Sandbox | A fresh clone of the production branch (or a copy of the read-only `/source` mount) in a private temp dir. The image carries the app's runtime and test deps. The agent and smoke gate run as the unprivileged `sandbox` user | `watchdog/sandbox.py` |
| Smoke gate | `python -m pytest app/tests -q`: one command, used by both the agent prompt and the gate | `WATCHDOG_SMOKE_COMMAND` |
| Code host | `none` (default), `github` (REST API + token), or `git` (any plain git remote, with PRs recorded as JSON files) | `watchdog/codehost.py` |
| Notifier | `file` (default: `/data/reports/*.md` + attachments) or `smtp` | `watchdog/notify.py` |

Pipeline (ESSENCE §4) lives in `watchdog/pipeline.py`. The resident loop, periodic jobs and ops HTTP
are in `watchdog/service.py`.

## Run it

```bash
# a key (or CLAUDE_CODE_OAUTH_TOKEN, or mount a logged-in CLI's credential file — see compose)
export ANTHROPIC_API_KEY=...
docker compose up --build -d
./seed.sh                                         # make kvstore throw some 500s
curl -s localhost:8080/incidents | python3 -m json.tool
docker compose exec watchdog ls /data/reports     # the reports
```

The service **fails fast** at startup if model auth is missing, or if `WATCHDOG_AUTO_PR=true`
lacks a code host or token (it also refuses auto-PR on a public repo). The cause is logged and it
exits with status 2.

### Using Mistral Vibe as the coding agent

Triage stays on Claude; only the fix drafting switches.

```bash
WATCHDOG_AGENT_BACKEND=vibe
MISTRAL_API_KEY=...                      # read from the environment; never on a command line
WATCHDOG_VIBE_MODEL=mistral-large-4      # default
docker compose up --build -d
```

Each attempt runs the `vibe` CLI shipped in the image (mistral-vibe 3.2.0) headless:

```
vibe --workdir <clone> --prompt-file <file> --output json --max-turns 100 --time-limit 900
     --auto-approve --trust --model mistral-large-4 --output-dir <dir>
```

* Each run gets a private `VIBE_HOME` with a generated `config.toml`. It defines the model on Vibe's
  built-in `mistral` provider, and turns off telemetry, update checks, the model catalog, MCP,
  connectors and PR monitoring. Tool calls outside the clone are denied.
* The verdict comes from Vibe's `export.json`:

  | Vibe `outcome` | watchdog status |
  |---|---|
  | `finished` | normal classification: diff, smoke gate, scope check |
  | `turn_limit`, `token_limit`, `price_limit` | `turns_exhausted` |
  | `deadline`, `terminated` | `timed_out` |
  | anything else, or no export | `crashed` (the error message is in the agent log) |

  The narrative is the last assistant message. Tokens, cost and steps go into the report and the
  `llm_cost_usd{role="coding_agent"}` metric.
* No Claude credential is put in the sandbox when Vibe is the agent. The sandbox only gets
  `MISTRAL_API_KEY`.
* `WATCHDOG_VIBE_API_BASE` points Vibe at another OpenAI-compatible endpoint (a self-hosted Mistral,
  or a test double) instead of api.mistral.ai.

### Turning on pull requests (phase 4)

Push this repo to a host, create the review branch (`integration`), then set:

```bash
WATCHDOG_SOURCE_REPO_URL=https://github.com/<owner>/<repo>.git   # fresh clone per attempt
WATCHDOG_CODE_HOST=github  WATCHDOG_GITHUB_REPO=<owner>/<repo>
WATCHDOG_CODE_HOST_TOKEN=<fine-grained token: this repo only, contents+PRs, NO workflow scope>
WATCHDOG_AUTO_PR=true
```

Before you do: protect `main` and `integration` from that token, and keep CI secrets away from
`bot/*` branches until a human approves (ESSENCE §4H).

## Operations

| Endpoint | |
|---|---|
| `GET /healthz` | liveness (loop ticking) |
| `GET /readyz` | 200 only if every rule polled successfully in the last 5 intervals |
| `GET /metrics` | Prometheus: lines ingested, clustering calls, incidents created/linked, fix attempts by outcome, LLM tokens + cost, hallucinations by reason, scope-creep events, budget skips, gauges |
| `GET /incidents`, `GET /incidents/<id>` | history (incidents are never deleted) |
| `POST /incidents/<id>/mute` | operator mute of that fingerprint, the only permanent suppression |
| `POST /incidents/<id>/rerun` | re-attempt the fix from the stored analysis (bypasses the gate) |
| `POST /backfill?hours=N` | replay the last N hours (capped by `WATCHDOG_MAX_BACKFILL_S`, single-flighted) |

POSTs require `Authorization: Bearer $WATCHDOG_ADMIN_TOKEN` when that is set. The port is published on
127.0.0.1 only.

Daily jobs: the benign-pattern digest (08:00 UTC), the backlog digest (08:30 UTC), and a retention
sweep (log lines older than 14 days are deleted; incident rows are kept, but their samples, agent log
and narrative are cleared). An alert is also sent at most once an hour when the LLM budget runs out
or the circuit breaker opens.

## Configuration (environment)

Defaults are ESSENCE Appendix H. The main ones:

| Variable | Default | |
|---|---|---|
| `WATCHDOG_RULES` | kvstore error query | JSON `{name: logql}` or one LogQL string |
| `WATCHDOG_POLL_INTERVAL_S` / `_POLL_LAG_S` | 60 / 5 | |
| `WATCHDOG_ACTIVE_WINDOW_S` | 3600 | after this, a recurrence is a **new** ticket |
| `WATCHDOG_COLD_BACKFILL_S` / `_MAX_BACKFILL_S` | 0 / 7200 | cold-start replay; cap on the warm-restart bridge |
| `WATCHDOG_LLM_HOURLY` / `_DAILY` | 200 / 1500 | triage + adjudication calls |
| `WATCHDOG_FIX_HOURLY` / `_DAILY` | 20 / 60 | fix attempts |
| `WATCHDOG_CIRCUIT_BREAKER_PER_HOUR` | 10 | more new incidents/hour than this → alert-only |
| `WATCHDOG_MAX_CONCURRENT_FIXES` | 2 | |
| `WATCHDOG_CONFIDENCE_FLOOR` | medium | gate for "attempt a fix" |
| `WATCHDOG_AUTO_PR` | false | plus `_PR_MIN_SEVERITY` (low) / `_PR_MIN_CONFIDENCE` (medium) |
| `WATCHDOG_TRIAGE_MODEL` / `_AGENT_MODEL` | claude-sonnet-5-5 / claude-opus-5-5 | `_AGENT_MODEL` applies to the Claude Code agent |
| `WATCHDOG_AGENT_BACKEND` | claude-code | `claude-code` or `vibe` |
| `WATCHDOG_VIBE_MODEL` / `MISTRAL_API_KEY` | mistral-large-4 / – | for `vibe`; the key is required and checked at boot |
| `WATCHDOG_VIBE_API_BASE` / `_VIBE_BIN` | – / vibe | optional endpoint override; CLI path |
| `WATCHDOG_AGENT_MAX_TURNS` / `_AGENT_TIMEOUT_S` | 100 / 900 | |
| `WATCHDOG_MAX_FIX_LINES` / `_MAX_FIX_FILES` | 30 / 2 | enforced on the diff, test files excluded |
| `WATCHDOG_REDACT_PATTERNS` | – | JSON list of extra regexes to redact at ingest |
| `WATCHDOG_SERVICE_CONTEXT` | kvstore blurb | one line about the watched service for the triage prompt |
| `WATCHDOG_STOP_GRACE_S` | 960 | must exceed the agent timeout; matches compose `stop_grace_period` |

## Tests

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r watchdog/requirements.txt
.venv/bin/python -m pytest watchdog/tests -q          # ~2 s: no network, no model, no sandbox VM
UPDATE_GOLDEN=1 .venv/bin/python -m pytest watchdog/tests -q   # after an intended prompt/report change
WATCHDOG_TEST_VIBE_BIN=$(which vibe) .venv/bin/python -m pytest watchdog/tests -q   # + the real vibe CLI
```

The Vibe backend is always tested through a stub `vibe` executable that follows the CLI's contract.
With `WATCHDOG_TEST_VIBE_BIN` set, one more test drives the **real** `vibe` CLI against a scripted,
OpenAI-compatible fake model (`watchdog/tests/fake_openai.py`): it edits `app/main.py`, runs the smoke
command, and commits. No Mistral key is needed.

The suite has three layers. Unit tests cover fingerprints, redaction, status classification, the gate,
the scope check, model-output validation and boot invariants. Functional tests run the real pipeline
and real SQLite with a fake model, agent, sandbox, code host and notifier. Integration tests use real
git and a real sandbox running the exact smoke command, plus a real CAS push against a bare remote,
including the "a human moved the branch" refusal. Prompts and reports are golden files.

## Security posture: what limits the damage

* Lines are **redacted at ingest** (tokens, keys, URL passwords, emails), before storage or any model call.
* Log and diff content is wrapped in delimiters, and delimiter tags inside the data are neutralized.
  Triage output is schema-constrained and validated against the ids actually sent.
* The agent gets an **allow-listed environment** (model credential only). It has no code-host token,
  no route back to the origin (`origin` is removed), and runs as `sandbox`, which cannot read `/data`.
* Delivery **re-applies the diff in a fresh orchestrator-owned clone** and pushes from there. It never
  pushes from the agent-controlled `.git`, so planted hooks or config are never run with the token.
* The orchestrator, not the prompt, enforces scope: suspected files and their directories plus tests,
  ≤30 lines and ≤2 files, and no CI or build files.
* Known gap: the agent still has network egress (it needs the model API) and shares the compose
  network, so it can reach Loki and the app. Running each attempt in its own container on an
  egress-restricted network needs a container runtime the watchdog can drive. See DECISIONS.md.
