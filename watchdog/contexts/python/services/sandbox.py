"""Sandbox — an isolated copy of the app where a fix can be drafted and tested
without touching your working tree. Here it's a temp directory + a subprocess;
swap for a container/VM (ESSENCE §4E). The non-negotiable is pristine + isolated.

A coding agent may change the copy either way: by handing files to
`write_files`, or by editing files under `self.dir` directly (as a CLI agent
does). `diff()` and `changed_files()` compare the whole copy against the
snapshot taken when it was made, so both ways are seen."""
from __future__ import annotations

import difflib
import os
import shutil
import subprocess
import sys
import tempfile


class LocalSandbox:
    def __init__(self, src_root: str) -> None:
        self.src_root = src_root
        self.dir = tempfile.mkdtemp(prefix="watchdog-sandbox-")
        shutil.copytree(os.path.join(src_root, "app"), os.path.join(self.dir, "app"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        self._orig = self._snapshot()

    def _snapshot(self) -> dict[str, str]:
        """Every text file under app/ by relative path (caches and binary files skipped)."""
        out = {}
        for d, dirs, names in os.walk(os.path.join(self.dir, "app")):
            dirs[:] = sorted(x for x in dirs if x != "__pycache__")
            for n in sorted(names):
                p = os.path.join(d, n)
                try:
                    with open(p, encoding="utf-8") as f:
                        out[os.path.relpath(p, self.dir).replace(os.sep, "/")] = f.read()
                except (UnicodeDecodeError, OSError):
                    continue
        return out

    def write_files(self, files: dict[str, str]) -> None:
        root = os.path.realpath(self.dir)
        for rel, content in files.items():
            p = os.path.realpath(os.path.join(root, rel))
            if not p.startswith(root + os.sep):
                raise ValueError(f"path escapes the sandbox: {rel}")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)

    def run_tests(self) -> tuple[bool, str]:
        env = dict(os.environ, APP_LOG=os.path.join(self.dir, "sandbox.log"))
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "app/tests", "-t", "."],
            cwd=self.dir, env=env, capture_output=True, text=True,
        )
        return proc.returncode == 0, proc.stdout + proc.stderr

    def changed_files(self) -> dict[str, str]:
        """{path: new contents} for every file added or changed since the copy was made."""
        now = self._snapshot()
        return {rel: text for rel, text in now.items() if self._orig.get(rel) != text}

    def diff(self) -> str:
        """A unified diff of the copy against the snapshot; `git apply` accepts it."""
        now = self._snapshot()
        chunks = []
        for rel in sorted(set(self._orig) | set(now)):
            a, b = self._orig.get(rel), now.get(rel)
            if a == b:
                continue
            for line in difflib.unified_diff(
                (a or "").splitlines(keepends=True), (b or "").splitlines(keepends=True),
                fromfile=f"a/{rel}" if a is not None else "/dev/null",
                tofile=f"b/{rel}" if b is not None else "/dev/null",
            ):
                chunks.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
        return "".join(chunks)

    def cleanup(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)
