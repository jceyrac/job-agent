"""Guard (spec 054, R2): no personal data in the public repository.

The repo is public, so this test cannot contain the strings it guards against. It
uses patterns (phone numbers, email addresses outside an allow-list, absolute home
paths) over the render harness, the CV agent and the fixtures, plus an optional
**gitignored** `.personal_strings` file of literal strings (one per line) that the
owner keeps locally; CI skips it when absent. A failure names the file and line,
never the string.
"""
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# directories where contact details and paths must never appear
SCOPED = ("render/", "core/cv_agent/", "tests/fixtures/")
# a plus sign not preceded by a letter or digit (so "U+2014" is not a phone number), 8+ digits in groups
PHONE = re.compile(r"(?<![A-Za-z0-9])\+\d{1,3}(?:[ .-]?\d{1,4}){3,5}")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
HOME_PATH = re.compile(r"(?:/Users|/home)/[A-Za-z0-9._-]+/")
EMAIL_ALLOWED_DOMAINS = ("example.test", "example.com", "anthropic.com")

# Paths allowed to mention what the guard would otherwise flag (explicit, with the reason).
ALLOW = {
    # (relative path, kind): reason
}

_SKIP_SUFFIXES = (".png", ".jpg", ".pdf", ".docx", ".lock", ".svg")


def _tracked_files():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    for rel in out.splitlines():
        if rel.endswith(_SKIP_SUFFIXES) or rel.startswith("web/") and "/node_modules/" in rel:
            continue
        path = os.path.join(ROOT, rel)
        if os.path.isfile(path) and not os.path.islink(path):
            yield rel, path


def _lines(path):
    try:
        with open(path, encoding="utf-8") as f:
            yield from enumerate(f, 1)
    except (UnicodeDecodeError, OSError):
        return


def _problems():
    found = []
    for rel, path in _tracked_files():
        if rel == "tests/test_no_personal_strings.py":
            continue
        # captured third-party pages (scraper fixtures) are not ours: only our own files are scoped
        scoped = rel.startswith(SCOPED) and not rel.endswith((".html", ".htm"))
        for n, line in _lines(path):
            m = PHONE.search(line)
            if m and sum(c.isdigit() for c in m.group(0)) >= 8 and (rel, "phone") not in ALLOW:
                found.append(f"{rel}:{n}: phone-number pattern")
            if scoped:
                for m in EMAIL.finditer(line):
                    dom = m.group(0).rsplit("@", 1)[1].lower()
                    if not dom.endswith(EMAIL_ALLOWED_DOMAINS) and (rel, "email") not in ALLOW:
                        found.append(f"{rel}:{n}: email outside the allow-list")
                if HOME_PATH.search(line) and (rel, "home") not in ALLOW:
                    found.append(f"{rel}:{n}: absolute home path")
    return found


def test_no_personal_patterns_in_tracked_files():
    problems = _problems()
    assert problems == [], "personal-data patterns found:\n" + "\n".join(problems)


def test_local_literal_strings_never_appear():
    local = os.path.join(ROOT, ".personal_strings")
    if not os.path.isfile(local):
        return  # CI and fresh clones: nothing to check
    with open(local, encoding="utf-8") as f:
        literals = [s.strip() for s in f if s.strip() and not s.startswith("#")]
    problems = []
    for rel, path in _tracked_files():
        if rel == "tests/test_no_personal_strings.py":
            continue
        for n, line in _lines(path):
            if any(s in line for s in literals):
                problems.append(f"{rel}:{n}: matches a line of .personal_strings")
    assert problems == [], "\n".join(problems)


def test_personal_strings_file_is_gitignored():
    r = subprocess.run(["git", "check-ignore", "-q", ".personal_strings"], cwd=ROOT)
    assert r.returncode == 0, ".personal_strings must be listed in .gitignore"


def test_patterns_detect_what_they_should():
    assert PHONE.search("call " + "+" + "00 00 000 00 00")
    assert not PHONE.search("code point U+2014 here")
    assert EMAIL.search("someone" + "@" + "mail.test")
    assert HOME_PATH.search("/" + "Users" + "/someone/file")
    assert not HOME_PATH.search("/app/data/file")
