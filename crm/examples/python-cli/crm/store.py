"""The repository on disk: where the records are, reading them from the working tree or from the
git index, writing a file atomically, and running git. The records are
`companies/<slug>/company.md` under the root."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .model import ParseError, Record, parse

RECORDS = "companies"
RECORD_FILE = "company.md"
ROLLUP = "pipeline.md"


class Refused(Exception):
    """A change or a command that cannot go ahead; the message says why."""


def find_root() -> Path:
    """The repository the tool works on: CRM_ROOT if set, else the nearest folder upwards from the
    working directory that holds `companies/`, else the git top level, else the working
    directory."""
    if os.environ.get("CRM_ROOT"):
        return Path(os.environ["CRM_ROOT"]).resolve()
    here = Path.cwd().resolve()
    for folder in (here, *here.parents):
        if (folder / RECORDS).is_dir():
            return folder
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=here, capture_output=True,
                       text=True)
    return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else here


def relpath(slug: str) -> str:
    """The record's path relative to the root, with forward slashes."""
    return f"{RECORDS}/{slug}/{RECORD_FILE}"


def slugs(root: Path) -> List[str]:
    """Every folder under companies/ that holds a record, sorted."""
    base = root / RECORDS
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if (p / RECORD_FILE).is_file())


def read_text(root: Path, slug: str) -> str:
    """The record file's text exactly as it is on disk."""
    path = root / relpath(slug)
    if not path.is_file():
        raise Refused(f"no record {relpath(slug)}")
    return path.read_bytes().decode("utf-8")


def load(root: Path, slug: str) -> Record:
    """Parse one record from the working tree; refuse if it is missing or does not parse."""
    text = read_text(root, slug)
    try:
        return parse(text, slug, relpath(slug))
    except ParseError as e:
        raise Refused(f"{relpath(slug)} does not parse: {e}; fix it by hand first") from None


def load_all(root: Path) -> Tuple[List[Record], List[Tuple[str, ParseError]]]:
    """Every record in the working tree that parses, and the ones that do not."""
    return parse_all((relpath(s), read_text(root, s)) for s in slugs(root))


def parse_all(files) -> Tuple[List[Record], List[Tuple[str, ParseError]]]:
    """Parse (path, text) pairs into records, collecting the ones that do not parse."""
    records, broken = [], []
    for path, text in files:
        try:
            records.append(parse(text, Path(path).parent.name, path))
        except ParseError as e:
            broken.append((path, e))
    return records, broken


def is_record_path(path: str) -> bool:
    """True for a path of the form companies/<slug>/company.md."""
    parts = path.split("/")
    return len(parts) == 3 and parts[0] == RECORDS and parts[2] == RECORD_FILE


def staged_files(root: Path, only=None) -> Dict[str, str]:
    """The text of files as staged in the git index: every record, or the paths in `only`."""
    listed = git(root, "ls-files", "-s", "-z", "--", *(only or [RECORDS])).split("\0")
    entries = []
    for entry in filter(None, listed):
        meta, path = entry.split("\t", 1)
        if only or is_record_path(path):
            entries.append((path, meta.split()[1]))
    blobs = cat_blobs(root, [sha for _, sha in entries])
    return {path: blob for (path, _), blob in zip(entries, blobs) if blob is not None}


def cat_blobs(root: Path, specs: List[str]) -> List[Optional[str]]:
    """The contents of git objects (`<sha>` or `<commit>:<path>`), None for a missing one, read
    in one `git cat-file --batch` call."""
    if not specs:
        return []
    r = subprocess.run(["git", "cat-file", "--batch"], cwd=root, capture_output=True,
                       input="".join(s + "\n" for s in specs).encode())
    if r.returncode:
        raise Refused(f"git cat-file failed: {r.stderr.decode(errors='replace').strip()}")
    out, data, pos = [], r.stdout, 0
    for _ in specs:
        end = data.index(b"\n", pos)
        head = data[pos:end].split()
        if len(head) < 3 or head[1] in (b"missing", b"ambiguous"):
            out.append(None)
            pos = end + 1
            continue
        size = int(head[2])
        out.append(data[end + 1:end + 1 + size].decode("utf-8", errors="replace"))
        pos = end + 1 + size + 1
    return out


def git(root: Path, *args: str, check: bool = True) -> str:
    """Run git in the repository and return its output; refuse with git's message on failure."""
    r = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=root,
                       capture_output=True, text=True)
    if check and r.returncode:
        raise Refused(f"git {' '.join(args)} failed:\n{(r.stdout + r.stderr).strip()}")
    return r.stdout


def write_atomic(path: Path, text: str) -> None:
    """Write a file atomically: a temporary file in the same folder, then a rename. The file
    keeps its mode; a new file gets the usual readable mode rather than the owner-only mode
    temporary files are created with."""
    if path.exists():
        mode = path.stat().st_mode & 0o7777
    else:
        umask = os.umask(0)
        os.umask(umask)
        mode = 0o666 & ~umask
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
