"""Log store role: Loki over its HTTP query API (Appendix B: fetch(rule, since, until))."""
from __future__ import annotations

import httpx

from .config import Rule
from .models import LogLine


class TransientError(RuntimeError):
    """Network / 5xx: log, back off, don't advance the cursor, don't exit."""


class LokiLogStore:
    def __init__(self, url: str, page_limit: int = 2000, timeout: float = 20.0) -> None:
        self.url = url.rstrip("/")
        self.page_limit = page_limit
        self.client = httpx.Client(timeout=timeout)

    def fetch(self, rule: Rule, since: float, until: float) -> list[LogLine]:
        """All lines with since < ts <= until, oldest first (paginates past the per-query limit)."""
        out: list[LogLine] = []
        start_ns = int(since * 1e9) + 1
        end_ns = int(until * 1e9) + 1          # Loki's `end` is exclusive
        for _ in range(1000):
            try:
                r = self.client.get(f"{self.url}/loki/api/v1/query_range", params={
                    "query": rule.query, "start": str(start_ns), "end": str(end_ns),
                    "limit": str(self.page_limit), "direction": "forward"})
            except httpx.HTTPError as e:
                raise TransientError(f"loki unreachable: {e}") from e
            if r.status_code >= 500 or r.status_code == 429:
                raise TransientError(f"loki {r.status_code}: {r.text[:200]}")
            r.raise_for_status()
            data = r.json().get("data", {})
            page: list[tuple[int, str, dict]] = []
            for stream in data.get("result", []):
                labels = stream.get("stream", {})
                for ts, line in stream.get("values", []):
                    page.append((int(ts), line, labels))
            page.sort(key=lambda t: t[0])
            out.extend(LogLine(ts=ts / 1e9, text=line, labels=dict(labels)) for ts, line, labels in page)
            if len(page) < self.page_limit:
                break
            start_ns = page[-1][0] + 1
        return out

    def ready(self) -> bool:
        try:
            return self.client.get(f"{self.url}/ready").status_code == 200
        except httpx.HTTPError:
            return False
