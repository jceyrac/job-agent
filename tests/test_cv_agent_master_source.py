"""CV agent master source (spec 052, US4; cto S2, S7; evals A1/A2).

`CV_MASTER_SOURCE=file` (default) is today's behaviour; `api` reads the master
through `GET /v1/me/master-cv` and exports the legacy file with a hash sidecar.
The master is personal data: tests use the synthetic fixture and never print it.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os

import httpx
import pytest

from core import master_cv as mc
from core.cv_agent import api_client, nodes, renderer
from core.cv_agent.select import select_cv
from test_cv_agent_api import _SyncASGITransport

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "master_cv", "legacy_master.json")
SENTINEL = "SENTINEL-052"


def _legacy() -> dict:
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


def _sha(path) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


@pytest.fixture
def master_file(tmp_path, monkeypatch):
    """A temp master export path the renderer reads/writes; file mode by default."""
    path = tmp_path / "cv_data_master.json"
    monkeypatch.setattr(renderer, "MASTER_CV_PATH", str(path))
    monkeypatch.delenv("CV_MASTER_SOURCE", raising=False)
    renderer.reset_master_pin()
    yield path
    renderer.reset_master_pin()


def _write_file(path, legacy=None):
    path.write_text(mc.canonical_dumps(legacy if legacy is not None else _legacy()), encoding="utf-8")


@pytest.fixture
def server(api_env, master_file, monkeypatch):
    """Real AgentClient (read:me only, S7) against the app; user-a has master v1."""
    tok = api_env.make_token(["read:me"])
    client = api_client.AgentClient(base_url="http://test", token=tok,
                                    transport=_SyncASGITransport(api_env.app))
    api_client._set_client(client)
    api_env.db.import_master_cv(mc.from_legacy(_legacy()))
    yield api_env
    api_client.reset_client()


def _edit(db, based_on, title):
    c = copy.deepcopy(db.get_master_cv()["content"])
    c["title"] = title
    db.save_master_cv(based_on, c, "app")


class _Counter:
    """Wrap `api_client.get_master_cv` to count calls and record versions asked."""
    def __init__(self, monkeypatch):
        self.calls = []
        real = api_client.get_master_cv
        def spy(version=None):
            self.calls.append(version)
            return real(version)
        monkeypatch.setattr(api_client, "get_master_cv", spy)


# ── file mode = today's behaviour ───────────────────────────────────────────

def test_file_mode_returns_the_file_exactly_and_never_calls_the_api(master_file, monkeypatch):
    _write_file(master_file)
    def boom(version=None):
        raise AssertionError("file mode must not call the API in load_master")
    monkeypatch.setattr(api_client, "get_master_cv", boom)
    assert renderer.load_master() == _legacy()
    assert renderer.master_source() == "file"


def test_unknown_source_is_a_clear_error(master_file, monkeypatch):
    monkeypatch.setenv("CV_MASTER_SOURCE", "cloud")
    with pytest.raises(renderer.MasterCVUnavailable, match="CV_MASTER_SOURCE"):
        renderer.master_source()


# ── api mode: parity (SC-001) ───────────────────────────────────────────────

def test_api_mode_equals_the_file_master_and_selection_is_identical(server, master_file, monkeypatch):
    _write_file(master_file)
    from_file = renderer.load_master()
    monkeypatch.setenv("CV_MASTER_SOURCE", "api")
    renderer.reset_master_pin()
    from_api = renderer.load_master()
    assert from_api == from_file
    reqs = {"ats_keywords": ["alpha", "beta"], "critical_requirements": ["gamma"]}
    assert select_cv(from_api, reqs, []) == select_cv(from_file, reqs, [])


def test_rendered_data_file_is_byte_identical_in_both_modes(server, master_file, monkeypatch, tmp_path):
    # spec 054: the generic harness needs the owner's identity (synthetic here)
    with open(os.path.join(os.path.dirname(__file__), "fixtures", "cv_identity", "identity.json"), encoding="utf-8") as f:
        ident = json.load(f)
    with open(os.path.join(os.path.dirname(__file__), "fixtures", "cv_identity", "photo.png"), "rb") as f:
        server.db.import_cv_identity(ident, f.read())
    monkeypatch.setattr(renderer.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(renderer, "_soffice", lambda: "soffice")
    job = {"id": "abc123", "company": "Acme", "title": "PM"}
    out = {}
    for mode in ("file", "api"):
        _write_file(master_file)
        monkeypatch.setenv("CV_MASTER_SOURCE", mode)
        renderer.reset_master_pin()
        paths = renderer.render_documents({}, "swiss", "acme-pm", job, str(tmp_path / mode))
        with open(paths["json"], "rb") as f:
            # the photo path sits under the per-mode output root: compare modulo that root
            out[mode] = f.read().replace(str(tmp_path / mode).encode(), b"<root>")
    assert out["file"] == out["api"]


# ── pinning (R5) ────────────────────────────────────────────────────────────

def test_run_fetches_once_and_pins_the_version(server, master_file, monkeypatch):
    _write_file(master_file)
    monkeypatch.setenv("CV_MASTER_SOURCE", "api")
    spy = _Counter(monkeypatch)
    v = renderer.pin_master()
    assert v == 1
    for _ in range(3):
        renderer.load_master(v)
    assert spy.calls == [None]                       # one fetch for the whole run
    # a newer version appearing mid-run does not change the pinned snapshot
    _edit(server.db, 1, "Edited later")
    assert renderer.load_master(v)["title"] != "Edited later"


def test_resume_fetches_the_exact_pinned_version(server, master_file, monkeypatch):
    _write_file(master_file)
    _edit(server.db, 1, "Version two")
    monkeypatch.setenv("CV_MASTER_SOURCE", "api")
    spy = _Counter(monkeypatch)
    renderer.reset_master_pin()                      # a new process, as after --resume
    legacy = renderer.load_master(1)
    assert spy.calls == [1] and legacy["title"] != "Version two"


def test_resolve_reference_records_master_version_in_state(server, master_file, monkeypatch):
    _write_file(master_file)
    monkeypatch.setenv("CV_MASTER_SOURCE", "api")
    out = nodes._pin_master({"master_version": None})
    assert out == {"master_version": 1}
    monkeypatch.setenv("CV_MASTER_SOURCE", "file")
    renderer.reset_master_pin()
    assert nodes._pin_master({}) == {"master_version": None}


# ── export + drift guard (S2) ───────────────────────────────────────────────

def test_no_sidecar_and_equal_hash_writes_the_sidecar_and_continues(server, master_file, monkeypatch):
    _write_file(master_file)
    monkeypatch.setenv("CV_MASTER_SOURCE", "api")
    before = _sha(master_file)
    renderer.pin_master()
    side = json.loads(open(renderer.master_sidecar_path()).read())
    assert side == {"version": 1, "sha256": before}
    assert _sha(master_file) == before


def test_a_reformatted_but_identical_file_is_not_a_hand_edit(server, master_file, monkeypatch):
    """Found on staging (T020): the real file is not byte-identical to the canonical export."""
    master_file.write_text(json.dumps(_legacy(), ensure_ascii=True, indent=4), encoding="utf-8")   # no trailing newline
    monkeypatch.setenv("CV_MASTER_SOURCE", "api")
    assert renderer.pin_master() == 1
    assert master_file.read_text(encoding="utf-8") == mc.canonical_dumps(_legacy())               # exported canonically
    side = json.loads(open(renderer.master_sidecar_path()).read())
    assert side == {"version": 1, "sha256": _sha(master_file)}
    # a reformat after the export is still not an edit; a content change is
    master_file.write_text(json.dumps(_legacy(), indent=1), encoding="utf-8")
    renderer.reset_master_pin()
    assert renderer.pin_master() == 1
    legacy = _legacy()
    legacy["title"] = "Hand edited"
    master_file.write_text(json.dumps(legacy, indent=1), encoding="utf-8")
    renderer.reset_master_pin()
    with pytest.raises(renderer.MasterCVUnavailable, match="edited by hand"):
        renderer.pin_master()


def test_no_sidecar_and_different_hash_stops(server, master_file, monkeypatch):
    legacy = _legacy()
    legacy["title"] = "Hand edited"
    _write_file(master_file, legacy)
    monkeypatch.setenv("CV_MASTER_SOURCE", "api")
    with pytest.raises(renderer.MasterCVUnavailable, match="file changed since the migration"):
        renderer.pin_master()
    assert not os.path.exists(renderer.master_sidecar_path())


def test_hand_edited_file_with_sidecar_stops_and_writes_nothing(server, master_file, monkeypatch):
    _write_file(master_file)
    monkeypatch.setenv("CV_MASTER_SOURCE", "api")
    renderer.pin_master()
    legacy = _legacy()
    legacy["title"] = "Hand edited"
    _write_file(master_file, legacy)
    edited = _sha(master_file)
    side_before = open(renderer.master_sidecar_path()).read()
    _edit(server.db, 1, "Newer in the app")
    renderer.reset_master_pin()
    with pytest.raises(renderer.MasterCVUnavailable, match="edited by hand"):
        renderer.pin_master()
    assert _sha(master_file) == edited and open(renderer.master_sidecar_path()).read() == side_before


def test_untouched_file_is_refreshed_to_the_new_version(server, master_file, monkeypatch):
    _write_file(master_file)
    monkeypatch.setenv("CV_MASTER_SOURCE", "api")
    renderer.pin_master()
    _edit(server.db, 1, "Newer in the app")
    renderer.reset_master_pin()
    assert renderer.pin_master() == 2
    on_disk = json.loads(master_file.read_text(encoding="utf-8"))
    assert on_disk["title"] == "Newer in the app"
    side = json.loads(open(renderer.master_sidecar_path()).read())
    assert side == {"version": 2, "sha256": _sha(master_file)}


def test_file_mode_warns_once_when_the_app_has_a_newer_version(server, master_file, monkeypatch, capsys):
    _write_file(master_file)
    monkeypatch.setenv("CV_MASTER_SOURCE", "api")
    renderer.pin_master()                            # exports v1 + sidecar
    _edit(server.db, 1, "Newer in the app")
    monkeypatch.setenv("CV_MASTER_SOURCE", "file")
    renderer.reset_master_pin()
    assert renderer.pin_master() is None
    assert renderer.pin_master() is None
    err = capsys.readouterr().err
    assert err.count("newer master CV") == 1 and SENTINEL not in err
    assert renderer.load_master()["title"] != "Newer in the app"    # file mode keeps using the file


def test_file_mode_is_silent_when_the_api_is_down(master_file, monkeypatch, capsys):
    _write_file(master_file)
    (master_file.parent / "cv_data_master.json.version").write_text('{"version": 1, "sha256": "x"}')
    def down(version=None):
        raise api_client.ApiError("down")
    monkeypatch.setattr(api_client, "get_master_cv", down)
    assert renderer.pin_master() is None
    assert capsys.readouterr().err == ""


# ── empty / invalid master stops clearly ────────────────────────────────────

def test_empty_or_invalid_file_stops_with_a_clear_error(master_file):
    master_file.write_text("", encoding="utf-8")
    with pytest.raises(renderer.MasterCVUnavailable):
        renderer.load_master()
    master_file.write_text("{not json", encoding="utf-8")
    with pytest.raises(renderer.MasterCVUnavailable):
        renderer.load_master()
    master_file.write_text("{}", encoding="utf-8")
    with pytest.raises(renderer.MasterCVUnavailable):
        renderer.load_master()
    os.remove(master_file)
    with pytest.raises(renderer.MasterCVUnavailable):
        renderer.load_master()


def test_api_without_a_master_stops_with_a_clear_error(api_env, master_file, monkeypatch):
    tok = api_env.make_token(["read:me"])
    api_client._set_client(api_client.AgentClient(
        base_url="http://test", token=tok, transport=_SyncASGITransport(api_env.app)))
    monkeypatch.setenv("CV_MASTER_SOURCE", "api")
    try:
        with pytest.raises(renderer.MasterCVUnavailable, match="No master CV"):
            renderer.pin_master()
    finally:
        api_client.reset_client()


# ── client: read-only token (S7) and application write ──────────────────────

def test_agent_token_needs_read_me_only(api_env, master_file):
    tok = api_env.make_token(["read:me"])
    seen = []
    def handler(request):
        seen.append((request.method, request.url.path))
        return httpx.Response(200, json={"version": 3})
    c = api_client.AgentClient(base_url="http://test", token=tok, transport=httpx.MockTransport(handler))
    c.get_master_cv()
    c.get_master_cv(2)
    assert seen == [("GET", "/v1/me/master-cv"), ("GET", "/v1/me/master-cv/versions/2")]
    # and against the real app a read:me token can read it
    real = api_client.AgentClient(base_url="http://test", token=tok, transport=_SyncASGITransport(api_env.app))
    with pytest.raises(api_client.ApiError) as e:
        real.get_master_cv()
    assert e.value.kind == "not_found"


def test_set_application_sends_master_version_only_when_pinned(master_file):
    bodies = []
    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={})
    c = api_client.AgentClient(base_url="http://test", token="t", transport=httpx.MockTransport(handler))
    c.set_application("j1", "a", "c")
    c.set_application("j1", "a", "c", master_version=4)
    assert "master_version" not in bodies[0]
    assert bodies[1]["master_version"] == 4
