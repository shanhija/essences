"""Checks on the repository's essences, standard library only:

    python3 -m unittest discover -s tests -v

- every essence folder has the format's skeleton (the sections an essence is expected to have);
- every relative link in every markdown file resolves;
- nothing that looks like personal data (an email address outside the reserved example domains,
  a social-network profile, a phone number) is in the text;
- the root README lists every essence;
- each reference build in <essence>/examples/<build>/ that names its command in a file
  ACCEPTANCE passes its essence's acceptance test in <essence>/context/acceptance.py.
"""
from __future__ import annotations

import re
import shlex
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ESSENCES = sorted(p.parent for p in ROOT.glob("*/ESSENCE.md"))
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache"}

# The skeleton every essence shares (heading text, case-insensitive), in this order.
SKELETON = [
    r"^## 0\. How to read",
    r"^## 1\. What it is",
    r"^## 2\. Operating principles",
    r"^## 3\. Core concepts",
    r"^## \d+\. Testing",
    r"^## \d+\. Lessons learned",
    r"^## \d+\. A phased way",
    r"^## \d+\. Adaptation checklist",
    r"^#{1,2} Appendi(ces|x A)",
]

LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
EMAIL = re.compile(r"\b[\w.+-]+@([\w-]+(?:\.[\w-]+)+)\b")
ALLOWED_EMAIL_DOMAINS = re.compile(r"(^|\.)(example|example\.com|example\.org|example\.net|example\.invalid|"
                                   r"test|invalid|localhost)$|^anthropic\.com$")
PROFILE = re.compile(r"linkedin\.com/in/|facebook\.com/(?!tr)|twitter\.com/\w|x\.com/\w", re.I)
PHONE = re.compile(r"(?<![\w.-])\+\d{1,3}[ -]?\(?\d{1,4}\)?(?:[ -]?\d{2,4}){2,4}(?![\w.-])")


def text_files():
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or SKIP_DIRS.intersection(path.relative_to(ROOT).parts):
            continue
        if path.suffix in (".md", ".py", ".ts", ".json", ".txt", ".yml", ".yaml", ".sh", ".toml"):
            yield path


class Format(unittest.TestCase):
    def test_there_are_essences(self):
        self.assertGreaterEqual(len(ESSENCES), 3)

    def test_each_essence_has_the_skeleton(self):
        for folder in ESSENCES:
            with self.subTest(essence=folder.name):
                text = (folder / "ESSENCE.md").read_text(encoding="utf-8")
                self.assertRegex(text.split("\n", 1)[0], r"^# The essence of ")
                self.assertIn('What "an essence" is', text)
                at = 0
                for pattern in SKELETON:
                    m = re.compile(pattern, re.M | re.I).search(text, at)
                    self.assertIsNotNone(m, f"{folder.name}/ESSENCE.md has no heading {pattern!r} after "
                                            f"the previous one")
                    at = m.end()

    def test_each_essence_has_a_readme_that_links_to_it(self):
        for folder in ESSENCES:
            with self.subTest(essence=folder.name):
                readme = folder / "README.md"
                self.assertTrue(readme.exists(), f"{folder.name}/README.md")
                self.assertIn("ESSENCE.md", readme.read_text(encoding="utf-8"))

    def test_the_root_readme_lists_every_essence(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        for folder in ESSENCES:
            with self.subTest(essence=folder.name):
                self.assertIn(f"]({folder.name}/", text)

    def test_the_licence_is_at_the_root(self):
        self.assertIn("MIT License", (ROOT / "LICENSE").read_text(encoding="utf-8"))


class Links(unittest.TestCase):
    def test_relative_links_resolve(self):
        for path in (p for p in text_files() if p.suffix == ".md"):
            text = path.read_text(encoding="utf-8")
            text = re.sub(r"^(```|````).*?^\1\s*$", "", text, flags=re.M | re.S)   # not inside code blocks
            for target in LINK.findall(text):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                    continue
                with self.subTest(file=str(path.relative_to(ROOT)), link=target):
                    dest = (path.parent / target.split("#", 1)[0]).resolve()
                    self.assertTrue(dest.exists(), f"{path.relative_to(ROOT)} links to {target}, which is missing")


class Privacy(unittest.TestCase):
    """The essences are public. They are written from systems that hold real people's data, so the
    text is checked for the shapes personal data takes; the examples use reserved domains."""

    def test_no_personal_data_shapes(self):
        for path in text_files():
            text = path.read_text(encoding="utf-8", errors="replace")
            rel = str(path.relative_to(ROOT))
            with self.subTest(file=rel):
                emails = [m.group(0) for m in EMAIL.finditer(text)
                          if not ALLOWED_EMAIL_DOMAINS.search(m.group(1).lower())]
                self.assertEqual(emails, [], f"email addresses in {rel}")
                self.assertIsNone(PROFILE.search(text), f"a social-network profile URL in {rel}")
                self.assertEqual(PHONE.findall(text), [], f"phone numbers in {rel}")


class ReferenceBuilds(unittest.TestCase):
    def test_reference_builds_pass_their_acceptance_test(self):
        builds = sorted(ROOT.glob("*/examples/*/ACCEPTANCE"))
        for marker in builds:
            build = marker.parent
            essence = build.parent.parent
            acceptance = essence / "context" / "acceptance.py"
            with self.subTest(build=str(build.relative_to(ROOT))):
                self.assertTrue(acceptance.exists(), f"{acceptance.relative_to(ROOT)} is missing")
                line = marker.read_text(encoding="utf-8").strip().splitlines()[0]
                cmd = [part.replace("{here}", str(build)) for part in shlex.split(line)]
                cmd = [sys.executable if part == "python3" else part for part in cmd]
                r = subprocess.run([sys.executable, str(acceptance), *cmd], cwd=acceptance.parent,
                                   capture_output=True, text=True, timeout=900)
                self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-2000:])
                self.assertIn("ACCEPTED", r.stdout)

    def test_reference_builds_own_tests_pass(self):
        for marker in sorted(ROOT.glob("*/examples/*/ACCEPTANCE")):
            build = marker.parent
            if not (build / "tests").is_dir():
                continue
            with self.subTest(build=str(build.relative_to(ROOT))):
                r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                                   cwd=build, capture_output=True, text=True, timeout=900)
                self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])


if __name__ == "__main__":
    unittest.main()
