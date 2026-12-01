#!/usr/bin/env python3
"""End-to-end demo + acceptance check for the closed loop, colored and paced
for screen recording, so a single run tells the whole story (problem → the
prompt → the fix → the loop closed).

    python3 demo.py              # colored + paced, good for recording a GIF
    DEMO_FAST=1 python3 demo.py  # no pauses (quick check / acceptance)
    NO_COLOR=1 python3 demo.py   # plain text

Run it after the agent has built watchdog.py. The repo's app/ is left untouched,
so it's repeatable. Exits non-zero on any failure (so it doubles as the test).

It checks your wiring against the stand-ins shipped in services/ (FakeTriage and
CannedCodingAgent): it adds three lines to the log that they classify differently,
so the watchdog's gates have something to decide. With a real triage model or
coding agent, run your own acceptance against a real error (ESSENCE §14).
"""
import hashlib
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(ROOT, "app.log")
PRS = os.path.join(ROOT, ".prs")
FAST = bool(os.environ.get("DEMO_FAST"))
PROMPT = "Build me a service from this essence in this context."
WATCHDOG_TIMEOUT = 300  # seconds; the watchdog here is one pass that exits (AGENTS.md)
SURFACED = ("WARN", "WARNING", "ERROR")
# Lines a real log also contains. The app only ever logs the one bug, so without these the
# watchdog's gates never decide anything. FakeTriage classifies each one differently.
NOISE = [
    ("WARN", "cache: benign miss on cold start"),            # noop/high: no fix, no PR (§4D, §9)
    ("WARN", "scheduler: queue depth above soft limit"),     # low/low: report only (§9)
    ("ERROR", "ZeroDivisionError on empty batch (app/ingest.py)"),  # medium/high, canned fix fails the tests (§4F)
]
FAILED = []

# --- color ---------------------------------------------------------------
_COLOR = (bool(os.environ.get("FORCE_COLOR")) or sys.stdout.isatty()) and not os.environ.get("NO_COLOR")


def _c(code):
    return (lambda s: f"\033[{code}m{s}\033[0m") if _COLOR else (lambda s: s)


bold = _c("1")
dim = _c("2")
red = _c("31")
green = _c("32")
yellow = _c("33")
cyan = _c("36")
brgreen = _c("92")
brred = _c("91")


def chip(text, bg):
    return f"\033[1;97;{bg}m {text} \033[0m" if _COLOR else f"[{text}]"


def rule(width=66):
    return dim("─" * width)


def pause(seconds):
    if not FAST:
        time.sleep(seconds)


def type_out(text, code="1;97", delay=0.022):
    if _COLOR:
        sys.stdout.write(f"\033[{code}m")
    for ch in text:
        sys.stdout.write(ch)
        sys.stdout.flush()
        if not FAST:
            time.sleep(delay)
    if _COLOR:
        sys.stdout.write("\033[0m")
    sys.stdout.write("\n")
    sys.stdout.flush()


def step(n, title, bg):
    print()
    print(f"{chip(n, bg)} {bold(title)}")
    print(rule())


def fail(msg):
    sys.stdout.flush()
    raise SystemExit(brred(msg))


def log_lines(log_path):
    if not os.path.exists(log_path):
        return []
    with open(log_path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def error_texts(log_path):
    return [l["text"] for l in log_lines(log_path) if l.get("level") == "ERROR"]


def parse_pr(path):
    raw = open(path, encoding="utf-8").read()
    head = [l for l in raw.split("```diff", 1)[0].splitlines() if l.strip()]
    title = head[0].lstrip("#").strip() if head else ""
    body = head[1].strip() if len(head) > 1 else ""
    diff = ""
    if "```diff" in raw:
        diff = raw.split("```diff", 1)[1].split("\n", 1)[1].rsplit("```", 1)[0]
    return title, body, diff


def render_diff(diff):
    for line in diff.splitlines():
        if line.startswith(("+++", "---", "diff --git")):
            out = bold(line)
        elif line.startswith("@@"):
            out = cyan(line)
        elif line.startswith("+"):
            out = green(line)
        elif line.startswith("-"):
            out = red(line)
        else:
            out = dim(line)
        print("   " + out)
        pause(0.03)


def check(ok, claim):
    """Explicit rather than `assert`, so `python3 -O` can't turn a failure into a pass."""
    print("   " + (green("✓ ") if ok else brred("✗ ")) + claim)
    if not ok:
        FAILED.append(claim)


def tree_hash(top):
    h = hashlib.sha256()
    for d, dirs, names in os.walk(top):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        for n in sorted(names):
            p = os.path.join(d, n)
            h.update(os.path.relpath(p, top).encode() + b"\0")
            with open(p, "rb") as f:
                h.update(f.read())
    return h.hexdigest()


def find_prs(prs_dir):
    """Every PR the code host recorded, by its path under .prs/, whatever slug the watchdog chose."""
    found = []
    for d, dirs, names in os.walk(prs_dir):
        dirs.sort()
        if "pr.md" in names:
            found.append(os.path.relpath(d, prs_dir))
    return sorted(found)


def pr_files(pr):
    p = os.path.join(PRS, pr, "files.json")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def parse_reports(stdout):
    """(slug, severity, fix status) for each report the stand-in notifier printed."""
    out = []
    for block in stdout.split("--- INCIDENT REPORT")[1:]:
        m = re.search(r"incident\s*:\s*(\S+)\s+\[([^/\]]*)/", block)
        f = re.search(r"\n\s*fix\s*:\s*(.*)", block)
        if m:
            out.append((m.group(1), m.group(2).strip().lower(), f.group(1).strip() if f else ""))
    return out


def run_watchdog(cwd, env=None):
    try:
        return subprocess.run([sys.executable, "watchdog.py"], cwd=cwd, capture_output=True, text=True,
                              env=env, timeout=WATCHDOG_TIMEOUT)
    except subprocess.TimeoutExpired:
        fail(f"watchdog.py was still running after {WATCHDOG_TIMEOUT}s. The demo expects one pass "
             "that exits, not a polling loop (AGENTS.md).")


def context_copy(tmp, app_from, log_text):
    """A copy of this context with another app/ and log, so the watchdog can run on it in isolation."""
    ctx = os.path.join(tmp, "ctx")
    shutil.copytree(ROOT, ctx, ignore=shutil.ignore_patterns(".prs", "app.log", "app", "__pycache__"))
    shutil.copytree(app_from, os.path.join(ctx, "app"), ignore=shutil.ignore_patterns("__pycache__"))
    with open(os.path.join(ctx, "app.log"), "w", encoding="utf-8") as f:
        f.write(log_text)
    return ctx


def quiet_on_clean_log():
    """A watchdog that really reads the logs does nothing when they hold no errors."""
    with tempfile.TemporaryDirectory() as tmp:
        line = json.dumps({"ts": time.time(), "level": "INFO", "text": "ingest: starting batch"}) + "\n"
        ctx = context_copy(tmp, os.path.join(ROOT, "app"), line)
        p = run_watchdog(ctx)
        return p.returncode == 0 and not find_prs(os.path.join(ctx, ".prs")) and not parse_reports(p.stdout)


def quiet_after_fix(merged_app, merged_log):
    """A second pass over the fixed app's own log: no new PR, nothing above low severity."""
    with tempfile.TemporaryDirectory() as tmp:
        with open(merged_log, encoding="utf-8") as f:
            ctx = context_copy(tmp, merged_app, f.read())
        p = run_watchdog(ctx)
        loud = [s for s, sev, _ in parse_reports(p.stdout) if sev in ("medium", "high")]
        return p.returncode == 0 and not find_prs(os.path.join(ctx, ".prs")) and not loud


def diff_is_what_merges(diff, merged_app):
    """The diff a human reviews must be the change that lands. Needs git; skipped if absent."""
    if not shutil.which("git"):
        return True
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(os.path.join(ROOT, "app"), os.path.join(tmp, "app"), ignore=shutil.ignore_patterns("__pycache__"))
        subprocess.run(["git", "init", "-q"], cwd=tmp)
        r = subprocess.run(["git", "apply", "-"], cwd=tmp, input=diff, text=True, capture_output=True)
        return bool(diff) and r.returncode == 0 and tree_hash(os.path.join(tmp, "app")) == merged_app


def unpriced_ids():
    records = runpy.run_path(os.path.join(ROOT, "app", "records.py"))["RECORDS"]
    return [r.get("id") for r in records if r.get("price") is None]


def main():
    print()
    print("   " + bold(cyan("watchdog-essence")) + dim("  ·  python context"))

    # --- 1) BEFORE ----------------------------------------------------------
    step(1, "BEFORE  —  run the buggy app; it logs errors", 41)
    if os.path.exists(LOG):
        os.remove(LOG)
    if os.path.isdir(PRS):
        shutil.rmtree(PRS)
    subprocess.run([sys.executable, "run_app.py"], cwd=ROOT, check=True)
    before = error_texts(LOG)
    for e in before:
        print("   " + brred("✗") + " " + e)
        pause(0.3)
    if not before:
        fail("expected the buggy app to log errors (has app/ been changed? `git checkout -- app` restores it)")
    pause(0.9)

    # --- 2) THE PROMPT ------------------------------------------------------
    step(2, "THE PROMPT  —  hand your coding agent the essence + one line", 45)
    pause(0.4)
    print()
    print("   " + dim("So you tell your coding agent (tested with Claude Code):"))
    print()
    sys.stdout.write("   " + dim("you") + " " + _c("35")("▸") + " ")
    type_out(f'"{PROMPT}"')
    pause(0.5)
    print()
    print("   " + dim("→ a coding agent reads ") + cyan("ESSENCE.md") + dim(" + ") + cyan("AGENTS.md")
          + dim(" and writes ") + cyan("watchdog.py") + dim("."))
    print("   " + dim("  (try it yourself; here we just run the watchdog it produces.)"))
    pause(0.9)

    # --- 3) WATCHDOG --------------------------------------------------------
    step(3, "WATCHDOG  —  read the logs, draft a fix, open a PR", 44)
    print("   " + dim("running watchdog.py …"))
    app_before = tree_hash(os.path.join(ROOT, "app"))
    with open(LOG, "a", encoding="utf-8") as f:
        for level, text in NOISE:
            f.write(json.dumps({"ts": time.time(), "level": level, "text": text}) + "\n")
    with tempfile.TemporaryDirectory(prefix="watchdog-tmp-") as sandbox_tmp:
        proc = run_watchdog(ROOT, env=dict(os.environ, TMPDIR=sandbox_tmp, TEMP=sandbox_tmp, TMP=sandbox_tmp))
        sandboxes_left = os.listdir(sandbox_tmp)
    if proc.returncode != 0:
        sys.stdout.write(proc.stdout)
        sys.stdout.flush()
        sys.stderr.write(proc.stderr)
        fail("watchdog.py is not built yet, or it crashed (traceback above). See AGENTS.md.")
    prs = find_prs(PRS)
    if not prs:
        sys.stdout.write(proc.stdout)
        fail("the watchdog opened no pull request (expected one under .prs/).")
    # The one to merge: the first PR that is not a decoy fix (a later check fails if there are more).
    pr = next((p for p in prs if "app/decoy.py" not in pr_files(p)), prs[0])
    title, body, diff = parse_pr(os.path.join(PRS, pr, "pr.md"))
    pause(0.4)
    print()
    print("   " + green("✓") + " " + bold("watchdog opened a pull request") + dim(f"  ({pr})"))
    if body:
        print("   " + dim("  root cause: ") + body)
    print()
    print("   " + dim("patch ") + rule(58))
    pause(1.0)
    render_diff(diff)
    print("   " + rule(64))
    print("   " + dim("note: here, triage and the fix are deterministic stand-ins (no API key)."))
    print()
    reports = parse_reports(proc.stdout)
    slugs = [s for s, _, _ in reports]
    check(tree_hash(os.path.join(ROOT, "app")) == app_before, "the real working tree is untouched (§2)")
    check(len(prs) == 1, f"exactly one PR, none for noise or a failing fix (§9, §4F): got {prs}")
    check(any("smoke" in st.lower() and "fail" in st.lower() for _, _, st in reports),
          "the smoke gate ran: the broken fix is reported as failing the tests (§4F)")
    check(len(slugs) == len(set(slugs)) and len([1 for _, sev, _ in reports if sev != "noop"]) == 3,
          f"one report per incident (§10): got {slugs}")
    check(not sandboxes_left, "the sandbox was cleaned up")
    check(quiet_on_clean_log(), "a log with no errors produces no PR and no report")
    pause(1.0)

    # --- 4) MERGE + AFTER ---------------------------------------------------
    step(4, "MERGE the PR (you, the human) and re-run", 42)
    files = pr_files(pr)
    work = tempfile.mkdtemp(prefix="watchdog-merge-")
    try:
        shutil.copytree(os.path.join(ROOT, "app"), os.path.join(work, "app"), ignore=shutil.ignore_patterns("__pycache__"))
        for rel, content in files.items():
            p = os.path.join(work, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)
        merged_app = tree_hash(os.path.join(work, "app"))
        merged_log = os.path.join(work, "app.log")
        ran = subprocess.run(
            [sys.executable, "-c", "import app.ingest as m; m.main()"],
            cwd=work, env=dict(os.environ, APP_LOG=merged_log), capture_output=True, text=True,
        )
        lines = log_lines(merged_log)
        for l in lines:
            if l.get("level") in SURFACED:
                print("   " + yellow("! ") + dim(l["level"] + " ") + l["text"])
        if ran.returncode != 0:
            sys.stderr.write(ran.stderr)
        print()
        missing = unpriced_ids()
        check(ran.returncode == 0 and "Traceback" not in ran.stderr
              and not any("KeyError" in l.get("text", "") for l in lines),
              "the KeyError is gone: the job runs to the end with no KeyError and no traceback")
        check(all(any(l.get("level") in SURFACED and re.search(rf"(?<!\d){i}(?!\d)", l.get("text", "")) for l in lines)
                  for i in missing),
              f"each record without a price ({', '.join(map(str, missing))}) is named in the log at WARN or ERROR")
        tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "app/tests", "-t", "."],
                               cwd=work, env=dict(os.environ, APP_LOG=os.path.join(work, "t.log")), capture_output=True)
        check(tests.returncode == 0, "the merged code passes the app's own tests")
        check(diff_is_what_merges(diff, merged_app), "the diff a human reviews is the change that merges")
        check(quiet_after_fix(os.path.join(work, "app"), merged_log),
              "a second watchdog pass over the fixed app opens no PR and no medium or high incident")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    pause(0.7)
    if FAILED:
        fail(f"\nLoop not closed: {len(FAILED)} acceptance check(s) failed.")

    # --- finale -------------------------------------------------------------
    print()
    print(green("─" * 66))
    print("   " + brgreen(bold("✓  LOOP CLOSED")) + "   "
          + dim("the watchdog's PR fixed the code that produced the logs."))
    print(green("─" * 66))
    print("   " + dim("checked here: your wiring, both gates, one report per incident, an untouched tree, the patch."))
    print("   " + dim("canned here: triage and the fix (no LLM ran). The ../fastapi context needs real ones."))


if __name__ == "__main__":
    main()
