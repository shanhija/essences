"""The coding-agent role (§6.2, Appendix D): Claude Code CLI, headless, full autonomy inside the sandbox.

A small strategy class, so another agent (any CLI that edits, runs commands and reports a final
message) can be dropped in behind `attempt()`.
"""
from __future__ import annotations

import json

from .llm import CliAuth, base_env
from .models import AgentRun
from .sandbox import Sandbox


def render_stream(stream_jsonl: str, cap_per_item: int = 2000) -> str:
    """Turn the CLI's stream-json transcript into a readable agent log."""
    out: list[str] = []
    for raw in stream_jsonl.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            ev = json.loads(raw)
        except json.JSONDecodeError:
            out.append(raw[:cap_per_item])
            continue
        t = ev.get("type")
        if t == "assistant":
            for b in ev.get("message", {}).get("content", []) or []:
                if b.get("type") == "text" and b.get("text", "").strip():
                    out.append(f"[assistant] {b['text'][:cap_per_item]}")
                elif b.get("type") == "tool_use":
                    out.append(f"[tool:{b.get('name')}] {json.dumps(b.get('input'))[:cap_per_item]}")
        elif t == "user":
            for b in ev.get("message", {}).get("content", []) or []:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    c = b.get("content")
                    if isinstance(c, list):
                        c = "\n".join(x.get("text", "") for x in c if isinstance(x, dict))
                    out.append(f"[result{' ERROR' if b.get('is_error') else ''}] {str(c)[:cap_per_item]}")
        elif t == "result":
            out.append(f"[final:{ev.get('subtype')}] turns={ev.get('num_turns')} cost=${ev.get('total_cost_usd')}")
        elif t == "system" and ev.get("subtype") == "init":
            out.append(f"[init] model={ev.get('model')} cwd={ev.get('cwd')} tools={len(ev.get('tools') or [])}")
    return "\n".join(out)


def parse_result(stream_jsonl: str) -> dict:
    for raw in reversed(stream_jsonl.strip().splitlines()):
        try:
            ev = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "result":
            return ev
    return {}


class ClaudeCodeAgent:
    def __init__(self, auth: CliAuth, *, model: str, max_turns: int, timeout_s: int, bin: str = "claude") -> None:
        self.auth = auth
        self.model = model
        self.max_turns = max_turns
        self.timeout_s = timeout_s
        self.bin = bin

    @property
    def sandbox_auth(self) -> CliAuth:
        """What the sandbox's private HOME is seeded with (the Claude CLI credential)."""
        return self.auth

    def attempt(self, prompt: str, sandbox: Sandbox) -> AgentRun:
        # The LLM credential enters through an allow-listed env / the private HOME, never argv.
        env = base_env(sandbox.home) | self.auth.env() | {
            "IS_SANDBOX": "1", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "watchdog-bot", "GIT_AUTHOR_EMAIL": "watchdog-bot@localhost",
            "GIT_COMMITTER_NAME": "watchdog-bot", "GIT_COMMITTER_EMAIL": "watchdog-bot@localhost"}
        cmd = [self.bin, "-p", "--output-format", "stream-json", "--verbose", "--model", self.model,
               "--max-turns", str(self.max_turns), "--dangerously-skip-permissions", "--no-session-persistence",
               "--strict-mcp-config", "--setting-sources", ""]
        r = sandbox.run(cmd, env=env, timeout=self.timeout_s, stdin=prompt)
        res = parse_result(r.stdout)
        usage = res.get("usage") or {}
        log_text = render_stream(r.stdout)
        if r.stderr.strip():
            log_text += "\n[stderr]\n" + r.stderr[-4000:]
        subtype = res.get("subtype") or ""
        hit_turns = subtype == "error_max_turns" or res.get("terminal_reason") == "max_turns"
        exit_code = r.returncode
        if not r.timed_out and not hit_turns and (not res or res.get("is_error")):
            exit_code = exit_code or 1     # no result event / an error result counts as a crash
        return AgentRun(
            exit_code=exit_code, hit_turn_budget=hit_turns, hit_wall_clock=r.timed_out,
            narrative=(res.get("result") or "").strip() if not res.get("is_error") else "",
            log=log_text, turns=int(res.get("num_turns") or 0), wall_clock_s=r.wall_s,
            tokens_in=int((usage.get("input_tokens") or 0) + (usage.get("cache_read_input_tokens") or 0)
                          + (usage.get("cache_creation_input_tokens") or 0)),
            tokens_out=int(usage.get("output_tokens") or 0), cost_usd=float(res.get("total_cost_usd") or 0))
