"""The Mistral Vibe coding-agent backend.

* Always run: the real VibeAgent + a real Sandbox, with a stub `vibe` executable that mimics the CLI's
  contract (flags, --output json transcript on stdout, export.json in --output-dir, exit codes).
* Opt-in (WATCHDOG_TEST_VIBE_BIN=/path/to/vibe): the real vibe CLI against a scripted fake
  OpenAI-compatible model server — edits, runs the smoke command, commits. No Mistral key needed.
"""
import json
import os
import socket
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from watchdog import config as cfgmod
from watchdog.agent_vibe import (VibeAgent, final_message, parse_transcript, render_transcript,
                                 vibe_config_toml)
from watchdog.models import Status, classify_status
from watchdog.sandbox import Sandbox

APP_ROOT = Path(__file__).resolve().parents[2]

STUB = textwrap.dedent('''\
    #!{python}
    import json, os, sys, time
    a = sys.argv[1:]
    opt = lambda f: a[a.index(f) + 1]
    for f in ("--workdir", "--prompt-file", "--output", "--max-turns", "--time-limit", "--model", "--output-dir"):
        assert f in a, f
    assert "--auto-approve" in a and "--trust" in a and opt("--output") == "json"
    home = os.environ["VIBE_HOME"]
    record = {{"argv": a, "cwd": os.getcwd(), "prompt": open(opt("--prompt-file")).read(),
              "config": open(os.path.join(home, "config.toml")).read(),
              "env": sorted(os.environ), "key": os.environ.get("MISTRAL_API_KEY")}}
    ctl = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "scenario.json")))
    json.dump(record, open(ctl.get("record") or "/dev/null", "w"))
    scenario = ctl["scenario"]
    out = opt("--output-dir")
    def export(outcome, code, steps=3):
        json.dump({{"outcome": outcome, "usage": {{"input_tokens": 1000, "output_tokens": 50,
                   "cached_input_tokens": 0, "total_tokens": 1050}}, "cost_usd": 0.0123, "steps": steps,
                   "error": {{"message": "boom"}} if outcome == "infrastructure_failure" else None,
                   "exit_code": code}}, open(os.path.join(out, "export.json"), "w"))
    entries = [{{"type": "message", "role": "user", "content": [{{"type": "text", "text": "task"}}]}},
               {{"type": "effect", "detail": {{"toolName": "file_system.bash", "input": {{"command": "pytest"}}}}}}]
    if scenario == "fix":
        p = os.path.join(opt("--workdir"), "app", "main.py")
        open(p, "a").write("\\n# fixed\\n")
        os.system("git -C '%s' commit -qam 'kvstore: fix' " % opt("--workdir"))
        entries.append({{"type": "message", "role": "assistant", "content": [{{"type": "text", "text": "Fixed it."}}]}})
        print(json.dumps(entries)); export("finished", 0); sys.exit(0)
    if scenario == "defer":
        entries.append({{"type": "message", "role": "assistant", "content": [{{"type": "text", "text": "Deferring: too big."}}]}})
        print(json.dumps(entries)); export("finished", 0); sys.exit(0)
    if scenario == "turns":
        print(json.dumps(entries)); export("turn_limit", 3); sys.exit(3)
    if scenario == "deadline":
        print(json.dumps(entries)); export("deadline", 3); sys.exit(3)
    if scenario == "infra":
        print(json.dumps(entries)); export("infrastructure_failure", 2); sys.exit(2)
    if scenario == "hang":
        time.sleep(60)
    if scenario == "garbage":
        print("not json"); sys.exit(0)
''')


@pytest.fixture
def stub(tmp_path):
    p = tmp_path / "bin" / "vibe"
    p.parent.mkdir()
    p.write_text(STUB.format(python=sys.executable))
    p.chmod(0o755)
    return p


def attempt(tmp_path, stub, scenario, timeout_s=60, api_base=None, record=None):
    sb = Sandbox(root_dir=tmp_path / "sb", source_repo_url=None, source_dir=APP_ROOT,
                 production_branch="main", sandbox_user=None)
    # The agent's env is an allow-list, so the stub is steered by a file, not env vars.
    (Path(stub).parent / "scenario.json").write_text(json.dumps({"scenario": scenario,
                                                                "record": str(record) if record else None}))
    try:
        agent = VibeAgent(api_key="mk-test", model="mistral-large-4", max_turns=7, timeout_s=timeout_s,
                          bin=str(stub), api_base=api_base)
        sb.materialize(agent.sandbox_auth)
        run = agent.attempt("PROMPT <INCIDENT_DATA>x</INCIDENT_DATA>", sb)
        diff, msg = sb.finalize()
        return run, diff, msg, sb
    finally:
        sb.cleanup()


def status_of(run, diff):
    return classify_status(exit_code=run.exit_code, hit_turn_budget=run.hit_turn_budget,
                           hit_wall_clock=run.hit_wall_clock, diff_empty=not diff.strip(), smoke_passed=True,
                           diff_check_ok=True, has_narrative=bool(run.narrative))


def test_invocation_contract_and_isolation(tmp_path, stub):
    rec = tmp_path / "rec.json"
    run, diff, msg, sb = attempt(tmp_path, stub, "fix", record=rec)
    r = json.loads(rec.read_text())
    argv = r["argv"]
    assert argv[argv.index("--model") + 1] == "mistral-large-4"
    assert argv[argv.index("--max-turns") + 1] == "7" and argv[argv.index("--time-limit") + 1] == "60"
    assert "PROMPT" not in " ".join(argv)                       # prompt via file, never argv
    assert "mk-test" not in " ".join(argv) and r["key"] == "mk-test"   # key via env only
    assert r["prompt"].startswith("PROMPT <INCIDENT_DATA>")
    assert 'active_model = "mistral-large-4"' in r["config"] and 'provider = "mistral"' in r["config"]
    assert 'outside_workdir = "deny"' in r["config"] and "enable_telemetry = false" in r["config"]
    secrets = {"ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"}
    assert not (secrets & set(r["env"])) and not any(k.startswith("WATCHDOG") for k in r["env"])
    assert run.exit_code == 0 and run.narrative == "Fixed it." and run.turns == 3
    assert (run.tokens_in, run.tokens_out, run.cost_usd) == (1000, 50, 0.0123)
    assert "[tool:file_system.bash]" in run.log and "outcome=finished" in run.log
    assert "main.py" in diff and ".vibe" not in diff and "vibe-prompt" not in diff and msg == "kvstore: fix"
    assert status_of(run, diff) == Status.SUCCEEDED


@pytest.mark.parametrize("scenario,expected", [
    ("defer", Status.DEFERRED),
    ("turns", Status.TURNS_EXHAUSTED),
    ("deadline", Status.TIMED_OUT),
    ("infra", Status.CRASHED),
    ("garbage", Status.CRASHED),        # no export.json -> crash, not a silent success
])
def test_outcome_mapping(tmp_path, stub, scenario, expected):
    run, diff, _, _ = attempt(tmp_path, stub, scenario)
    assert status_of(run, diff) == expected
    if scenario == "infra":
        assert "error=boom" in run.log


def test_outer_timeout_backstop(tmp_path, stub, monkeypatch):
    import watchdog.agent_vibe as av
    real = Sandbox.run
    monkeypatch.setattr(Sandbox, "run", lambda self, cmd, env, timeout, stdin=None: real(self, cmd, env=env, timeout=2))
    run, diff, _, _ = attempt(tmp_path, stub, "hang")
    assert run.hit_wall_clock and status_of(run, diff) == Status.TIMED_OUT
    assert av  # noqa


def test_config_with_custom_endpoint():
    t = vibe_config_toml("mistral-large-4", "http://llm.internal:8000/v1")
    assert 'api_base = "http://llm.internal:8000/v1"' in t and 'provider = "watchdog-endpoint"' in t
    assert 'api_key_env_var = "MISTRAL_API_KEY"' in t


def test_transcript_parsing():
    entries = parse_transcript(json.dumps([
        {"type": "message", "role": "assistant", "content": [{"type": "text", "text": "first"}]},
        {"type": "effect", "detail": {"toolName": "file_system.edit", "input": {"file_path": "a.py"}}},
        {"type": "message", "role": "assistant", "content": [{"type": "text", "text": "final words"}]}]))
    assert final_message(entries) == "final words"
    assert "[tool:file_system.edit]" in render_transcript(entries)
    assert parse_transcript("garbage") == [] and final_message([]) == ""


def test_boot_invariants_for_vibe(monkeypatch, tmp_path):
    def load(**env):
        base = {k: v for k, v in os.environ.items()
                if not (k.startswith("WATCHDOG_") or k in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN",
                                                           "MISTRAL_API_KEY"))}
        monkeypatch.setattr(os, "environ", base | env)
        c = cfgmod.load()
        cfgmod.validate(c, check_binaries=False)
        return c
    src = str(tmp_path)
    c = load(ANTHROPIC_API_KEY="k", WATCHDOG_SOURCE_DIR=src, WATCHDOG_AGENT_BACKEND="vibe", MISTRAL_API_KEY="m")
    assert c.agent_backend == "vibe" and c.vibe_model == "mistral-large-4"
    with pytest.raises(cfgmod.ConfigError, match="needs MISTRAL_API_KEY"):
        load(ANTHROPIC_API_KEY="k", WATCHDOG_SOURCE_DIR=src, WATCHDOG_AGENT_BACKEND="vibe")
    with pytest.raises(cfgmod.ConfigError, match="not a plain model name"):
        load(ANTHROPIC_API_KEY="k", WATCHDOG_SOURCE_DIR=src, WATCHDOG_AGENT_BACKEND="vibe", MISTRAL_API_KEY="m",
             WATCHDOG_VIBE_MODEL='x"\n[evil]')
    with pytest.raises(cfgmod.ConfigError, match="unknown WATCHDOG_AGENT_BACKEND"):
        load(ANTHROPIC_API_KEY="k", WATCHDOG_SOURCE_DIR=src, WATCHDOG_AGENT_BACKEND="codex")
    # triage still needs Claude auth even when the agent is Vibe
    with pytest.raises(cfgmod.ConfigError, match="claude-cli needs"):
        load(WATCHDOG_SOURCE_DIR=src, WATCHDOG_AGENT_BACKEND="vibe", MISTRAL_API_KEY="m")
    # the default stays Claude Code
    assert load(ANTHROPIC_API_KEY="k", WATCHDOG_SOURCE_DIR=src).agent_backend == "claude-code"


def test_build_selects_backend(monkeypatch, tmp_path):
    from watchdog.agent import ClaudeCodeAgent
    from watchdog.config import Config
    from watchdog.llm import CliAuth
    from watchdog.service import build_agent
    assert isinstance(build_agent(Config(), CliAuth(api_key="k")), ClaudeCodeAgent)
    a = build_agent(Config(agent_backend="vibe", mistral_api_key="m"), CliAuth(api_key="k"))
    assert isinstance(a, VibeAgent) and a.model == "mistral-large-4" and a.sandbox_auth is None


# --- opt-in: the real vibe CLI against a scripted fake model -------------------------------------------
REAL_VIBE = os.environ.get("WATCHDOG_TEST_VIBE_BIN")


@pytest.mark.skipif(not REAL_VIBE, reason="set WATCHDOG_TEST_VIBE_BIN to the vibe CLI to run")
def test_real_vibe_cli_fixes_and_commits(tmp_path):
    fix = ("python3 - <<'PY'\nimport pathlib\np=pathlib.Path('app/main.py'); s=p.read_text()\n"
           "s=s.replace('from fastapi import FastAPI, Request','from fastapi import FastAPI, HTTPException, Request')\n"
           "s=s.replace('    return {\"key\": key, \"value\": STORE[key]}','    if key not in STORE:\\n"
           "        raise HTTPException(status_code=404, detail=\"key not found\")\\n"
           "    return {\"key\": key, \"value\": STORE[key]}')\np.write_text(s)\nPY")
    script = tmp_path / "script.json"
    script.write_text(json.dumps([
        {"tool": "bash", "args": {"command": fix}},
        {"tool": "bash", "args": {"command": f"{sys.executable} -m pytest app/tests -q -p no:cacheprovider"}},
        {"tool": "bash", "args": {"command": "git add -A && git commit -qm 'kvstore: 404 for missing keys'"}},
        {"text": "Fixed: missing keys now return 404."}]))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = subprocess.Popen([sys.executable, "-I", str(Path(__file__).with_name("fake_openai.py")), str(port)],
                           env={"SCRIPT": str(script), "REQLOG": str(tmp_path / "req.jsonl"), "PATH": "/usr/bin:/bin"})
    try:
        time.sleep(1)
        sb = Sandbox(root_dir=tmp_path / "sb", source_repo_url=None, source_dir=APP_ROOT, production_branch="main",
                     sandbox_user=None)
        agent = VibeAgent(api_key="fake", model="mistral-large-4", max_turns=20, timeout_s=120, bin=REAL_VIBE,
                          api_base=f"http://127.0.0.1:{port}/v1")
        sb.materialize(agent.sandbox_auth)
        run = agent.attempt("Fix the KeyError.", sb)
        diff, msg = sb.finalize()
        ok, out = sb.run_smoke(f"{sys.executable} -m pytest app/tests -q -p no:cacheprovider", 120)
        sb.cleanup()
    finally:
        srv.kill()
    assert run.exit_code == 0 and run.narrative.startswith("Fixed") and run.turns == 4, run.log
    assert msg == "kvstore: 404 for missing keys" and "HTTPException(status_code=404" in diff
    assert [l for l in diff.splitlines() if l.startswith("diff --git")] == ["diff --git a/app/main.py b/app/main.py"]
    assert ok, out
    req = json.loads((tmp_path / "req.jsonl").read_text().splitlines()[0])
    assert req["req"]["model"] == "mistral-large-4" and req["auth"].startswith("Bearer fake")


def test_pipeline_does_not_seed_claude_credential_for_vibe(tmp_path):
    from watchdog.llm import CliAuth
    from watchdog.models import AgentRun
    from watchdog.tests.fakes import FakeAgent, FakeSandbox, err, everything_new, make, RULE

    seen = []

    class RecSandbox(FakeSandbox):
        def materialize(self, auth=None):
            seen.append(auth)

    class VibeLike(FakeAgent):
        sandbox_auth = None

    wd, clock = make(tmp_path, responder=everything_new(), agent=VibeLike(AgentRun(exit_code=0, narrative="n")),
                     sandbox=RecSandbox)
    wd.d.auth = CliAuth(api_key="anthropic-secret")
    wd.d.logstore.lines.append(err(clock.t - 5))
    wd.poll(RULE, clock.t - 60, clock.t)
    assert seen == [None]
