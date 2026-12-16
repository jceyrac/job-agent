"""core/cv_agent/driver.py — one graph segment of an application run (spec 054, T028).

    python -m core.cv_agent.driver --run <run_id> --mode prepare|resume   (JSON on stdin)

The cv-runner starts this once per task. A segment runs the existing agent graph from where it
is (a fresh start, or a paused gate) to the NEXT stop, then exits:

* gate 1 is answered by ``app_gate.decide_analysis`` (no keyboard): either it proceeds, or the
  segment stops with ``needs_you`` and the names of the fields the owner must supply;
* the approval gate is only ever answered by the owner (approve, or revise with notes);
* a segment ends at ``version`` (a rendered CV is waiting for approval), ``needs_you`` or ``done``.

Protocol: besides the agent's own ``cv_agent:`` progress lines, the driver prints ONLY control
lines ``CV_EVENT {json}`` whose keys are limited to ``type, step, fields, dir, message`` — never
document text, never directions or notes, never contact details. A failure prints one ``error``
event (a class name and a plain message) and exits 1; no traceback ever reaches the output.

The state of the run lives in the LangGraph checkpointer (thread ``app-<run_id>``). This module
never touches the database: the runner process persists what the events say (research R5).

stdin (JSON): ``job_id``, optional ``profile_id``, ``directions``, ``fixes`` (``title``,
``company``, ``proposed_profile``) and, on a resume at the approval gate,
``decision`` = ``{"kind": "approve"}`` or ``{"kind": "revise", "notes": "..."}``.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from core import llm
from core.cv_agent import api_client as api
from core.cv_agent import renderer
from core.cv_agent.app_gate import decide_analysis
from core.cv_agent.cli import checkpoint_db_path, interrupt_payload, resolve_profile_id
from core.cv_agent.graph import compile_graph
from core.master_cv import MasterCVError

EXIT_ERROR = 1

# The step shown to the owner while a node is about to run (display only).
_STEP_OF_NODE = {
    "resolve_reference": "analysing", "refresh_context": "analysing", "extract_requirements": "analysing",
    "analyze_and_plan": "analysing", "analysis_gate": "analysing",
    "tailor_cv": "writing", "draft_cover_letter": "writing", "draft_recruiter_message": "writing",
    "self_critique": "writing",
    "render": "rendering", "lint": "rendering", "publish": "rendering",
    "approval_gate": "approval", "file_and_record": "approval",
}

# Errors whose message is plain words by construction (they never carry a personal value).
_PLAIN = (renderer.IdentityUnavailable, renderer.HarnessUnavailable, renderer.MasterCVUnavailable,
          api.ApiError, MasterCVError)


def emit(type: str, **fields) -> None:
    """One control line. Keys are limited to type, step, fields, dir, message (asserted)."""
    assert set(fields) <= {"step", "fields", "dir", "message"}, "unexpected CV_EVENT key"
    print("CV_EVENT " + json.dumps({"type": type, **fields}, ensure_ascii=False), flush=True)


def _log_frames(exc: BaseException) -> None:
    """The promised "service log": the class and the code locations only, on stderr.

    Never the exception message or frame locals, which can carry document text (master CV, job ad).
    """
    import traceback
    frames = " < ".join(f"{os.path.basename(f.filename)}:{f.lineno}" for f in reversed(traceback.extract_tb(exc.__traceback__)))
    print(f"cv_agent: unexpected {type(exc).__name__} at {frames[-600:]}", flush=True)  # one progress line


def _error_message(exc: BaseException) -> str:
    if isinstance(exc, _PLAIN):
        return f"{type(exc).__name__}: {exc}"
    return f"{type(exc).__name__}: unexpected error (see the service log)"


class _Segment:
    def __init__(self, run_id: str, spec: dict):
        self.thread = f"app-{run_id}"
        self.spec = spec
        self.directions = spec.get("directions") or ""
        self.fixes = spec.get("fixes") or {}
        self.config = {"configurable": {"thread_id": self.thread}}
        self.step = None

    # -- steps ---------------------------------------------------------------

    def step_to(self, step: str) -> None:
        if step != self.step:
            self.step = step
            emit("step", step=step)

    def _track(self, app, stream) -> None:
        """Consume a graph stream, announcing the step of the node about to run."""
        for _chunk in stream:
            self._announce(app)
        # The checkpoint of the last step can land after its chunk (async durability), so the state read
        # inside the loop may be one step behind: read it once more when the stream has ended.
        self._announce(app)

    def _announce(self, app) -> None:
        nxt = app.get_state(self.config).next
        if nxt and nxt[0] in _STEP_OF_NODE:
            self.step_to(_STEP_OF_NODE[nxt[0]])

    # -- gates ---------------------------------------------------------------

    def _at_gate(self, app):
        snap = app.get_state(self.config)
        return snap.next[0] if snap.next else None, snap

    def run(self, mode: str) -> int:
        renderer.require_identity()                        # plain-words stop, before anything is written
        if not llm.is_configured():
            raise api.ApiError("the LLM is not configured on the CV service (LLM_API_KEY)")
        self.step_to("started")
        profile_id = resolve_profile_id(self.spec.get("profile_id"))
        job_id = self.spec["job_id"]

        with SqliteSaver.from_conn_string(checkpoint_db_path()) as saver:
            app = compile_graph(checkpointer=saver)
            node, snap = self._at_gate(app)
            if mode == "prepare" or (node is None and not snap.values):
                # A fresh thread (also a "resume" of a run that failed before the graph started).
                if self._start(app, job_id, profile_id):
                    return 0
            elif node == "approval_gate":
                self._track(app, app.stream(Command(resume=self._approval_answer()), self.config,
                                            stream_mode="updates"))
            elif node is None:
                raise api.ApiError("the run has already finished")
            elif node != "analysis_gate":
                # A segment that failed in the middle of the graph: continue from the checkpoint.
                self._track(app, app.stream(None, self.config, stream_mode="updates"))

            return self._drive(app)

    def _start(self, app, job_id: str, profile_id) -> bool:
        """Start the graph on a fresh thread. Returns True when the segment already ended
        (a blank title or company stops before any LLM call)."""
        job = api.get_job(job_id)["job"]
        pre = decide_analysis({"job_title": job.get("title"), "job_company": job.get("company"),
                               "contact_profile_flag": None}, self.directions, self.fixes)
        if pre["stop"]:
            emit("needs_you", fields=pre["fields"])
            return True
        initial = {"reference": job_id, "profile_id": profile_id, "force_letter": False,
                   "thread_id": self.thread, "job_title": "", "job_company": "",
                   "contact_override": None, "country_override": None,
                   "revision_count": 0, "refine_notes": [],
                   # the master version the runner pinned for this run (None = current)
                   "master_version": self.spec.get("master_version")}
        self._track(app, app.stream(initial, self.config, stream_mode="updates"))
        return False

    def _approval_answer(self) -> dict:
        d = self.spec.get("decision") or {}
        if d.get("kind") == "approve":
            return {"approved": True, "approval_notes": ""}
        if d.get("kind") == "revise":
            return {"approved": False, "approval_notes": d.get("notes") or ""}
        raise api.ApiError("the approval decision is missing")

    def _drive(self, app) -> int:
        """From wherever the graph is: answer gate 1 automatically, stop at the next owner decision."""
        while True:
            node, snap = self._at_gate(app)
            if node is None:
                emit("done")
                return 0
            if node == "approval_gate":
                emit("version", dir=((snap.values.get("output_paths") or {}).get("local_dir") or ""))
                return 0
            if node != "analysis_gate":
                raise api.ApiError(f"the run paused at an unexpected step ({node})")
            result = decide_analysis(interrupt_payload(snap) or {}, self.directions, self.fixes)
            if result["stop"]:
                emit("needs_you", fields=result["fields"])
                return 0
            self._track(app, app.stream(Command(resume=result["decision"]), self.config,
                                        stream_mode="updates"))


def run_segment(run_id: str, mode: str, spec: dict) -> int:
    """Run one segment; always returns an exit code (0 = stopped cleanly, 1 = error event printed)."""
    try:
        return _Segment(run_id, spec).run(mode)
    except KeyboardInterrupt:
        emit("error", message="interrupted")
        return EXIT_ERROR
    except Exception as exc:  # noqa: BLE001 — one plain event, never a traceback
        if not isinstance(exc, _PLAIN):
            _log_frames(exc)
        emit("error", message=_error_message(exc))
        return EXIT_ERROR


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m core.cv_agent.driver")
    ap.add_argument("--run", required=True)
    ap.add_argument("--mode", required=True, choices=("prepare", "resume"))
    args = ap.parse_args(argv)
    try:
        spec = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        emit("error", message="the driver input is not valid JSON")
        return EXIT_ERROR
    if not isinstance(spec, dict) or not spec.get("job_id"):
        emit("error", message="the driver input has no job_id")
        return EXIT_ERROR
    return run_segment(args.run, args.mode, spec)


if __name__ == "__main__":
    sys.exit(main())
