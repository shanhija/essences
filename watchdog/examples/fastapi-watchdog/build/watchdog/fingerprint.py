"""Fingerprints (ESSENCE §5, Appendix F) plus the small diff / naming helpers built on them.

Everything here is pure: no I/O, no clock, no randomness.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

# --- line normalization (Appendix F, applied IN ORDER, most specific first) -----------------

# Stops for "the end of a token" in URLs / paths: whitespace, quotes, commas, closing brackets.
_STOP = r"\s\"'`,;)\]}<>"

_RULES: list[tuple[re.Pattern[str], str]] = [
    # 1 ISO-8601 timestamp, incl. the "space + comma millis" python logging form
    (re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?"), "<TS>"),
    # 2 bare ISO date
    (re.compile(r"\b\d{4}-\d{2}-\d{2}\b"), "<DATE>"),
    # 3 UUID
    (re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"), "<UUID>"),
    # 4 URL: keep scheme+host, mask path+query (only when there is a path or query)
    (re.compile(rf"\b([a-zA-Z][a-zA-Z0-9+.-]*://[^/?{_STOP}]+)(?:[/?](?!<PATH>)[^{_STOP}]*)"), r"\1/<PATH>"),
    # 5a absolute / request path with >= 2 segments (any query). Must not re-match rule 4's output:
    #     the lookbehind rejects a path glued to a host / word / placeholder.
    (re.compile(rf"(?<![\w<>/.:@-])/[^/?{_STOP}]+(?:/[^/?{_STOP}]*)+(?:\?[^{_STOP}]*)?"), "<PATH>"),
    # 5b relative path with >= 2 segments ending in a file extension (app/main.py)
    (re.compile(r"(?<![\w<>/.-])[\w.-]+(?:/[\w.-]+)+\.[A-Za-z0-9]{1,8}\b"), "<PATH>"),
    # 6 hex address
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<HEX>"),
    # 7 python traceback frame
    (re.compile(r'File "[^"]*", line \d+'), 'File "<F>", line <N>'),
    # 8 bare "line N"
    (re.compile(r"\bline \d+\b"), "line <N>"),
    # 9 IPv4
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "<IP>"),
    # 10 epoch seconds / millis
    (re.compile(r"\b\d{10,13}\b"), "<EPOCH>"),
    # 11 long digit runs, ignoring word boundaries (job_123456 -> job_<NUM>)
    (re.compile(r"\d{6,}"), "<NUM>"),
]
_WS = re.compile(r"\s+")


def normalize(line: str) -> str:
    s = line.strip()
    for pattern, repl in _RULES:
        s = pattern.sub(repl, s)
    return _WS.sub(" ", s).strip()


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8", "replace")).hexdigest()


def line_fingerprint(line: str) -> str:
    return sha256(normalize(line))


def incident_fingerprint(line_fps) -> str:
    return sha256("\n".join(sorted(set(line_fps))))


# --- diffs ---------------------------------------------------------------------------------

_HUNK = re.compile(r"^@@ .* @@")


def normalize_diff(diff: str) -> str:
    out: list[str] = []
    for raw in diff.splitlines():
        if raw.startswith("diff --git ") or raw.startswith("--- ") or raw.startswith("+++ "):
            out.append(raw.rstrip())
        elif raw.startswith("index ") or raw.startswith("similarity index") or raw.startswith("new file mode") \
                or raw.startswith("deleted file mode") or raw.startswith("old mode") or raw.startswith("new mode"):
            continue
        elif _HUNK.match(raw):
            out.append("@@")
        elif raw.startswith("+") or raw.startswith("-"):
            body = _WS.sub(" ", raw[1:]).strip()
            out.append(raw[0] + body)
        # context lines, "\ No newline at end of file", etc. are dropped
    return "\n".join(out)


def patch_fingerprint(diff: str) -> str:
    return sha256(normalize_diff(diff))


@dataclass
class FileChange:
    path: str
    added: int = 0
    removed: int = 0

    @property
    def changed_lines(self) -> int:
        # A modified line shows up as one "-" plus one "+"; count it once.
        return max(self.added, self.removed)


def parse_diff(diff: str) -> list[FileChange]:
    """Changed files (new path, or old path for deletions) with added/removed line counts."""
    files: list[FileChange] = []
    cur: FileChange | None = None
    in_hunk = False
    for raw in diff.splitlines():
        if raw.startswith("diff --git "):
            m = re.match(r"diff --git a/(.+?) b/(.+)$", raw)
            cur = FileChange(m.group(2) if m else raw[11:])
            files.append(cur)
            in_hunk = False
        elif cur is None:
            continue
        elif raw.startswith("+++ ") and not in_hunk:
            p = raw[4:].strip()
            if p != "/dev/null":
                cur.path = p[2:] if p.startswith("b/") else p
        elif raw.startswith("--- ") and not in_hunk:
            p = raw[4:].strip()
            if p != "/dev/null" and cur.path is None:
                cur.path = p[2:] if p.startswith("a/") else p
        elif raw.startswith("@@"):
            in_hunk = True
        elif in_hunk and raw.startswith("+"):
            cur.added += 1
        elif in_hunk and raw.startswith("-"):
            cur.removed += 1
    return files


def changed_files(diff: str) -> list[str]:
    return [f.path for f in parse_diff(diff)]


# --- naming --------------------------------------------------------------------------------

def slugify(slug: str, cap: int = 40) -> str:
    s = re.sub(r"[^a-z0-9-]", "-", (slug or "").lower())
    s = re.sub(r"-{2,}", "-", s).strip("-")
    if len(s) > cap:
        cut = s[:cap]
        if s[cap] != "-" and "-" in cut:
            cut = cut[: cut.rfind("-")]
        s = cut.strip("-")
    return s or "incident"


def bot_branch(slug: str, ifp: str) -> str:
    return f"bot/{slugify(slug)}-{ifp[:8]}"
