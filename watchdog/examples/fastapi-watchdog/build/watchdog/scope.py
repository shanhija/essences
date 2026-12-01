"""The orchestrator's own diff check (§4F): the prompt only asks, this enforces. Pure."""
from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass

from .fingerprint import parse_diff

_CI_DIRS = re.compile(r"(^|/)(\.github|\.gitlab|\.circleci|\.buildkite|\.devcontainer)/")
_CI_BUILD = re.compile(
    r"(^|/)(\.gitlab-ci\.yml|Jenkinsfile|azure-pipelines\.yml"
    r"|Dockerfile[^/]*|[^/]*\.dockerfile|docker-compose[^/]*\.ya?ml|compose[^/]*\.ya?ml|Makefile"
    r"|requirements[^/]*\.txt|pyproject\.toml|setup\.py|setup\.cfg|tox\.ini|noxfile\.py|Pipfile(\.lock)?"
    r"|poetry\.lock|uv\.lock|package(-lock)?\.json|yarn\.lock|pnpm-lock\.yaml|go\.mod|go\.sum|Cargo\.(toml|lock)"
    r"|\.pre-commit-config\.yaml|conftest\.py|pytest\.ini|\.coveragerc)$")


def is_test_file(path: str) -> bool:
    parts = path.split("/")
    name = parts[-1]
    if any(p in ("tests", "test", "__tests__", "spec") for p in parts[:-1]):
        return True
    return bool(re.match(r"(test_.*|.*_test|.*\.test|.*\.spec)\.[A-Za-z0-9]+$", name))


def is_ci_or_build(path: str) -> bool:
    return bool(_CI_BUILD.search(path) or _CI_DIRS.search(path))


def _norm(p: str) -> str:
    p = p.strip().strip("'\"").replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


def match_suspected(suspected: list[str], checkout_files: list[str]) -> list[str]:
    """Match suspected files to the checkout by path suffix; drop any that match nothing.
    (A traceback path like /srv/app/main.py matches app/main.py.)"""
    out: list[str] = []
    for s in suspected:
        s = _norm(s)
        if not s:
            continue
        for f in checkout_files:
            if f == s or s.endswith("/" + f) or f.endswith("/" + s):
                if f not in out:
                    out.append(f)
    return out


@dataclass
class ScopeCheck:
    ok: bool
    reason: str | None = None


def check_diff(diff: str, matched_files: list[str], *, max_lines: int, max_files: int) -> ScopeCheck:
    changes = parse_diff(diff)
    problems: list[str] = []
    allowed_dirs = {posixpath.dirname(f) for f in matched_files}
    non_test = [c for c in changes if not is_test_file(c.path)]
    for c in changes:
        if is_ci_or_build(c.path):
            problems.append(f"touches CI/build configuration: {c.path}")
    if matched_files:
        for c in non_test:
            if c.path not in matched_files and posixpath.dirname(c.path) not in allowed_dirs:
                problems.append(f"outside the allowed scope: {c.path} (allowed: {', '.join(matched_files)}, "
                                f"their directories, and test files)")
    if len(non_test) > max_files:
        problems.append(f"{len(non_test)} non-test files changed (budget {max_files})")
    lines = sum(c.changed_lines for c in non_test)
    if lines > max_lines:
        problems.append(f"{lines} non-test lines changed (budget {max_lines})")
    return ScopeCheck(ok=not problems, reason="; ".join(problems) or None)
