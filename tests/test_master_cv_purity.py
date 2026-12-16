"""Master CV purity and untouched-code guards (spec 052, T008)."""

import ast
import hashlib
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _git_blob_sha1(rel: str) -> str:
    with open(os.path.join(REPO, rel), "rb") as f:
        data = f.read()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_master_cv_module_is_pure():
    """No storage, no sqlite, no network, no agent import, no file I/O at import."""
    with open(os.path.join(REPO, "core", "master_cv.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] if not a.name.startswith("core") else a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    forbidden_prefixes = ("core.storage", "core.cv_agent", "sqlite3", "requests", "httpx", "urllib", "socket", "subprocess", "llm")
    bad = [m for m in imported if m.startswith(forbidden_prefixes)]
    assert bad == [], bad
    assert not any(m.startswith("core") for m in imported), imported   # stdlib only


def test_lint_and_select_are_unchanged_by_spec_052():
    """PO decision B1: save-time validation, not a lint change. A deliberate later spec updates these.

    lint.py was re-pinned on purpose on 2026-12-15 (spec 052 FR-005 revised, OP5): `_check_spaced_dash`
    ignores exact master strings and also checks the LLM-written title.

    select.py was re-pinned on purpose on 2026-12-16 (spec 054 addition, CTO R1): `select_cv` gained an
    optional `overrides` argument (3 lines). Without overrides its output is byte-identical to before,
    proven by the golden in tests/fixtures/select_golden.json (tests/test_cv_overrides.py)."""
    assert _git_blob_sha1("core/cv_agent/lint.py") == "e98a13e6ac243093d0f67291cc478bf26ac02643"
    assert _git_blob_sha1("core/cv_agent/select.py") == "ebfc664ca72870cab5c2bae58e10edcea155a9f4"
