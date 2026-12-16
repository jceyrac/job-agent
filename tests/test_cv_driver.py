"""The CV driver: one graph segment, printed as control lines (spec 054, T027).

The real graph runs with a fake API, a scripted LLM and a fake renderer (tests/cv_flow.py).
"""
from __future__ import annotations

import io
import json
import re

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

import cv_flow as F
from core.cv_agent import app_gate, cli, driver, renderer
from core.cv_agent.graph import compile_graph

ALLOWED_KEYS = {"type", "step", "fields", "dir", "message"}


@pytest.fixture
def flow(monkeypatch, tmp_path):
    api = F.install(monkeypatch, tmp_path)
    yield api, tmp_path
    F.teardown()


def segment(capsys, run="r1", mode="prepare", **spec):
    spec.setdefault("job_id", F.JOB_ID)
    code = driver.run_segment(run, mode, spec)
    out = capsys.readouterr()
    events = [json.loads(l[len("CV_EVENT "):]) for l in out.out.splitlines() if l.startswith("CV_EVENT ")]
    return code, events, out


def api_calls(api):
    return api.calls


def types(events):
    return [e["type"] for e in events]


def test_a_clean_job_runs_to_the_approval_gate_and_exits_zero(flow, capsys):
    code, events, out = segment(capsys, directions="emphasise payments")
    assert code == 0
    assert types(events)[0] == "step" and events[0]["step"] == "started"
    assert [e["step"] for e in events if e["type"] == "step"] == ["started", "analysing", "writing", "rendering", "approval"]
    assert types(events)[-1] == "version" and events[-1]["dir"]
    assert not any(e["type"] in ("error", "needs_you", "done") for e in events)


def test_stdout_carries_only_control_lines_and_progress_lines(flow, capsys):
    _, events, out = segment(capsys)
    for line in out.out.splitlines():
        assert line.startswith("CV_EVENT ") or line.startswith("cv_agent:"), line
    for e in events:
        assert set(e) <= ALLOWED_KEYS


def test_the_run_thread_is_app_run_id(flow, capsys):
    segment(capsys, run="abc123")
    with SqliteSaver.from_conn_string(str(flow[1] / "ckpt.sqlite")) as saver:
        app = compile_graph(saver)
        snap = app.get_state({"configurable": {"thread_id": "app-abc123"}})
    assert tuple(snap.next) == ("approval_gate",)


def test_a_blank_title_stops_before_any_llm_call(flow, capsys, monkeypatch):
    api, tmp = flow
    api.job["title"] = "  "
    from core.cv_agent import nodes
    monkeypatch.setattr(nodes.llm, "call", lambda *a, **k: (_ for _ in ()).throw(AssertionError("LLM called")))
    code, events, _ = segment(capsys)
    assert code == 0
    assert events[-1] == {"type": "needs_you", "fields": ["title"]}
    assert not [c for c in api_calls(flow[0]) if c[0] == "set_status"]


def test_a_blank_company_stops_with_the_field_name_only(flow, capsys):
    flow[0].job["company"] = ""
    _, events, out = segment(capsys)
    assert events[-1] == {"type": "needs_you", "fields": ["company"]}
    assert "Acme" not in out.out


def test_fixes_resolve_a_blank_title_and_the_run_goes_on(flow, capsys):
    flow[0].job["title"] = ""
    code, events, _ = segment(capsys, fixes={"title": "Product Lead"})
    assert code == 0 and types(events)[-1] == "version"


def test_the_contact_flag_stops_at_the_gate_and_names_the_field(flow, capsys):
    flow[0].job["location"] = "Zurich or Paris"
    code, events, _ = segment(capsys)
    assert code == 0
    assert events[-1] == {"type": "needs_you", "fields": ["contact_profile"]}


def test_resume_after_the_contact_fix_continues_from_the_gate(flow, capsys):
    flow[0].job["location"] = "Zurich or Paris"
    segment(capsys)
    code, events, _ = segment(capsys, mode="resume", fixes={"proposed_profile": "swiss"})
    assert code == 0 and types(events)[-1] == "version"
    data = _rendered_data(flow[1])
    assert data["contact"] == "CH"


def test_a_stop_never_archives_the_job(flow, capsys):
    flow[0].job["location"] = "Zurich or Paris"
    segment(capsys)
    assert not [c for c in flow[0].calls if c[0] == "set_status"]


def test_a_missing_score_is_not_a_stop(flow, capsys):
    flow[0].score = None
    _, events, _ = segment(capsys)
    assert types(events)[-1] == "version"


def test_approve_files_the_application_and_finishes(flow, capsys):
    segment(capsys)
    code, events, _ = segment(capsys, mode="resume", decision={"kind": "approve"})
    assert code == 0 and types(events)[-1] == "done"
    # (the fake job's computed id differs from the fixed fake id; the real DB id is the computed one)
    assert [c for c in flow[0].calls if c[0] == "set_status" and c[2] == "ready"]


def test_revise_renders_a_new_pass_and_stops_at_the_gate_again(flow, capsys):
    segment(capsys)
    code, events, _ = segment(capsys, mode="resume", decision={"kind": "revise", "notes": "shorter profile"})
    assert code == 0 and types(events)[-1] == "version"
    assert not [c for c in flow[0].calls if c[0] == "set_status"]


def test_resume_of_a_finished_run_is_a_plain_error(flow, capsys):
    segment(capsys, run="fin")
    segment(capsys, run="fin", mode="resume", decision={"kind": "approve"})
    code, events, _ = segment(capsys, run="fin", mode="resume", decision={"kind": "approve"})
    assert code == 1 and events[-1]["type"] == "error" and "finished" in events[-1]["message"]


def test_a_failure_prints_a_class_and_a_plain_message_never_a_traceback(flow, capsys, monkeypatch):
    SENT = "SENTINEL-054-DRIVER"
    monkeypatch.setattr(renderer.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(ValueError(SENT)))
    code, events, out = segment(capsys)
    assert code == 1 and events[-1]["type"] == "error"
    assert "ValueError" in events[-1]["message"] and SENT not in events[-1]["message"]
    assert "Traceback" not in out.out and "Traceback" not in out.err and SENT not in out.out + out.err


def test_missing_identity_is_a_plain_error_before_the_graph(flow, capsys):
    flow[0].identity = None
    code, events, _ = segment(capsys)
    assert code == 1 and "Import your CV identity" in events[-1]["message"]
    assert not (flow[1] / "ckpt.sqlite").exists()


def test_the_driver_never_touches_the_database():
    src = open(driver.__file__, encoding="utf-8").read()
    assert "JobStorage" not in src and "sqlite3.connect" not in src


# ── SC-003: the CLI path and the app path are the same ──────────────────────

def _rendered_data(tmp):
    import glob
    files = glob.glob(str(tmp / "cv_outputs" / "*" / "cv_data_*.json"))
    assert len(files) == 1
    return json.load(open(files[0], encoding="utf-8"))


def test_cli_and_app_give_identical_resume_dicts_and_final_state(monkeypatch, tmp_path, capsys):
    """Same inputs, same graph, same stubs: the CLI's `--auto` answer and the app's are equal, and the
    two runs end in the same state and the same rendered data (modulo the output folder)."""
    results = {}
    for path in ("cli", "app"):
        sub = tmp_path / path
        sub.mkdir()
        F.install(monkeypatch, sub)
        try:
            if path == "cli":
                answered = []
                real = Command

                def spy(resume=None, **kw):
                    answered.append(resume)
                    return real(resume=resume, **kw)
                monkeypatch.setattr(cli, "Command", spy)
                monkeypatch.setattr(cli.llm, "is_configured", lambda: True)
                code = cli.main([F.JOB_ID, "--auto", "--directives", "emphasise payments"])
                capsys.readouterr()
                assert code == 0
                results[path] = {"answer": answered[0], "data": _rendered_data(sub)}
            else:
                code, events, _ = segment(capsys, run="rr", directions="emphasise payments")
                assert code == 0
                results[path] = {"answer": app_gate.decide_analysis(
                    {"job_title": "Product Manager", "job_company": "Acme", "contact_profile_flag": None},
                    "emphasise payments")["decision"], "data": _rendered_data(sub)}
        finally:
            F.teardown()
    assert results["cli"]["answer"] == results["app"]["answer"]
    strip = lambda d: {k: v for k, v in d.items() if k != "photo"}          # the photo path holds the folder
    assert strip(results["cli"]["data"]) == strip(results["app"]["data"])


# ── resume edge cases (spec 054, T039) ──────────────────────────────────────

def test_a_resume_with_no_checkpoint_starts_fresh_with_the_fixes(flow, capsys):
    flow[0].job["company"] = ""
    code, events, _ = segment(capsys, run="fresh1", mode="resume", fixes={"company": "Acme AG"})
    assert code == 0 and types(events)[-1] == "version"


def test_a_resume_with_no_checkpoint_and_still_blank_stops_again(flow, capsys):
    flow[0].job["company"] = ""
    code, events, _ = segment(capsys, run="fresh2", mode="resume")
    assert code == 0 and events[-1] == {"type": "needs_you", "fields": ["company"]}


def test_a_segment_that_failed_mid_graph_continues_from_the_checkpoint(flow, capsys, monkeypatch):
    calls = {"n": 0}
    real = renderer.subprocess.run

    def flaky(cmd, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("renderer down")
        return real(cmd, **kw)
    monkeypatch.setattr(renderer.subprocess, "run", flaky)
    code, events, _ = segment(capsys, run="mid")
    assert code == 1 and events[-1]["type"] == "error"
    llm_calls = []
    from core.cv_agent import nodes
    real_llm = nodes.llm.call
    monkeypatch.setattr(nodes.llm, "call", lambda *a, **k: (llm_calls.append(1), real_llm(*a, **k))[1])
    code, events, _ = segment(capsys, run="mid", mode="resume")
    assert code == 0 and types(events)[-1] == "version"
    assert llm_calls == []                      # nothing before the failed step was redone


def test_an_unexpected_error_is_logged_as_frames_only(capsys, monkeypatch):
    """The plain message says "see the service log", so the log must exist, without document text."""
    from core.cv_agent import driver

    class Boom(driver._Segment):
        def run(self, mode):
            raise FileNotFoundError("SECRET-MASTER-TEXT /x/y")

    monkeypatch.setattr(driver, "_Segment", Boom)
    assert driver.run_segment("r1", "prepare", {"job_id": "j"}) == driver.EXIT_ERROR
    cap = capsys.readouterr()
    assert "cv_agent: unexpected FileNotFoundError at" in cap.out and "test_cv_driver.py" in cap.out
    assert "SECRET-MASTER-TEXT" not in cap.err + cap.out


def test_the_last_step_is_announced_even_when_the_checkpoint_lags_the_stream(capsys):
    """CI flake: with async durability get_state can be one step behind the last chunk."""
    from types import SimpleNamespace
    from core.cv_agent import driver

    class LaggyApp:
        def __init__(self):
            self.reads = 0

        def get_state(self, _cfg):
            self.reads += 1
            # inside the loop the state still says "publish is next"; once the stream has ended it is final
            return SimpleNamespace(next=("approval_gate",) if self.reads > 1 else ("publish",))

    seg = driver._Segment.__new__(driver._Segment)
    seg.config, seg.step = {}, None
    seg._track(LaggyApp(), iter([{"lint": {}}]))
    steps = [json.loads(l[len("CV_EVENT "):])["step"] for l in capsys.readouterr().out.splitlines() if l.startswith("CV_EVENT ")]
    assert steps == ["rendering", "approval"]
