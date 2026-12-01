"""Coding-agent backend: Mistral Vibe (the `vibe` CLI from the PyPI package mistral-vibe), headless.

Selected with WATCHDOG_AGENT_BACKEND=vibe. Same contract as ClaudeCodeAgent.attempt(): run in the
sandbox with full autonomy, return an AgentRun; the orchestrator computes the diff, runs the smoke
gate and classifies the status.

Invocation (flags verified against mistral-vibe 3.2.0):
    vibe --workdir <repo> --prompt-file <file> --output json --max-turns N --time-limit S
         --auto-approve --trust --model <alias> --output-dir <dir>
  * --prompt-file: the prompt (incident data inline) is a file in the attempt's private area,
    outside the repo — never argv, never a side file the agent has to find.
  * --auto-approve: full execution autonomy inside the sandbox (an edit-only policy would stall bash).
  * --trust: the fresh clone is a folder Vibe has never seen; trust it for this run only.
  * --output-dir: Vibe writes export.json there: outcome (finished | turn_limit | deadline |
    infrastructure_failure | …), usage, cost_usd, steps. That, not stdout, is the run's verdict.
  * stdout (--output json) is the transcript: a list of entries; the last assistant text is the
    agent's final message (the narrative).

Isolation: a private VIBE_HOME per attempt holds a generated config.toml (model, telemetry/update/
MCP/connectors off, tool calls outside the workdir denied). MISTRAL_API_KEY enters via the
allow-listed environment only. No Claude credential is put in the sandbox for this backend.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .llm import base_env
from .models import AgentRun
from .sandbox import Sandbox

# RunOutcome values from Vibe's export.json, mapped onto the watchdog's status inputs.
TURN_BUDGET_OUTCOMES = {"turn_limit", "token_limit", "price_limit"}
WALL_CLOCK_OUTCOMES = {"deadline", "terminated"}

DEFAULT_PROVIDER = "mistral"          # Vibe's built-in provider (api.mistral.ai, MISTRAL_API_KEY)
CUSTOM_PROVIDER = "watchdog-endpoint"


def vibe_config_toml(model: str, api_base: str | None = None) -> str:
    """Values are validated at boot (config.validate), so plain quoting is safe."""
    provider = CUSTOM_PROVIDER if api_base else DEFAULT_PROVIDER
    lines = [
        f'active_model = "{model}"',
        "enable_telemetry = false",
        "enable_otel = false",
        "enable_update_checks = false",
        "enable_auto_update = false",
        "enable_model_catalog = false",
        "enable_mcp = false",
        "enable_connectors = false",
        "enable_pr_monitoring = false",
        "enable_notifications = false",
        "experimental_enable_remote_plugins = false",
        "experimental_enable_registry_skills = false",
        'outside_workdir = "deny"',
        "",
    ]
    if api_base:
        lines += ["[[providers]]", f'name = "{CUSTOM_PROVIDER}"', f'api_base = "{api_base}"',
                  'api_key_env_var = "MISTRAL_API_KEY"', ""]
    lines += ["[[models]]", f'name = "{model}"', f'provider = "{provider}"', f'alias = "{model}"', ""]
    return "\n".join(lines)


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(p.get("text", "")) for p in content if isinstance(p, dict) and p.get("type") == "text")
    return ""


def parse_transcript(stdout: str) -> list[dict]:
    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, ValueError):
        return []
    if isinstance(data, dict):
        data = data.get("entries") or data.get("messages") or []
    return [e for e in data if isinstance(e, dict)] if isinstance(data, list) else []


def final_message(entries: list[dict]) -> str:
    for e in reversed(entries):
        if e.get("role") == "assistant" and e.get("type", "message") == "message":
            t = _text(e.get("content")).strip()
            if t:
                return t
    return ""


def render_transcript(entries: list[dict], cap: int = 2000) -> str:
    out: list[str] = []
    for e in entries:
        role, typ = e.get("role"), e.get("type")
        text = _text(e.get("content")).strip()
        detail = e.get("detail") if isinstance(e.get("detail"), dict) else {}
        if typ == "message" and text:
            out.append(f"[{role}] {text[:cap]}")
        elif typ == "effect" and detail.get("toolName"):
            out.append(f"[tool:{detail['toolName']}] {json.dumps(detail.get('input'), default=str)[:cap]}")
        elif typ and typ != "message":
            # tool calls / results and other entry kinds: keep a compact, generic view
            body = {k: v for k, v in e.items() if k not in ("id", "sessionId", "turnId", "inputEntryId", "createdAt",
                                                            "updatedAt", "relatedEntryId", "userDisplayContent")}
            out.append(f"[{typ}] {json.dumps(body, default=str)[:cap]}")
    return "\n".join(out)


def read_export(out_dir: Path) -> dict:
    try:
        return json.loads((out_dir / "export.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}


class VibeAgent:
    def __init__(self, *, api_key: str, model: str, max_turns: int, timeout_s: int, bin: str = "vibe",
                 api_base: str | None = None) -> None:
        self.api_key = api_key
        self.model = model
        self.max_turns = max_turns
        self.timeout_s = timeout_s
        self.bin = bin
        self.api_base = api_base

    @property
    def sandbox_auth(self):
        return None      # no Claude credential in the sandbox for this backend

    def attempt(self, prompt: str, sandbox: Sandbox) -> AgentRun:
        vibe_home = sandbox.private_path("vibe-home", directory=True)
        sandbox.private_path("vibe-home", "config.toml", content=vibe_config_toml(self.model, self.api_base))
        prompt_file = sandbox.private_path("vibe-prompt.md", content=prompt)
        out_dir = sandbox.private_path("vibe-out", directory=True)
        env = base_env(sandbox.home) | {
            "VIBE_HOME": str(vibe_home), "MISTRAL_API_KEY": self.api_key,
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "watchdog-bot", "GIT_AUTHOR_EMAIL": "watchdog-bot@localhost",
            "GIT_COMMITTER_NAME": "watchdog-bot", "GIT_COMMITTER_EMAIL": "watchdog-bot@localhost"}
        cmd = [self.bin, "--workdir", str(sandbox.repo), "--prompt-file", str(prompt_file), "--output", "json",
               "--max-turns", str(self.max_turns), "--time-limit", str(self.timeout_s), "--auto-approve", "--trust",
               "--model", self.model, "--output-dir", str(out_dir)]
        # Vibe enforces --time-limit itself (outcome "deadline", exit 3); the outer timeout is a backstop.
        r = sandbox.run(cmd, env=env, timeout=self.timeout_s + 60)
        export = read_export(out_dir)
        entries = parse_transcript(r.stdout)
        outcome = str(export.get("outcome") or "")
        hit_turns = outcome in TURN_BUDGET_OUTCOMES
        hit_clock = r.timed_out or outcome in WALL_CLOCK_OUTCOMES
        exit_code = r.returncode
        if not (hit_turns or hit_clock) and outcome != "finished":
            exit_code = exit_code or 1            # no export / an error outcome counts as a crash
        usage = export.get("usage") or {}
        log = render_transcript(entries)
        err = export.get("error") or {}
        log += f"\n[vibe] outcome={outcome or '?'} exit={r.returncode} steps={export.get('steps')} " \
               f"cost=${export.get('cost_usd')}" + (f" error={err.get('message')}" if err else "")
        if r.stderr.strip():
            log += "\n[stderr]\n" + r.stderr[-4000:]
        return AgentRun(
            exit_code=exit_code, hit_turn_budget=hit_turns, hit_wall_clock=hit_clock,
            narrative=final_message(entries) if outcome == "finished" else "",
            log=log, turns=int(export.get("steps") or 0), wall_clock_s=r.wall_s,
            tokens_in=int(usage.get("input_tokens") or 0), tokens_out=int(usage.get("output_tokens") or 0),
            cost_usd=float(export.get("cost_usd") or 0))
