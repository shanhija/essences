"""The structured-output LLM role behind a thin, provider-agnostic abstraction (§6, Appendix H).

Two backends:
  * AnthropicAPI — Messages API with a forced tool call (needs ANTHROPIC_API_KEY).
  * ClaudeCLI    — the Claude Code CLI headless with --json-schema (works with an API key, an OAuth
                   token, or a mounted CLI credential file). Runs with no tools in an empty dir.

Contract: return the tool/structured input as a dict, or raise LLMError. A response with no valid
structured output is an error, never an empty result. Retry 429/5xx/timeouts; never retry 4xx.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

log = logging.getLogger("watchdog.llm")


class LLMError(RuntimeError):
    pass


@dataclass
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0


class StructuredLLM:
    model: str = "?"

    def call(self, *, system: str, user: str, tool_name: str, tool_description: str,
             schema: dict) -> tuple[dict, Usage]:
        raise NotImplementedError


def _backoff(attempt: int) -> None:
    time.sleep(min(30.0, 2.0 ** attempt))


class AnthropicAPI(StructuredLLM):
    def __init__(self, api_key: str, model: str, *, base_url: str = "https://api.anthropic.com",
                 max_tokens: int = 8000, retries: int = 4, timeout: float = 180.0) -> None:
        self.model = model
        self.retries = retries
        self.max_tokens = max_tokens
        self.client = httpx.Client(base_url=base_url, timeout=timeout, headers={
            "x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"})

    def call(self, *, system, user, tool_name, tool_description, schema):
        body = {
            "model": self.model, "max_tokens": self.max_tokens, "system": system,
            "messages": [{"role": "user", "content": user}],
            "tools": [{"name": tool_name, "description": tool_description, "input_schema": schema}],
            "tool_choice": {"type": "tool", "name": tool_name},
        }
        last = ""
        for attempt in range(self.retries + 1):
            try:
                r = self.client.post("/v1/messages", json=body)
            except httpx.TimeoutException as e:
                last = f"timeout: {e}"
            except httpx.HTTPError as e:
                last = f"transport: {e}"
            else:
                if r.status_code == 429 or r.status_code >= 500 or r.status_code == 529:
                    last = f"HTTP {r.status_code}"
                elif r.status_code >= 400:
                    raise LLMError(f"anthropic HTTP {r.status_code} (not retried): {r.text[:300]}")
                else:
                    data = r.json()
                    for block in data.get("content", []):
                        if block.get("type") == "tool_use" and block.get("name") == tool_name:
                            u = data.get("usage", {})
                            return block.get("input") or {}, Usage(u.get("input_tokens", 0), u.get("output_tokens", 0))
                    raise LLMError(f"model returned no {tool_name} tool call (stop_reason={data.get('stop_reason')})")
            if attempt < self.retries:
                log.warning("anthropic call failed (%s); retrying", last)
                _backoff(attempt)
        raise LLMError(f"anthropic call failed after retries: {last}")


# --- Claude Code CLI ----------------------------------------------------------------------------

@dataclass
class CliAuth:
    api_key: str | None = None
    oauth_token: str | None = None
    credentials_file: Path | None = None

    def env(self) -> dict[str, str]:
        e: dict[str, str] = {}
        if self.api_key:
            e["ANTHROPIC_API_KEY"] = self.api_key
        if self.oauth_token:
            e["CLAUDE_CODE_OAUTH_TOKEN"] = self.oauth_token
        return e

    def seed_home(self, home: Path, owner: tuple[int, int] | None = None) -> None:
        """A private HOME for one CLI run: the credential copied in (never the operator's real HOME)."""
        (home / ".claude").mkdir(parents=True, exist_ok=True)
        if self.credentials_file and self.credentials_file.is_file():
            dst = home / ".claude" / ".credentials.json"
            shutil.copyfile(self.credentials_file, dst)
            os.chmod(dst, 0o600)
        # Skip onboarding / update chatter in headless runs.
        (home / ".claude.json").write_text(json.dumps({"hasCompletedOnboarding": True}))
        if owner:
            for p in [home, *home.rglob("*")]:
                os.chown(p, *owner)


BASE_ENV_KEYS = ("PATH", "LANG", "LC_ALL", "TZ", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE",
                 "NODE_EXTRA_CA_CERTS", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy",
                 "no_proxy", "VIRTUAL_ENV")


def base_env(home: Path) -> dict[str, str]:
    """An explicit allow-list — never a copy of the service's environment (§4E)."""
    env = {k: os.environ[k] for k in BASE_ENV_KEYS if k in os.environ}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env.update({"HOME": str(home), "TERM": "dumb", "DISABLE_AUTOUPDATER": "1",
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_TELEMETRY": "1",
                "DISABLE_ERROR_REPORTING": "1"})
    return env


class ClaudeCLI(StructuredLLM):
    def __init__(self, auth: CliAuth, model: str, *, bin: str = "claude", retries: int = 3,
                 timeout: float = 300.0) -> None:
        self.auth = auth
        self.model = model
        self.bin = bin
        self.retries = retries
        self.timeout = timeout

    def call(self, *, system, user, tool_name, tool_description, schema):
        last = ""
        for attempt in range(self.retries + 1):
            with tempfile.TemporaryDirectory(prefix="wd-llm-") as tmp:
                home = Path(tmp) / "home"
                work = Path(tmp) / "work"
                work.mkdir()
                self.auth.seed_home(home)
                env = base_env(home) | self.auth.env()
                cmd = [self.bin, "-p", "--output-format", "json", "--no-session-persistence",
                       "--model", self.model, "--tools", "", "--strict-mcp-config", "--setting-sources", "",
                       "--max-turns", "3", "--system-prompt", system + f"\n\n(Your structured output is the "
                       f"{tool_name} result: {tool_description})", "--json-schema", json.dumps(schema)]
                try:
                    p = subprocess.run(cmd, input=user, capture_output=True, text=True, cwd=work, env=env,
                                       timeout=self.timeout)
                except subprocess.TimeoutExpired:
                    last = "timeout"
                    p = None
                if p is not None:
                    try:
                        data = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {}
                    except json.JSONDecodeError:
                        data = {}
                    status = data.get("api_error_status")
                    if data.get("structured_output") is not None and not data.get("is_error"):
                        u = data.get("usage", {})
                        tin = (u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                               + u.get("cache_creation_input_tokens", 0))
                        return data["structured_output"], Usage(tin, u.get("output_tokens", 0),
                                                                float(data.get("total_cost_usd") or 0))
                    last = f"exit={p.returncode} api_status={status} subtype={data.get('subtype')} " \
                           f"stderr={p.stderr[-300:]!r} result={str(data.get('result'))[:200]!r}"
                    if isinstance(status, int) and 400 <= status < 500 and status != 429:
                        raise LLMError(f"claude-cli {status} (not retried): {last}")
            if attempt < self.retries:
                log.warning("claude-cli structured call failed (%s); retrying", last)
                _backoff(attempt)
        raise LLMError(f"claude-cli structured call failed: {last}")
