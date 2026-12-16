"""The CV runner (spec 054, T029): claims cv tasks, runs the driver in a scrubbed environment,
persists its control lines, stores immutable versions with page images, and guards its prerequisites.

The driver is replaced by a tiny fake script (CV_FAKE_SCENARIO); the real driver is covered by
tests/test_cv_driver.py. All data is synthetic.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import textwrap

import pytest

from core import cv_runner, master_cv as mc
from core.storage import JobStorage
from core.tasks import CV_TASK_TYPES
from core.worker import _WorkerState, _poll_once

import cv_flow as F

SENTINEL = "SENTINEL-054-RUNNER"
JOB = "ab12cd34ef56ab12cd34"

FAKE_DRIVER = textwrap.dedent('''
    import json, os, sys, time
    spec = json.loads(sys.stdin.read() or "{}")
    mode = sys.argv[sys.argv.index("--mode") + 1]
    sc = os.environ.get("CV_FAKE_SCENARIO", "")
    out = os.environ.get("CV_FAKE_OUT")
    def ev(**k): print("CV_EVENT " + json.dumps(k), flush=True)
    if out:
        json.dump({"env": sorted(os.environ), "spec": spec, "mode": mode, "argv": sys.argv[1:]}, open(out, "w"))
    if sc == "version":
        d = os.path.join(os.environ["CV_OUTPUT_DIR"], "Acme - PM"); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "Alex_Example_CV_Acme_Pm.pdf"), "wb").write(b"%PDF-1.4 fake-pdf")
        open(os.path.join(d, "Alex_Example_CV_Acme_Pm.docx"), "wb").write(b"PK fake-docx")
        json.dump({"contact_profile": "swiss", "failed_lint": ["pages"], "critique_unresolved": True,
                   "revision_diff": [], "fit_analysis": {}}, open(os.path.join(d, "review.json"), "w"))
        ev(type="step", step="analysing"); print("cv_agent: Rendering documents", flush=True)
        print("some other library line", flush=True)
        ev(type="step", step="rendering"); ev(type="version", dir=d)
    elif sc == "needs_you": ev(type="needs_you", fields=["company"])
    elif sc == "done": ev(type="done")
    elif sc == "error": ev(type="error", message="ApiError: plain words")
    elif sc == "crash": os._exit(137)
    elif sc == "silent": pass
    elif sc == "hang": time.sleep(30)
''')


@pytest.fixture
def env(tmp_path, monkeypatch):
    path = str(tmp_path / "r.db")
    JobStorage(path)
    db = JobStorage(path)                                   # the runner's own, cross-user handle
    user = JobStorage(path, user_id=db.user_id)             # the run's owner
    script = tmp_path / "fake_driver.py"
    script.write_text(FAKE_DRIVER, encoding="utf-8")
    monkeypatch.setenv("CV_OUTPUT_DIR", str(tmp_path / "cv_outputs"))
    monkeypatch.setattr(cv_runner, "data_root", lambda: str(tmp_path / "vol"))
    pages = []

    def fake_pages(pdf, outdir):
        os.makedirs(outdir, exist_ok=True)
        for i in (1, 2):
            open(os.path.join(outdir, f"p-{i}.png"), "wb").write(b"PNG" + bytes([i]))
        pages.append(pdf)
        return 2
    monkeypatch.setattr(cv_runner, "render_pages", fake_pages)
    user.import_master_cv(mc.from_legacy(F.load("master_cv", "legacy_master.json")))
    user.import_cv_identity(F.load("cv_identity", "identity.json"), F.photo_bytes())
    return type("E", (), {"db": db, "user": user, "script": script, "tmp": tmp_path, "pages": pages,
                          "argv": [sys.executable, str(script), "--mode", "x"]})


def new_run(env, directions="", decision=None, status="queued"):
    run = env.user.create_application_run(JOB, directions=directions)
    if decision is not None:
        with env.user._conn() as c:
            c.execute("UPDATE application_runs SET decision = ? WHERE id = ?", (json.dumps(decision), run["id"]))
    return run


def enqueue(env, run, type="cv_prepare"):
    return env.user.enqueue_task(type, {"run_id": run["id"]})


def go(env, monkeypatch, scenario, run=None, type="cv_prepare", argv=None, timeout=None, **kw):
    monkeypatch.setenv("CV_FAKE_SCENARIO", scenario)
    for k, v in kw.items():
        monkeypatch.setenv(k, v)
    run = run or new_run(env)
    task = enqueue(env, run, type)
    argv = argv or [sys.executable, str(env.script), "--run", run["id"], "--mode",
                    "prepare" if type == "cv_prepare" else "resume"]
    _poll_once(env.db, _WorkerState(), argv=argv, timeout=timeout, types=CV_TASK_TYPES, heartbeat_interval=0.2)
    return env.user.get_application_run(run["id"]), env.user.get_task(task["id"])


# ── claiming ────────────────────────────────────────────────────────────────

def test_the_runner_claims_cv_tasks_and_not_the_pipeline_ones(env, monkeypatch):
    scrape = env.user.enqueue_task("scrape", {})
    run, task = go(env, monkeypatch, "done")
    assert task["type"] == "cv_prepare" and task["status"] == "succeeded"
    assert env.user.get_task(scrape["id"])["status"] == "queued"


def test_cv_tasks_take_no_pipeline_lock(env, monkeypatch):
    from core import tasks as T
    monkeypatch.setattr(T, "pipeline_lock", lambda *a, **k: (_ for _ in ()).throw(AssertionError("lock taken")))
    import core.worker as W
    monkeypatch.setattr(W, "pipeline_lock", T.pipeline_lock)
    run, task = go(env, monkeypatch, "done")
    assert task["status"] == "succeeded"


# ── the scrubbed environment (C2) ───────────────────────────────────────────

def test_the_driver_sees_only_allow_listed_variables(env, monkeypatch):
    for k in ("OTHER_SERVICE_PASSWORD", "NEXTCLOUD_APP_PASSWORD", "AWS_SECRET_ACCESS_KEY", "DEEPSEEK_X"):
        monkeypatch.setenv(k, SENTINEL)
    monkeypatch.setenv("LLM_API_KEY", "llm-ok")
    monkeypatch.setenv("JOB_AGENT_API_TOKEN", "tok-ok")
    monkeypatch.setenv("CV_PUBLISH", "off")
    out = env.tmp / "env.json"
    go(env, monkeypatch, "done", CV_FAKE_OUT=str(out))
    seen = set(json.loads(out.read_text())["env"])
    for bad in ("OTHER_SERVICE_PASSWORD", "NEXTCLOUD_APP_PASSWORD", "AWS_SECRET_ACCESS_KEY", "DEEPSEEK_X"):
        assert bad not in seen
    assert {"LLM_API_KEY", "JOB_AGENT_API_TOKEN", "CV_PUBLISH", "PATH"} <= seen
    assert all(k in cv_runner.ENV_ALLOW or k.startswith(cv_runner.ENV_ALLOW_PREFIXES) or k in
               ("LC_CTYPE", "__CF_USER_TEXT_ENCODING") for k in seen), seen


def test_a_token_file_becomes_the_drivers_token_and_the_path_is_not_passed_on(tmp_path):
    f = tmp_path / "tok"
    f.write_text("tok-from-file\n")
    env = cv_runner.scrubbed_env({"PATH": "/bin", "JOB_AGENT_API_TOKEN_FILE": str(f), "OTHER": SENTINEL})
    assert env == {"PATH": "/bin", "JOB_AGENT_API_TOKEN": "tok-from-file"}
    assert cv_runner.scrubbed_env({"PATH": "/bin", "JOB_AGENT_API_TOKEN": "a",
                                   "JOB_AGENT_API_TOKEN_FILE": str(f)})["JOB_AGENT_API_TOKEN"] == "a"
    assert "JOB_AGENT_API_TOKEN" not in cv_runner.scrubbed_env({"JOB_AGENT_API_TOKEN_FILE": str(tmp_path / "none")})


def test_every_llm_variable_reaches_the_driver_whatever_its_name():
    """Prod keeps the key under its legacy name; the first staging run failed on it (LLM not configured)."""
    from core import llm
    env = {n: "v" for n in llm.ENV_NAMES}
    assert set(cv_runner.scrubbed_env({**env, "OTHER_KEY": "x"})) == set(llm.ENV_NAMES)


def test_the_allow_list_is_the_documented_one():
    assert set(cv_runner.ENV_ALLOW) >= {"JOB_AGENT_API_URL", "JOB_AGENT_API_TOKEN", "PATH", "HOME", "LANG", "NODE_PATH"}
    assert set(cv_runner.ENV_ALLOW_PREFIXES) == {"LLM_", "CV_"}
    assert ".env" in open(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".dockerignore")).read().split()


def test_the_driver_gets_the_run_input_on_stdin_not_in_argv(env, monkeypatch):
    run = new_run(env, directions=f"directions {SENTINEL}",
                  decision={"kind": "fix", "company": "Acme AG"})
    out = env.tmp / "spec.json"
    go(env, monkeypatch, "needs_you", run=run, CV_FAKE_OUT=str(out))
    rec = json.loads(out.read_text())
    assert rec["spec"]["directions"] == f"directions {SENTINEL}"
    assert rec["spec"]["fixes"] == {"company": "Acme AG"} and rec["spec"]["job_id"] == JOB
    assert SENTINEL not in " ".join(rec["argv"])


def test_an_approve_decision_goes_to_the_driver_as_a_decision(env, monkeypatch):
    run = new_run(env, decision={"kind": "revise", "notes": "shorter"})
    out = env.tmp / "spec.json"
    go(env, monkeypatch, "done", run=run, type="cv_resume", CV_FAKE_OUT=str(out))
    spec = json.loads(out.read_text())["spec"]
    assert spec["decision"] == {"kind": "revise", "notes": "shorter"} and spec["fixes"] == {}


# ── events become state ─────────────────────────────────────────────────────

def test_a_version_event_stores_the_version_and_opens_the_approval_gate(env, monkeypatch):
    run, task = go(env, monkeypatch, "version")
    assert task["status"] == "succeeded"
    assert run["status"] == "awaiting_approval" and run["gate_kind"] == "approval" and run["gate_seq"] == 1
    v = env.user.get_application_version(JOB, 1)
    assert v["trigger"] == "first" and v["page_count"] == 2
    assert v["master_version"] == 1 and v["identity_version"] == 1
    assert v["lint_failed"] == ["pages"] and v["critique_unresolved"] is True
    assert v["summary"]["master_version"] == 1 and v["summary"]["contact_profile"] == "swiss"
    assert v["rel_dir"] == f"cv_versions/{env.user.user_id}/{JOB}/v1"


def test_the_version_files_are_immutable_copies_with_recorded_hashes(env, monkeypatch):
    go(env, monkeypatch, "version")
    v = env.user.get_application_version(JOB, 1)
    base = os.path.join(str(env.tmp / "vol"), v["rel_dir"])
    pdf = open(os.path.join(base, "Alex_Example_CV_Acme_Pm.pdf"), "rb").read()
    assert hashlib.sha256(pdf).hexdigest() == v["pdf_sha256"] and len(pdf) == v["pdf_size"]
    assert hashlib.sha256(open(os.path.join(base, "Alex_Example_CV_Acme_Pm.docx"), "rb").read()).hexdigest() == v["docx_sha256"]
    assert os.path.isfile(os.path.join(base, "review.json"))
    assert sorted(os.listdir(os.path.join(base, "pages"))) == ["p-1.png", "p-2.png"]
    assert env.pages and env.pages[0].endswith(".pdf")


def test_a_revision_creates_the_next_version_with_the_notes(env, monkeypatch):
    go(env, monkeypatch, "version")
    run = env.user.get_latest_application_run(JOB)
    env.user.decide_application_gate(run["id"], 1, {"kind": "revise", "notes": "a bit shorter"})
    run2, _ = go(env, monkeypatch, "version", run=env.user.get_application_run(run["id"]), type="cv_resume")
    v2 = env.user.get_application_version(JOB, 2)
    assert v2["trigger"] == "revision" and v2["notes"] == "a bit shorter"
    assert env.user.get_application_version(JOB, 1)["trigger"] == "first"
    assert run2["gate_seq"] == 2


def test_needs_you_opens_the_fix_gate_with_field_names_only(env, monkeypatch):
    run, task = go(env, monkeypatch, "needs_you")
    assert task["status"] == "succeeded"
    assert run["status"] == "needs_you" and run["gate_kind"] == "fix" and run["gate_fields"] == ["company"]


def test_done_approves_the_latest_version_and_marks_the_run_ready(env, monkeypatch):
    go(env, monkeypatch, "version")
    run = env.user.get_latest_application_run(JOB)
    env.user.decide_application_gate(run["id"], 1, {"kind": "approve"})
    run2, _ = go(env, monkeypatch, "done", run=env.user.get_application_run(run["id"]), type="cv_resume")
    assert run2["status"] == "ready"
    assert env.user.get_application_version(JOB, 1)["approved"] == 1


def test_done_approves_the_version_named_in_the_decision(env, monkeypatch):
    go(env, monkeypatch, "version")
    run = env.user.get_latest_application_run(JOB)
    env.user.decide_application_gate(run["id"], 1, {"kind": "revise", "notes": "n"})
    go(env, monkeypatch, "version", run=env.user.get_application_run(run["id"]), type="cv_resume")
    run = env.user.get_latest_application_run(JOB)
    env.user.decide_application_gate(run["id"], 2, {"kind": "approve", "version": 1})
    go(env, monkeypatch, "done", run=env.user.get_application_run(run["id"]), type="cv_resume")
    assert env.user.get_application_version(JOB, 1)["approved"] == 1
    assert env.user.get_application_version(JOB, 2)["approved"] == 0


def test_step_events_update_the_run_step(env, monkeypatch):
    run, _ = go(env, monkeypatch, "version")
    assert run["step"] == "approval"


def test_progress_and_control_lines_become_task_events_and_other_lines_do_not(env, monkeypatch):
    _, task = go(env, monkeypatch, "version")
    lines = [e["line"] for e in env.user.get_task_events(task["id"])]
    assert "cv_agent: Rendering documents" in lines
    assert any(l.startswith("CV_EVENT ") for l in lines)
    assert "some other library line" not in lines


# ── failures ────────────────────────────────────────────────────────────────

def test_an_error_event_fails_the_run_with_its_plain_message(env, monkeypatch):
    run, task = go(env, monkeypatch, "error")
    assert run["status"] == "failed" and run["error"] == "ApiError: plain words"
    assert task["status"] == "failed" and task["error"] == "ApiError: plain words"


def test_a_crash_leaves_a_resumable_failed_run(env, monkeypatch):
    run, task = go(env, monkeypatch, "crash")
    assert run["status"] == "failed" and "stopped unexpectedly" in run["error"]
    assert task["status"] == "failed" and SENTINEL not in (task["error"] or "")
    assert env.user.transition_application_run(run["id"], "queued")["status"] == "queued"     # Retry


def test_a_segment_that_ends_without_a_result_fails_the_run(env, monkeypatch):
    run, _ = go(env, monkeypatch, "silent")
    assert run["status"] == "failed" and "without a result" in run["error"]


def test_the_twenty_minute_timeout_fails_the_run_in_plain_words(env, monkeypatch):
    run, task = go(env, monkeypatch, "hang", timeout=0.6)
    assert run["status"] == "failed" and "timed out" in run["error"].lower()
    assert task["status"] == "failed"


def test_the_heartbeat_is_the_cv_one(env, monkeypatch):
    go(env, monkeypatch, "version")
    assert env.db.get_cv_worker_heartbeat() is not None
    assert env.db.get_worker_heartbeat() is None


# ── prerequisite guard (C7) ─────────────────────────────────────────────────

def test_no_master_fails_the_run_before_launching_anything(env, monkeypatch):
    with env.user._conn() as c:
        c.execute("DELETE FROM master_cv_versions")
    out = env.tmp / "never.json"
    run, task = go(env, monkeypatch, "done", CV_FAKE_OUT=str(out))
    assert run["status"] == "failed" and "Import or fix your master CV" in run["error"]
    assert task["status"] == "failed" and not out.exists()


def test_an_invalid_master_says_fix_it(env, monkeypatch):
    bad = F.load("master_cv", "legacy_master.json")
    bad["profile"] = ""
    with env.user._conn() as c:
        c.execute("DELETE FROM master_cv_versions")
    # an empty master document: the guard checks usability, not just presence
    with env.user._conn() as c:
        c.execute("INSERT INTO master_cv_versions (user_id, version, content, content_sha256, export_sha256, "
                  "size_bytes, author, summary, created_at) VALUES (?, 1, '{}', 'a', 'b', 2, 'migration', 's', 't')",
                  (env.user.user_id,))
    run, _ = go(env, monkeypatch, "done")
    assert run["status"] == "failed" and "Import or fix your master CV" in run["error"]


def test_no_identity_fails_the_run_in_plain_words(env, monkeypatch):
    with env.user._conn() as c:
        c.execute("DELETE FROM cv_identity")
    run, task = go(env, monkeypatch, "done")
    assert run["status"] == "failed" and "Import your CV identity" in run["error"]
    assert task["status"] == "failed"


def test_a_run_that_is_not_queued_is_not_started(env, monkeypatch):
    run = new_run(env)
    env.user.transition_application_run(run["id"], "running")
    out = env.tmp / "never.json"
    after, task = go(env, monkeypatch, "done", run=run, CV_FAKE_OUT=str(out))
    assert after["status"] == "running" and task["status"] == "failed" and not out.exists()


def test_the_runner_pins_the_master_version_on_the_run(env, monkeypatch):
    run, _ = go(env, monkeypatch, "needs_you")
    assert run["master_version"] == 1


# ── unit: the page renderer is a thin wrapper over pdftoppm ─────────────────

def test_render_pages_names_pages_consecutively(tmp_path, monkeypatch):
    import shutil
    if not shutil.which("pdftoppm"):
        pytest.skip("pdftoppm not installed here (it is in the cv image)")
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(F.one_page_pdf())
    n = cv_runner.render_pages(str(pdf), str(tmp_path / "pages"))
    assert n == 1 and os.listdir(tmp_path / "pages") == ["p-1.png"]
    assert open(tmp_path / "pages" / "p-1.png", "rb").read(8) == b"\x89PNG\r\n\x1a\n"
