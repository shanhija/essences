"""The datastore (§12, Appendix G) — SQLite, which has the upsert / ON CONFLICT we need.

The dedup table IS the state: cursor, candidates, incident links. One process owns the file;
a single RLock serializes access from the poll loop, fix workers and the HTTP thread.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable

from .fingerprint import line_fingerprint
from .models import ActiveIncident, Candidate, Grouping, LogLine, Status

SCHEMA = """
CREATE TABLE IF NOT EXISTS log_lines (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    line_fingerprint      TEXT    NOT NULL,
    time_bucket           INTEGER NOT NULL,
    text                  TEXT    NOT NULL,
    labels                TEXT    NOT NULL DEFAULT '{}',
    rule                  TEXT    NOT NULL,
    occurrences           INTEGER NOT NULL DEFAULT 0,
    first_seen            REAL    NOT NULL,
    last_seen             REAL    NOT NULL,
    last_clustered        REAL,
    clustered_occurrences INTEGER NOT NULL DEFAULT 0,
    incident_id           INTEGER,
    noop_pattern          TEXT,
    orphaned              INTEGER NOT NULL DEFAULT 0,
    UNIQUE (line_fingerprint, time_bucket)
);
CREATE INDEX IF NOT EXISTS ix_lines_rule_pending ON log_lines (rule, last_clustered, last_seen);
CREATE INDEX IF NOT EXISTS ix_lines_fp ON log_lines (line_fingerprint);
CREATE INDEX IF NOT EXISTS ix_lines_incident ON log_lines (incident_id);

CREATE TABLE IF NOT EXISTS incidents (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_fingerprint    TEXT    NOT NULL,
    rule                    TEXT,
    slug                    TEXT    NOT NULL,
    severity                TEXT    NOT NULL,
    confidence              TEXT    NOT NULL,
    occurrences             INTEGER NOT NULL DEFAULT 0,
    first_seen              REAL    NOT NULL,
    last_seen               REAL    NOT NULL,
    root_cause              TEXT,
    summary                 TEXT,
    affected_files          TEXT    NOT NULL DEFAULT '[]',
    is_known_noop           INTEGER NOT NULL DEFAULT 0,
    noop_reason             TEXT,
    sample_lines            TEXT    NOT NULL DEFAULT '[]',
    status                  TEXT    NOT NULL,
    status_reason           TEXT,
    diff                    TEXT,
    smoke_result            TEXT,
    smoke_output            TEXT,
    scope_reason            TEXT,
    narrative               TEXT,
    agent_log               TEXT,
    pr_url                  TEXT,
    pr_skip_reason          TEXT,
    dedup_action            TEXT,
    dedup_verdict           TEXT,
    bot_branch              TEXT,
    bot_branch_sha          TEXT,
    tokens_in               INTEGER,
    tokens_out              INTEGER,
    turns                   INTEGER,
    wall_clock_s            REAL,
    cost_usd                REAL,
    triage_model            TEXT,
    agent_model             TEXT,
    attempt_started_at      REAL,
    attempt_finished_at     REAL,
    report_sent_at          REAL,
    delivery_failed_at      REAL,
    delivery_failure_reason TEXT,
    manual_rerun            INTEGER NOT NULL DEFAULT 0,
    content_expired_at      REAL,
    created_at              REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_incidents_fp ON incidents (incident_fingerprint, last_seen);
CREATE INDEX IF NOT EXISTS ix_incidents_status ON incidents (status);

CREATE TABLE IF NOT EXISTS known_noop_patterns (
    incident_fingerprint TEXT PRIMARY KEY,
    reason               TEXT,
    last_seen            REAL NOT NULL,
    occurrences          INTEGER NOT NULL DEFAULT 0,
    muted_at             REAL
);

CREATE TABLE IF NOT EXISTS tailer_progress (
    rule              TEXT PRIMARY KEY,
    last_processed_at REAL NOT NULL,
    last_success_at   REAL
);

CREATE TABLE IF NOT EXISTS budget_counters (
    kind   TEXT NOT NULL,
    window TEXT NOT NULL,
    count  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (kind, window)
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

# incident columns safe to set through set_fields()
_INCIDENT_FIELDS = {
    "status", "status_reason", "diff", "smoke_result", "smoke_output", "scope_reason", "narrative", "agent_log",
    "pr_url", "pr_skip_reason", "dedup_action", "dedup_verdict", "bot_branch", "bot_branch_sha", "tokens_in",
    "tokens_out", "turns", "wall_clock_s", "cost_usd", "triage_model", "agent_model", "attempt_started_at",
    "attempt_finished_at", "report_sent_at", "delivery_failed_at", "delivery_failure_reason", "manual_rerun",
    "severity", "confidence",
}


class Store:
    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.executescript(SCHEMA)

    # --- helpers -------------------------------------------------------------------------
    def _q(self, sql: str, args: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.db.execute(sql, tuple(args)).fetchall()

    def _x(self, sql: str, args: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self.lock:
            return self.db.execute(sql, tuple(args))

    def tx(self):
        store = self

        class _Tx:
            def __enter__(self_inner):
                store.lock.acquire()
                store.db.execute("BEGIN IMMEDIATE")
                return store

            def __exit__(self_inner, exc_type, exc, tb):
                try:
                    store.db.execute("ROLLBACK" if exc_type else "COMMIT")
                finally:
                    store.lock.release()
                return False
        return _Tx()

    # --- (A) ingest ----------------------------------------------------------------------
    def ingest(self, rule: str, lines: list[LogLine], bucket_s: int, text_cap: int = 4000) -> int:
        """Upsert by (line_fingerprint, time_bucket). Lines must already be redacted."""
        if not lines:
            return 0
        # collapse duplicates within the batch first
        batch: dict[tuple[str, int], dict[str, Any]] = {}
        for ln in lines:
            fp = line_fingerprint(ln.text)
            bucket = int(ln.ts // bucket_s) * bucket_s
            key = (fp, bucket)
            cur = batch.get(key)
            if cur is None:
                batch[key] = {"text": cap_text(ln.text, text_cap), "labels": ln.labels, "n": 1, "first": ln.ts,
                              "last": ln.ts}
            else:
                cur["n"] += 1
                cur["first"] = min(cur["first"], ln.ts)
                cur["last"] = max(cur["last"], ln.ts)
        with self.tx():
            for (fp, bucket), v in batch.items():
                self.db.execute(
                    """INSERT INTO log_lines (line_fingerprint, time_bucket, text, labels, rule, occurrences,
                                              first_seen, last_seen)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT (line_fingerprint, time_bucket) DO UPDATE SET
                           occurrences = occurrences + excluded.occurrences,
                           first_seen  = MIN(first_seen, excluded.first_seen),
                           last_seen   = MAX(last_seen, excluded.last_seen)""",
                    (fp, bucket, v["text"], json.dumps(v["labels"], sort_keys=True), rule, v["n"], v["first"],
                     v["last"]))
        return len(lines)

    # --- (B) candidates --------------------------------------------------------------------
    _PENDING = "(last_clustered IS NULL OR last_seen > last_clustered)"

    def pending_rows(self, rule: str) -> list[sqlite3.Row]:
        return self._q(f"SELECT * FROM log_lines WHERE rule = ? AND {self._PENDING} ORDER BY first_seen, id", (rule,))

    def muted_fingerprints(self) -> set[str]:
        return {r[0] for r in self._q("SELECT incident_fingerprint FROM known_noop_patterns WHERE muted_at IS NOT NULL")}

    def incident_for_line_fp(self, line_fp: str) -> sqlite3.Row | None:
        rows = self._q(
            """SELECT i.* FROM log_lines l JOIN incidents i ON i.id = l.incident_id
               WHERE l.line_fingerprint = ? ORDER BY i.last_seen DESC, i.id DESC LIMIT 1""", (line_fp,))
        return rows[0] if rows else None

    def link_recurrences(self, rule: str, now: float, active_s: int) -> dict[str, int]:
        """§4B fast path: recurrences of active incidents, muted fingerprints, and orphans already
        judged in this bucket never reach the model."""
        stats = {"recurrences": 0, "muted": 0, "orphans": 0}
        muted = self.muted_fingerprints()
        with self.tx():
            rows = self.db.execute(f"SELECT * FROM log_lines WHERE rule = ? AND {self._PENDING}", (rule,)).fetchall()
            for r in rows:
                new_occ = max(0, r["occurrences"] - r["clustered_occurrences"])
                inc = self.db.execute(
                    """SELECT i.* FROM log_lines l JOIN incidents i ON i.id = l.incident_id
                       WHERE l.line_fingerprint = ? ORDER BY i.last_seen DESC, i.id DESC LIMIT 1""",
                    (r["line_fingerprint"],)).fetchone()
                if inc is not None and inc["incident_fingerprint"] in muted:
                    self._stamp(r, incident_id=inc["id"], noop_pattern=inc["incident_fingerprint"])
                    stats["muted"] += 1
                elif inc is not None and inc["last_seen"] >= now - active_s:
                    self.db.execute("UPDATE incidents SET occurrences = occurrences + ?, last_seen = MAX(last_seen, ?) "
                                    "WHERE id = ?", (new_occ, r["last_seen"], inc["id"]))
                    self._stamp(r, incident_id=inc["id"])
                    stats["recurrences"] += 1
                elif r["orphaned"] and r["incident_id"] is None:
                    self._stamp(r)
                    stats["orphans"] += 1
        return stats

    def _stamp(self, r: sqlite3.Row, *, incident_id: int | None = None, noop_pattern: str | None = None) -> None:
        self.db.execute(
            """UPDATE log_lines SET last_clustered = last_seen, clustered_occurrences = occurrences,
                   incident_id = COALESCE(?, incident_id), noop_pattern = COALESCE(?, noop_pattern) WHERE id = ?""",
            (incident_id, noop_pattern, r["id"]))

    def candidates(self, rule: str, cap: int) -> list[Candidate]:
        rows = self._q(f"SELECT * FROM log_lines WHERE rule = ? AND {self._PENDING} ORDER BY first_seen, id LIMIT ?",
                       (rule, cap))
        return [Candidate(id=r["id"], line_fingerprint=r["line_fingerprint"], text=r["text"],
                          labels=json.loads(r["labels"]), occurrences=r["occurrences"],
                          new_occurrences=max(0, r["occurrences"] - r["clustered_occurrences"]),
                          last_seen=r["last_seen"], first_seen=r["first_seen"]) for r in rows]

    def count_pending(self, rule: str | None = None) -> int:
        if rule is None:
            return self._q(f"SELECT COUNT(*) FROM log_lines WHERE {self._PENDING}")[0][0]
        return self._q(f"SELECT COUNT(*) FROM log_lines WHERE rule = ? AND {self._PENDING}", (rule,))[0][0]

    def active_incidents(self, now: float, active_s: int, cap: int, samples: int) -> list[ActiveIncident]:
        rows = self._q("""SELECT * FROM incidents WHERE last_seen >= ? AND severity != 'noop'
                          ORDER BY last_seen DESC, id DESC LIMIT ?""", (now - active_s, cap))
        muted = self.muted_fingerprints()
        out = []
        for r in rows:
            if r["incident_fingerprint"] in muted:
                continue
            out.append(ActiveIncident(id=r["id"], slug=r["slug"], severity=r["severity"], summary=r["summary"] or "",
                                      samples=json.loads(r["sample_lines"] or "[]")[:samples]))
        return out

    # --- (D) dispatch ----------------------------------------------------------------------
    def get_incident(self, iid: int) -> sqlite3.Row | None:
        rows = self._q("SELECT * FROM incidents WHERE id = ?", (iid,))
        return rows[0] if rows else None

    def is_active(self, iid: int, now: float, active_s: int) -> bool:
        r = self.get_incident(iid)
        return r is not None and r["last_seen"] >= now - active_s

    def find_active_incident(self, ifp: str, now: float, active_s: int) -> int | None:
        rows = self._q("""SELECT id FROM incidents WHERE incident_fingerprint = ? AND last_seen >= ?
                          ORDER BY last_seen DESC, id DESC LIMIT 1""", (ifp, now - active_s))
        return rows[0][0] if rows else None

    def create_incident(self, ifp: str, g: Grouping, *, rule: str, now: float, first_seen: float, last_seen: float,
                        occurrences: int, status: str, samples: list[str], triage_model: str,
                        status_reason: str | None = None) -> int:
        cur = self._x(
            """INSERT INTO incidents (incident_fingerprint, rule, slug, severity, confidence, occurrences, first_seen,
                   last_seen, root_cause, summary, affected_files, is_known_noop, noop_reason, sample_lines, status,
                   status_reason, triage_model, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ifp, rule, g.slug, g.severity, g.confidence, occurrences, first_seen, last_seen, g.root_cause, g.summary,
             json.dumps(g.affected_files), int(g.is_known_noop), g.noop_reason, json.dumps(samples), status,
             status_reason, triage_model, now))
        return cur.lastrowid

    def bump_incident(self, iid: int, add_occ: int, last_seen: float) -> None:
        self._x("UPDATE incidents SET occurrences = occurrences + ?, last_seen = MAX(last_seen, ?) WHERE id = ?",
                (add_occ, last_seen, iid))

    def set_fields(self, iid: int, **fields: Any) -> None:
        bad = set(fields) - _INCIDENT_FIELDS
        if bad:
            raise ValueError(f"unknown incident fields: {bad}")
        if not fields:
            return
        cols = ", ".join(f"{k} = ?" for k in fields)
        self._x(f"UPDATE incidents SET {cols} WHERE id = ?", (*fields.values(), iid))

    def set_status(self, iid: int, status: str, **fields: Any) -> None:
        self.set_fields(iid, status=status, **fields)

    def attach_lines(self, line_ids: list[int], incident_id: int) -> None:
        with self.tx():
            for lid in line_ids:
                self.db.execute("""UPDATE log_lines SET incident_id = ?, last_clustered = last_seen,
                                       clustered_occurrences = occurrences, orphaned = 0 WHERE id = ?""",
                                (incident_id, lid))

    def mark_considered(self, line_ids: list[int]) -> None:
        with self.tx():
            for lid in line_ids:
                self.db.execute("""UPDATE log_lines SET last_clustered = last_seen, clustered_occurrences = occurrences,
                                       orphaned = 1 WHERE id = ?""", (lid,))

    def record_noop(self, ifp: str, reason: str | None, now: float, occurrences: int = 1) -> None:
        self._x("""INSERT INTO known_noop_patterns (incident_fingerprint, reason, last_seen, occurrences)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT (incident_fingerprint) DO UPDATE SET
                       reason = COALESCE(excluded.reason, reason), last_seen = excluded.last_seen,
                       occurrences = occurrences + excluded.occurrences""", (ifp, reason, now, occurrences))

    def mute(self, ifp: str, reason: str, now: float) -> None:
        self._x("""INSERT INTO known_noop_patterns (incident_fingerprint, reason, last_seen, occurrences, muted_at)
                   VALUES (?, ?, ?, 0, ?)
                   ON CONFLICT (incident_fingerprint) DO UPDATE SET muted_at = excluded.muted_at,
                       reason = excluded.reason""", (ifp, reason, now, now))

    def is_muted(self, ifp: str) -> bool:
        return bool(self._q("SELECT 1 FROM known_noop_patterns WHERE incident_fingerprint = ? AND muted_at IS NOT NULL",
                            (ifp,)))

    # --- fix attempts ------------------------------------------------------------------------
    def incidents_with_status(self, status: str) -> list[sqlite3.Row]:
        return self._q("SELECT * FROM incidents WHERE status = ? ORDER BY id", (status,))

    def recorded_branch(self, ifp: str) -> str | None:
        rows = self._q("""SELECT bot_branch FROM incidents WHERE incident_fingerprint = ? AND bot_branch IS NOT NULL
                          ORDER BY id DESC LIMIT 1""", (ifp,))
        return rows[0][0] if rows else None

    def last_pushed_sha(self, branch: str) -> str | None:
        rows = self._q("""SELECT bot_branch_sha FROM incidents WHERE bot_branch = ? AND bot_branch_sha IS NOT NULL
                          ORDER BY attempt_finished_at DESC, id DESC LIMIT 1""", (branch,))
        return rows[0][0] if rows else None

    def prior_fix_for(self, ifp: str, exclude_id: int, since: float) -> sqlite3.Row | None:
        """An open bot PR, or a succeeded draft from the last 24h, for this symptom (§4D)."""
        rows = self._q("""SELECT * FROM incidents WHERE incident_fingerprint = ? AND id != ?
                              AND ((pr_url IS NOT NULL AND status = 'succeeded')
                                   OR (status = 'succeeded' AND attempt_finished_at >= ?))
                          ORDER BY id DESC LIMIT 1""", (ifp, exclude_id, since))
        return rows[0] if rows else None

    def incidents_created_since(self, since: float) -> int:
        return self._q("SELECT COUNT(*) FROM incidents WHERE created_at >= ? AND severity != 'noop'", (since,))[0][0]

    # --- budgets -----------------------------------------------------------------------------
    def try_consume(self, kind: str, now: float, hourly: int, daily: int) -> bool:
        h = time.strftime("h%Y%m%d%H", time.gmtime(now))
        d = time.strftime("d%Y%m%d", time.gmtime(now))
        with self.tx():
            def count(w: str) -> int:
                row = self.db.execute("SELECT count FROM budget_counters WHERE kind = ? AND window = ?",
                                      (kind, w)).fetchone()
                return row[0] if row else 0
            if count(h) >= hourly or count(d) >= daily:
                return False
            for w in (h, d):
                self.db.execute("""INSERT INTO budget_counters (kind, window, count) VALUES (?, ?, 1)
                                   ON CONFLICT (kind, window) DO UPDATE SET count = count + 1""", (kind, w))
        return True

    def budget_used(self, kind: str, now: float) -> tuple[int, int]:
        h = time.strftime("h%Y%m%d%H", time.gmtime(now))
        d = time.strftime("d%Y%m%d", time.gmtime(now))
        vals = []
        for w in (h, d):
            rows = self._q("SELECT count FROM budget_counters WHERE kind = ? AND window = ?", (kind, w))
            vals.append(rows[0][0] if rows else 0)
        return vals[0], vals[1]

    # --- resume ------------------------------------------------------------------------------
    def load_resume(self, rule: str) -> float | None:
        rows = self._q("SELECT last_processed_at FROM tailer_progress WHERE rule = ?", (rule,))
        return rows[0][0] if rows else None

    def save_resume(self, rule: str, ts: float, success_at: float | None = None) -> None:
        self._x("""INSERT INTO tailer_progress (rule, last_processed_at, last_success_at) VALUES (?, ?, ?)
                   ON CONFLICT (rule) DO UPDATE SET last_processed_at = excluded.last_processed_at,
                       last_success_at = COALESCE(excluded.last_success_at, last_success_at)""",
                (rule, ts, success_at))

    def last_success(self) -> dict[str, float | None]:
        return {r["rule"]: r["last_success_at"] for r in self._q("SELECT * FROM tailer_progress")}

    # --- periodic ------------------------------------------------------------------------------
    def retention_sweep(self, cutoff: float, now: float) -> tuple[int, int]:
        with self.tx():
            n_lines = self.db.execute("DELETE FROM log_lines WHERE last_seen < ?", (cutoff,)).rowcount
            n_inc = self.db.execute(
                """UPDATE incidents SET sample_lines = '[]', agent_log = NULL, narrative = NULL, smoke_output = NULL,
                       content_expired_at = ? WHERE last_seen < ? AND content_expired_at IS NULL""",
                (now, cutoff)).rowcount
            self.db.execute("DELETE FROM budget_counters WHERE window < ?",
                            (time.strftime("d%Y%m%d", time.gmtime(cutoff)),))
        return n_lines, n_inc

    def meta_get(self, key: str) -> str | None:
        rows = self._q("SELECT value FROM meta WHERE key = ?", (key,))
        return rows[0][0] if rows else None

    def meta_set(self, key: str, value: str) -> None:
        self._x("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, value))

    def noop_incidents_since(self, since: float) -> list[sqlite3.Row]:
        return self._q("SELECT * FROM incidents WHERE severity = 'noop' AND last_seen >= ? ORDER BY last_seen DESC",
                       (since,))

    def backlog(self, now: float, active_s: int) -> list[sqlite3.Row]:
        return self._q("""SELECT * FROM incidents WHERE severity != 'noop' AND last_seen >= ?
                          ORDER BY last_seen DESC""", (now - active_s,))

    def recent_incidents(self, limit: int = 50) -> list[sqlite3.Row]:
        return self._q("SELECT * FROM incidents ORDER BY id DESC LIMIT ?", (limit,))

    def gauges(self, now: float, active_s: int) -> dict[str, int]:
        return {
            "active_incidents": self._q("SELECT COUNT(*) FROM incidents WHERE last_seen >= ? AND severity != 'noop'",
                                        (now - active_s,))[0][0],
            "orphan_lines": self._q("SELECT COUNT(*) FROM log_lines WHERE orphaned = 1")[0][0],
            "pending_lines": self.count_pending(),
            "fix_attempts_in_flight": self._q("SELECT COUNT(*) FROM incidents WHERE status IN ('pending','running')")[0][0],
        }

    def close(self) -> None:
        with self.lock:
            self.db.close()


def cap_text(text: str, cap: int) -> str:
    """Keep head AND tail: runtimes print the exception last, so a long traceback's tail is the signal."""
    if len(text) <= cap:
        return text
    head = cap // 4
    tail = cap - head
    return f"{text[:head]}\n…[{len(text) - cap} chars cut]…\n{text[-tail:]}"


def row_dict(r: sqlite3.Row | None) -> dict[str, Any] | None:
    if r is None:
        return None
    d = dict(r)
    for k in ("affected_files", "sample_lines"):
        if k in d and isinstance(d[k], str):
            try:
                d[k] = json.loads(d[k])
            except json.JSONDecodeError:
                pass
    return d


def is_final(status: str) -> bool:
    return status in Status.FINAL
