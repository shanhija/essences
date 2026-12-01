"""The triage model (§4C, §6.1, Appendix C): one structured call per poll-with-candidates."""
from __future__ import annotations

from collections import Counter

from . import prompts
from .fingerprint import slugify
from .llm import StructuredLLM, Usage
from .models import CONFIDENCES, SEVERITIES, ActiveIncident, Candidate, Grouping


def validate_groupings(raw: dict, line_ids: set[int], incident_ids: set[int]) -> tuple[list[Grouping], Counter]:
    """Drop (and count, by reason) groupings citing ids that weren't in the prompt. Partial output
    beats discarding everything. A line claimed twice keeps its first claim."""
    dropped: Counter = Counter()
    out: list[Grouping] = []
    claimed: set[int] = set()
    items = raw.get("groupings") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        dropped["malformed"] += 1
        return out, dropped
    for item in items:
        if not isinstance(item, dict):
            dropped["malformed"] += 1
            continue
        ids = item.get("line_ids")
        if not isinstance(ids, list) or not ids or not all(isinstance(i, int) for i in ids):
            dropped["malformed"] += 1
            continue
        if any(i not in line_ids for i in ids):
            dropped["unknown_line_id"] += 1
            continue
        ids = [i for i in dict.fromkeys(ids) if i not in claimed]
        if not ids:
            dropped["duplicate_claim"] += 1
            continue
        existing = item.get("existing_incident_id")
        if existing is not None:
            if not isinstance(existing, int) or existing not in incident_ids:
                dropped["unknown_incident_id"] += 1
                continue
            g = Grouping(line_ids=ids, existing_incident_id=existing)
        else:
            sev = item.get("severity") if item.get("severity") in SEVERITIES else "low"
            conf = item.get("confidence") if item.get("confidence") in CONFIDENCES else "low"
            files = [str(f) for f in (item.get("affected_files") or []) if isinstance(f, (str, int))][:10]
            g = Grouping(line_ids=ids, existing_incident_id=None,
                         slug=slugify(str(item.get("slug") or "incident")), severity=sev, confidence=conf,
                         root_cause=str(item.get("root_cause") or "")[:4000],
                         affected_files=files, summary=str(item.get("summary") or "")[:2000],
                         is_known_noop=bool(item.get("is_known_noop")),
                         noop_reason=(str(item["noop_reason"])[:1000] if item.get("noop_reason") else None))
        claimed.update(ids)
        out.append(g)
    return out, dropped


class TriageModel:
    def __init__(self, llm: StructuredLLM, service_context: str, head: int = 100, tail: int = 300) -> None:
        self.llm = llm
        self.service_context = service_context
        self.head, self.tail = head, tail

    @property
    def model(self) -> str:
        return self.llm.model

    def cluster(self, candidates: list[Candidate], actives: list[ActiveIncident]) -> tuple[list[Grouping], Counter, Usage]:
        raw, usage = self.llm.call(
            system=prompts.triage_system(self.service_context),
            user=prompts.triage_user(candidates, actives, self.head, self.tail),
            tool_name="record_groupings",
            tool_description="Record the incident groupings for the candidate log lines.",
            schema=prompts.GROUPINGS_SCHEMA)
        groupings, dropped = validate_groupings(raw, {c.id for c in candidates}, {a.id for a in actives})
        return groupings, dropped, usage
