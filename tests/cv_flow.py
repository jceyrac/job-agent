"""Shared stubs for the CV preparation flow tests (spec 054): a fake API, a scripted LLM and a
fake renderer, so the real graph runs end to end with no network, no LLM, no Node and no LibreOffice.

Everything here is synthetic. Tests that need to prove "no leak" put a SENTINEL in the pieces of
personal or document text they care about and assert it never reaches an output surface.
"""
from __future__ import annotations

import io
import json
import os

from pypdf import PdfWriter

from core import master_cv as mc
from core.cv_agent import api_client, renderer

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
JOB_ID = "ab12cd34ef56ab12cd34"   # a 20-char hex id: the agent treats it as a job id
PROFILE_ID = "p1"


def load(*parts):
    with open(os.path.join(FIX, *parts), encoding="utf-8") as f:
        return json.load(f)


def photo_bytes() -> bytes:
    with open(os.path.join(FIX, "cv_identity", "photo.png"), "rb") as f:
        return f.read()


def one_page_pdf() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


class FakeApi:
    """Stands in for the agent's AgentClient: the same calls, canned answers, a call log."""

    def __init__(self, *, title="Product Manager", company="Acme", location="Zurich, Switzerland",
                 description="We need a product manager for payments.", score=8, identity=True):
        self.calls: list[tuple] = []
        self.job = {"id": JOB_ID, "title": title, "company": company, "location": location,
                    "url": "https://example.test/job", "description": description, "summary": "",
                    "source": "board"}
        self.score = score
        self.identity = load("cv_identity", "identity.json") if identity else None

    def get_me(self):
        return {"active_profile_id": PROFILE_ID, "profiles": [{"id": PROFILE_ID}]}

    def get_job(self, job_id):
        self.calls.append(("get_job", job_id))
        scores = [] if self.score is None else [{"profile_id": PROFILE_ID, "score": self.score, "reason": "fits"}]
        return {"job": dict(self.job), "scores": scores}

    def get_master_cv(self, version=None):
        row = mc.from_legacy(load("master_cv", "legacy_master.json"))
        return {"version": 1, "content": row, "export_sha256": mc.export_sha256(row)}

    def get_cv_identity(self):
        if self.identity is None:
            raise api_client.ApiError("resource not found on the server", kind="not_found", status=404)
        from core import cv_identity as ci
        return {"version": 1, "content": self.identity, "content_sha256": ci.content_sha256(self.identity),
                "photo_sha256": "0" * 64}

    def get_cv_identity_photo(self):
        return photo_bytes()

    def set_application(self, job_id, analysis, cover_letter, master_version=None):
        self.calls.append(("set_application", job_id, master_version))
        return {}

    def set_status(self, job_id, status, notes=None):
        self.calls.append(("set_status", job_id, status))
        return {}


def scripted_llm(log: list | None = None, *, needs_revision=False):
    """A replacement for ``llm.call`` that answers every node's prompt with valid synthetic JSON."""
    from core.cv_agent import prompts as P

    def call(messages, **kw):
        if log is not None:
            log.append(messages)
        system = messages[0]["content"]
        if system == P.EXTRACT_REQUIREMENTS_PROMPT:
            return json.dumps({"critical_requirements": ["payments"], "ats_keywords": ["payments"],
                               "letter_required": False, "message_required": False, "recruiter_contact": None})
        if system == P.ANALYZE_AND_PLAN_PROMPT:
            return json.dumps({"fit_recap": "A fit.", "angle": "Payments.", "gaps": ["gap one"]})
        if system == P.TAILOR_CV_PROMPT:
            return json.dumps({"title": "Tailored Title", "profile": "A tailored profile."})
        if system == P.SELF_CRITIQUE_PROMPT:
            return json.dumps({"needs_revision": needs_revision, "notes": [], "coverage": [],
                               "factuality_violations": []})
        return json.dumps({})
    return call


def fake_subprocess():
    """Replacement for ``renderer.subprocess.run``: the 'harness' writes a docx stub, 'soffice' a PDF."""
    def run(cmd, **kw):
        if cmd[0] == "node":
            data = json.load(open(cmd[2], encoding="utf-8"))
            with open(os.path.join(cmd[3], data["filename"] + ".docx"), "wb") as f:
                f.write(b"PK-docx-stub")
        else:  # soffice --headless --convert-to pdf --outdir <dir> <docx>
            outdir, docx = cmd[cmd.index("--outdir") + 1], cmd[-1]
            with open(os.path.join(outdir, os.path.basename(docx)[:-5] + ".pdf"), "wb") as f:
                f.write(one_page_pdf())
    return run


def install(monkeypatch, tmp_path, *, api: FakeApi | None = None, llm_log=None, needs_revision=False,
            publish_off=True):
    """Wire the stubs into a test: env, master export path, fake API client, LLM and renderer."""
    from core import llm
    from core.cv_agent import nodes
    api = api or FakeApi()
    api_client._set_client(api)
    monkeypatch.setattr(renderer, "MASTER_CV_PATH", str(tmp_path / "cv_data_master.json"))
    (tmp_path / "cv_data_master.json").write_text(mc.canonical_dumps(load("master_cv", "legacy_master.json")),
                                                  encoding="utf-8")
    monkeypatch.setenv("CV_MASTER_SOURCE", "file")
    monkeypatch.delenv("HARNESS_DIR", raising=False)
    monkeypatch.setenv("CV_OUTPUT_DIR", str(tmp_path / "cv_outputs"))
    monkeypatch.setenv("CV_AGENT_CHECKPOINT_DB", str(tmp_path / "ckpt.sqlite"))
    if publish_off:
        monkeypatch.setenv("CV_PUBLISH", "off")
    monkeypatch.setattr(llm, "is_configured", lambda: True)
    monkeypatch.setattr(nodes.llm, "call", scripted_llm(llm_log, needs_revision=needs_revision))
    monkeypatch.setattr(renderer.subprocess, "run", fake_subprocess())
    monkeypatch.setattr(renderer, "_soffice", lambda: "soffice")
    renderer.reset_master_pin()
    return api


def teardown():
    api_client.reset_client()
    renderer.reset_master_pin()
