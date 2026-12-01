"""Remedy dedup (§4G, §6.3) and delivery (§4H). The whole dedup step FAILS OPEN to "new"."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

from . import prompts
from .codehost import CodeHost, PullRequest, PushRejected
from .fingerprint import changed_files, patch_fingerprint
from .llm import StructuredLLM

log = logging.getLogger("watchdog.dedup")

STRENGTH = {"duplicate": 3, "supersedes": 2, "complementary": 1, "unrelated": 0}


@dataclass
class DedupDecision:
    action: str                                  # new | duplicate | supersede | complementary
    pr: PullRequest | None = None
    verdict: str | None = None
    reason: str = ""
    skipped: list[str] = field(default_factory=list)


def decide(diff: str, summary: str, host: CodeHost, *, prefix: str, base: str, own_branch: str,
           adjudicator: StructuredLLM | None, budget_ok: Callable[[], bool], cap: int = 5,
           on_llm_call: Callable[[], None] = lambda: None) -> DedupDecision:
    try:
        prs = [p for p in host.list_open_bot_prs(prefix, 100) if p.head != own_branch]
        if not prs:
            return DedupDecision("new", reason="no other open bot PRs")
        mine_fp = patch_fingerprint(diff)
        mine_files = set(changed_files(diff))
        diffs: dict[int, str] = {}
        candidates: list[PullRequest] = []
        for p in prs:
            d = host.get_pr_diff(p)
            diffs[p.number] = d
            if patch_fingerprint(d) == mine_fp:                               # tier 1: hash
                return DedupDecision("duplicate", p, "duplicate", "identical normalized diff")
            if p.base == base and mine_files & set(changed_files(d)):         # tier 2: overlap
                candidates.append(p)
        if not candidates:
            return DedupDecision("new", reason="no open bot PR touches the same files")
        skipped = [p.url for p in candidates[cap:]]
        if skipped:
            log.warning("remedy dedup: %d candidate PRs over the cap, skipped: %s", len(skipped), skipped)
        best: tuple[int, PullRequest | None, str, str] = (0, None, "unrelated", "")
        for p in candidates[:cap]:                                            # tier 3: LLM
            if adjudicator is None or not budget_ok():
                return DedupDecision("new", reason="LLM adjudication unavailable/over budget (fail open)",
                                     skipped=skipped)
            on_llm_call()
            raw, _ = adjudicator.call(system=prompts.ADJUDICATE_SYSTEM,
                                      user=prompts.adjudicate_user(p.title, diffs[p.number], summary, diff),
                                      tool_name="record_verdict", tool_description="Record how the two patches relate.",
                                      schema=prompts.VERDICT_SCHEMA)
            v = raw.get("verdict") if isinstance(raw, dict) else None
            if v not in STRENGTH:
                continue
            if STRENGTH[v] > best[0]:
                best = (STRENGTH[v], p, v, str(raw.get("reason", ""))[:1000])
        _, pr, verdict, reason = best
        action = {"duplicate": "duplicate", "supersedes": "supersede", "complementary": "complementary"}.get(verdict,
                                                                                                         "new")
        return DedupDecision(action, pr if action != "new" else None, verdict, reason, skipped)
    except Exception as e:  # noqa: BLE001 - fail open
        log.exception("remedy dedup failed; failing open to 'new'")
        return DedupDecision("new", reason=f"dedup error, failed open: {e}")


@dataclass
class Delivery:
    pr_url: str | None = None
    pr_skip_reason: str | None = None
    dedup_action: str = "new"
    dedup_verdict: str | None = None
    bot_branch_sha: str | None = None


def deliver(*, host: CodeHost, decision: DedupDecision, diff: str, base_sha: str, branch: str,
            expected_sha: str | None, title: str, body: str, message: str, brief: str) -> Delivery:
    out = Delivery(dedup_action=decision.action, dedup_verdict=decision.verdict)
    if decision.action == "duplicate" and decision.pr:
        host.comment(decision.pr, f"The watchdog produced the same fix again for another incident.\n\n{brief}")
        out.pr_url = decision.pr.url
        out.pr_skip_reason = f"duplicate of an open PR ({decision.reason})"
        return out

    # Compare-and-swap against what *we* last pushed to this branch name (§4H).
    remote = host.read_branch(branch)
    if remote is not None and remote != expected_sha:
        raise PushRejected(f"remote branch {branch} is at {remote[:12]}, but this service last pushed "
                           f"{(expected_sha or 'nothing')[:12]}; a human or another run moved it — not overwriting")
    out.bot_branch_sha = host.push_diff(diff=diff, base_sha=base_sha, branch=branch,
                                        expected_sha=remote, message=message)

    if decision.action == "supersede" and decision.pr:
        host.comment(decision.pr, "## Merge brief (watchdog)\n\nA more complete fix for the same bug was pushed "
                                  f"to `{branch}`. This PR is not modified.\n\n{brief}\n\n**How to combine:** prefer "
                                  f"`{branch}`; close this PR if it fully covers it, or cherry-pick its extra "
                                  f"changes onto this one.\n\nAdjudicator: {decision.reason}")
        out.pr_url = decision.pr.url
        out.pr_skip_reason = f"superseding fix pushed to {branch}; merge brief posted on the existing PR"
        return out

    pr = host.open_pr(branch=branch, title=title, body=body)
    out.pr_url = pr.url
    if decision.action == "complementary" and decision.pr:
        host.comment(decision.pr, f"Related (complementary) fix in the same file(s): {pr.url}")
        host.comment(pr, f"Related (complementary) fix in the same file(s): {decision.pr.url}")
    return out
