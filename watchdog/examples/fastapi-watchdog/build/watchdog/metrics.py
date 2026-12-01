"""Operational counters + gauges (§7), exposed in Prometheus text format."""
from __future__ import annotations

import threading
from collections import defaultdict


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.counters: dict[tuple[str, tuple], float] = defaultdict(float)
        self.gauges: dict[tuple[str, tuple], float] = {}

    def inc(self, name: str, n: float = 1, **labels: str) -> None:
        with self._lock:
            self.counters[(name, tuple(sorted(labels.items())))] += n

    def set(self, name: str, value: float, **labels: str) -> None:
        with self._lock:
            self.gauges[(name, tuple(sorted(labels.items())))] = value

    def get(self, name: str, **labels: str) -> float:
        with self._lock:
            return self.counters.get((name, tuple(sorted(labels.items()))), 0.0)

    def render(self) -> str:
        out: list[str] = []
        with self._lock:
            for kind, data in (("counter", self.counters), ("gauge", self.gauges)):
                seen: set[str] = set()
                for (name, labels), v in sorted(data.items()):
                    full = f"watchdog_{name}"
                    if full not in seen:
                        out.append(f"# TYPE {full} {kind}")
                        seen.add(full)
                    lab = ",".join(f'{k}="{str(val).replace(chr(34), "")}"' for k, val in labels)
                    out.append(f"{full}{{{lab}}} {v}" if lab else f"{full} {v}")
        return "\n".join(out) + "\n"
