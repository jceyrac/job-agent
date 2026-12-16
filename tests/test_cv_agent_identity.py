"""CV agent identity (spec 054, T016): the owner's identity and photo come from the API.

Synthetic data only. The agent pins the identity per run, writes it into the data file
the generic harness reads, and stops cleanly (before writing anything) when it is
missing. Personal values never appear in an error message.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

from core import master_cv as mc
from core.cv_agent import api_client, cli, nodes, renderer, review
from core.cv_agent.lint import run_lint
from test_cv_agent_api import _SyncASGITransport

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
SENTINEL = "SENTINEL-054-IDENTITY"


def _load(*parts):
    with open(os.path.join(FIX, *parts), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def photo_bytes():
    with open(os.path.join(FIX, "cv_identity", "photo.png"), "rb") as f:
        return f.read()


@pytest.fixture
def env(api_env, tmp_path, monkeypatch):
    """A real AgentClient (read:me) against the app, a temp master export, default harness."""
    tok = api_env.make_token(["read:me"])
    api_client._set_client(api_client.AgentClient(
        base_url="http://test", token=tok, transport=_SyncASGITransport(api_env.app)))
    monkeypatch.setattr(renderer, "MASTER_CV_PATH", str(tmp_path / "cv_data_master.json"))
    monkeypatch.delenv("CV_MASTER_SOURCE", raising=False)
    monkeypatch.delenv("HARNESS_DIR", raising=False)
    monkeypatch.setattr(renderer.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(renderer, "_soffice", lambda: "soffice")
    renderer.reset_master_pin()
    api_env.db.import_master_cv(mc.from_legacy(_load("master_cv", "legacy_master.json")))
    (tmp_path / "cv_data_master.json").write_text(
        mc.canonical_dumps(_load("master_cv", "legacy_master.json")), encoding="utf-8")
    api_env.tmp = tmp_path
    yield api_env
    api_client.reset_client()
    renderer.reset_master_pin()


def _import(env, photo=True, mutate=None):
    ident = _load("cv_identity", "identity.json")
    if mutate:
        mutate(ident)
    with open(os.path.join(FIX, "cv_identity", "photo.png"), "rb") as f:
        env.db.import_cv_identity(ident, f.read() if photo else None)
    return ident


JOB = {"id": "abc123", "company": "Acme", "title": "PM"}


def _render(env, profile="swiss", **kw):
    return renderer.render_documents({}, profile, "acme-pm", JOB, str(env.tmp / "out"), **kw)


# ── the API client ──────────────────────────────────────────────────────────

def test_client_reads_identity_and_photo(env, photo_bytes):
    _import(env)
    ident = api_client.get_cv_identity()
    assert ident["version"] == 1 and ident["content"]["full_name"]
    assert api_client.get_cv_identity_photo() == photo_bytes


def test_client_404_is_not_found(env):
    with pytest.raises(api_client.ApiError) as e:
        api_client.get_cv_identity()
    assert e.value.kind == "not_found"
    with pytest.raises(api_client.ApiError):
        api_client.get_cv_identity_photo()


# ── rendering ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("profile,code,key", [("swiss", "CH", "swiss"), ("french", "FR", "french")])
def test_data_file_carries_identity_contact_block_and_photo(env, photo_bytes, profile, code, key):
    ident = _import(env)
    paths = _render(env, profile)
    with open(paths["json"], encoding="utf-8") as f:
        data = json.load(f)
    assert data["identity"]["full_name"] == ident["full_name"]
    assert data["contact_block"] == ident["contacts"][key]
    assert data["contact"] == code                          # the lint reads this
    assert os.path.isfile(data["photo"]) and os.path.dirname(data["photo"]) == paths["local_dir"]
    with open(data["photo"], "rb") as f:
        assert f.read() == photo_bytes


def test_master_photo_path_is_ignored(env):
    _import(env)
    legacy = _load("master_cv", "legacy_master.json")
    assert legacy["photo"]                                   # the master still names a photo file
    paths = _render(env)
    data = json.load(open(paths["json"], encoding="utf-8"))
    assert os.path.basename(data["photo"]) != legacy["photo"] and data["photo"] != legacy["photo"]


def test_filename_comes_from_the_identity_not_from_code(env):
    _import(env)
    paths = _render(env)
    assert os.path.basename(paths["docx"]) == "Alex_Example_CV_Acme_Pm.docx"
    src = open(renderer.__file__, encoding="utf-8").read()
    assert "Jerome" not in src and "Ceyrac" not in src


def test_identity_is_fetched_once_per_run(env, monkeypatch):
    _import(env)
    calls = []
    real = api_client.get_cv_identity
    monkeypatch.setattr(api_client, "get_cv_identity", lambda: calls.append(1) or real())
    _render(env)
    renderer.render_documents({}, "swiss", "acme-pm2", {"id": "abc123", "company": "Acme", "title": "PM"},
                              str(env.tmp / "out"))
    assert len(calls) == 1


def test_missing_identity_raises_plain_words_and_writes_nothing(env):
    with pytest.raises(renderer.IdentityUnavailable) as e:
        _render(env)
    assert "Import your CV identity" in str(e.value)
    assert not (env.tmp / "out").exists()


def test_missing_photo_names_the_missing_item_and_writes_nothing(env):
    _import(env, photo=False)
    with pytest.raises(renderer.IdentityUnavailable) as e:
        _render(env)
    assert "photo" in str(e.value).lower()
    assert not (env.tmp / "out").exists()


def test_errors_never_echo_values(env):
    _import(env, mutate=lambda i: i.__setitem__("full_name", SENTINEL), photo=False)
    with pytest.raises(renderer.IdentityUnavailable) as e:
        _render(env)
    assert SENTINEL not in str(e.value)


def test_missing_harness_names_the_harness_and_writes_nothing(env, monkeypatch):
    _import(env)
    monkeypatch.setenv("HARNESS_DIR", str(env.tmp / "nope"))
    # a custom harness that is not the legacy one is still a harness: it must have render_cv.js
    with pytest.raises(renderer.HarnessUnavailable) as e:
        _render(env)
    assert "harness" in str(e.value).lower()
    assert not (env.tmp / "out").exists()


# ── harness location (A2) ───────────────────────────────────────────────────

def test_harness_defaults_to_the_repo_render_dir_and_is_separate_from_the_master_dir(monkeypatch):
    from core import paths
    monkeypatch.delenv("HARNESS_DIR", raising=False)
    assert renderer.harness_dir() == os.path.join(paths.PROJECT_ROOT, "render")
    assert renderer.harness_dir() != paths.CV_PIPELINE_DIR
    assert os.path.isfile(os.path.join(renderer.harness_dir(), "render_cv.js"))


def test_node_is_run_with_the_generic_harness(env, monkeypatch):
    _import(env)
    seen = []
    monkeypatch.setattr(renderer.subprocess, "run", lambda cmd, **k: seen.append(cmd))
    _render(env)
    assert seen[0][0] == "node" and seen[0][1] == os.path.join(renderer.harness_dir(), "render_cv.js")


def test_legacy_harness_only_when_harness_dir_points_at_it(env, monkeypatch):
    """Documented rollback: HARNESS_DIR=<legacy dir> renders as before, no identity needed."""
    legacy = env.tmp / "legacy"
    legacy.mkdir()
    (legacy / "render_cv.js").write_text("// legacy stub", encoding="utf-8")
    monkeypatch.setenv("HARNESS_DIR", str(legacy))
    seen = []
    monkeypatch.setattr(renderer.subprocess, "run", lambda cmd, **k: seen.append(cmd))
    paths = _render(env)                                     # no identity imported
    assert seen[0][1] == str(legacy / "render_cv.js")
    data = json.load(open(paths["json"], encoding="utf-8"))
    assert "identity" not in data and "contact_block" not in data
    assert data["photo"] == _load("master_cv", "legacy_master.json")["photo"]   # old behaviour
    assert os.path.basename(paths["docx"]) == "CV_Acme_Pm.docx"
    assert renderer.legacy_harness() is True


def test_default_harness_is_not_legacy(monkeypatch):
    monkeypatch.delenv("HARNESS_DIR", raising=False)
    assert renderer.legacy_harness() is False


# ── the CLI stops at start without an identity (A2) ─────────────────────────

def test_cli_stops_cleanly_without_identity(env, monkeypatch, capsys, tmp_path):
    out_dir, ckpt = tmp_path / "cv_out", tmp_path / "ckpt.sqlite"
    monkeypatch.setenv("CV_OUTPUT_DIR", str(out_dir))
    monkeypatch.setenv("CV_AGENT_CHECKPOINT_DB", str(ckpt))
    monkeypatch.setattr(cli.llm, "is_configured", lambda: True)
    monkeypatch.setattr(cli, "_resolve_profile_id", lambda o: "p1")

    def boom(*a, **k):
        raise AssertionError("the checkpointer must not be opened")
    monkeypatch.setattr(cli.SqliteSaver, "from_conn_string", boom)
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO("posting text"))
    code = cli.main(["--paste", "--auto", "--title", "PM", "--company", "Acme"])
    err = capsys.readouterr().err
    assert code == 6 and "CV_AGENT_RESULT error" in err and "Import your CV identity" in err
    assert not out_dir.exists() and not ckpt.exists()


def test_cli_resume_also_stops_without_identity(env, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("CV_AGENT_CHECKPOINT_DB", str(tmp_path / "ckpt.sqlite"))
    monkeypatch.setattr(cli.SqliteSaver, "from_conn_string",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("opened")))
    code = cli.main(["--resume", "some-thread", "--approve"])
    assert code == 6 and "Import your CV identity" in capsys.readouterr().err


# ── review bundle and lint ──────────────────────────────────────────────────

def test_review_bundle_strips_identity_contact_block_and_photo(env, tmp_path):
    _import(env)
    paths = _render(env)
    path = review.write_review({"output_paths": paths, "job_id": "abc123", "job": JOB})
    text = open(path, encoding="utf-8").read()
    bundle = json.loads(text)
    for k in ("identity", "contact_block", "photo"):
        assert k not in bundle["cv"]
    ident = _load("cv_identity", "identity.json")
    assert ident["email"] not in text and ident["full_name"] not in text


def test_lint_results_are_unchanged_by_the_extra_keys(env):
    _import(env)
    paths = _render(env)
    data = json.load(open(paths["json"], encoding="utf-8"))
    master = _load("master_cv", "legacy_master.json")
    lean = {k: v for k, v in data.items() if k not in ("identity", "contact_block")}
    assert run_lint(data, "/nonexistent.pdf", master) == run_lint(lean, "/nonexistent.pdf", master)
