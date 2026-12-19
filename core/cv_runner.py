"""core/cv_runner.py — the CV runner: one claimed cv task = one graph segment (spec 054, T030).

Run by ``python -m core.worker --types cv_prepare,cv_resume`` in the hardened ``cv-runner``
container. For each claimed task it:

1. checks the prerequisites (a usable master CV and the CV identity; cto C7) in plain words;
2. moves the run ``queued -> running``;
3. starts the driver (``core.cv_agent.driver``) in a SCRUBBED environment (cto C2: an allow-list,
   so no other secret of the service reaches the agent), feeding it the run input on stdin;
4. persists the driver's control lines (``CV_EVENT``) as run state: steps, a stop for the owner
   (``needs_you``), a rendered version (``version``), completion (``done``) or an error;
5. stores each version as an immutable copy with hashes and server-rendered page images.

The driver never touches the database (the agent boundary); this process, which may use
``JobStorage``, is the only writer. Nothing here logs document text, directions or contact details:
errors stored on a run are plain words.
"""
from __future__ import annotations

import collections
import glob
import hashlib
import json
import os
import re
import select
import shutil
import subprocess
import time
from datetime import datetime, timezone

from core import cv_summary, llm, master_cv
from core import paths
from core.storage import AlreadyApproved, JobStorage, swallow_busy
from core.tasks import TASK_TIMEOUTS, command_for

# cto C2: the driver gets these variables and nothing else (the runner's own env_file holds more).
ENV_ALLOW = ("JOB_AGENT_API_URL", "JOB_AGENT_API_TOKEN", "JOB_AGENT_DATA_DIR",
             "PATH", "HOME", "LANG", "LC_ALL", "NODE_PATH") + llm.ENV_NAMES
ENV_ALLOW_PREFIXES = ("LLM_", "CV_")

_CV_EVENT = "CV_EVENT "
_PROGRESS = "cv_agent:"
_EVENT_BATCH = 50
_PAGE_DPI = 144                     # pdftoppm 2x of the 72 dpi PDF point grid
_TERMINAL = ("needs_you", "version", "done", "error")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def data_root() -> str:
    """The data volume: where ``cv_versions/`` lives."""
    return paths.DATA_DIR


def scrubbed_env(environ=None) -> dict:
    """The driver's whole environment. The agent's API token may come from a file (the runner
    reads it; the file path itself is not passed on), so a token never has to sit in ``.env``."""
    environ = os.environ if environ is None else environ
    env = {k: v for k, v in environ.items() if k in ENV_ALLOW or k.startswith(ENV_ALLOW_PREFIXES)}
    if not env.get("JOB_AGENT_API_TOKEN") and environ.get("JOB_AGENT_API_TOKEN_FILE"):
        try:
            with open(environ["JOB_AGENT_API_TOKEN_FILE"], encoding="utf-8") as f:
                env["JOB_AGENT_API_TOKEN"] = f.read().strip()
        except OSError:
            pass                                   # the driver then fails in plain words (no token)
    return env


def output_root() -> str:
    return os.environ.get("CV_OUTPUT_DIR") or os.path.join(paths.DATA_DIR, "cv_outputs")


# ── prerequisites (C7) ──────────────────────────────────────────────────────

def _prerequisite_problem(user: JobStorage) -> str | None:
    """Plain words, or ``None``. A master that cannot be used is the same message as none."""
    row = user.get_master_cv()
    if row is None:
        return "Import or fix your master CV (none on the server)."
    content = row["content"]
    if not isinstance(content, dict) or not content.get("roles") or not content.get("profile") \
            or master_cv.validate(content):
        return "Import or fix your master CV (it fails the save rules)."
    if user.get_cv_identity() is None:
        return "Import your CV identity first (see docs/cv-identity.md)."
    return None


# ── page images ─────────────────────────────────────────────────────────────

def render_pages(pdf: str, outdir: str) -> int:
    """PNG per page at 2x with ``pdftoppm``, named ``p-1.png``, ``p-2.png``... Returns the count.

    Run by the runner right after a version is stored (never in an HTTP handler); rebuildable
    from the PDF, so it is excluded from the backup.
    """
    os.makedirs(outdir, exist_ok=True)
    stem = os.path.join(outdir, "pg")
    try:
        subprocess.run(["pdftoppm", "-png", "-r", str(_PAGE_DPI), pdf, stem], check=True,
                       capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("could not render the page images") from None
    made = sorted(glob.glob(stem + "-*.png"), key=lambda p: int(re.search(r"-(\d+)\.png$", p).group(1)))
    for i, src in enumerate(made, 1):
        os.replace(src, os.path.join(outdir, f"p-{i}.png"))
    return len(made)


# ── a version ───────────────────────────────────────────────────────────────

def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _only(local_dir: str, pattern: str) -> str:
    found = glob.glob(os.path.join(local_dir, pattern))
    if len(found) != 1:
        raise RuntimeError("the rendered files are not as expected")
    return found[0]


def _store_version(user: JobStorage, run: dict, local_dir: str, decision: dict | None,
                   master_version: int | None, identity_version: int | None) -> dict:
    root = os.path.realpath(output_root())
    local = os.path.realpath(local_dir or "")
    if not local or os.path.commonpath([root, local]) != root or not os.path.isdir(local):
        raise RuntimeError("the rendered files are outside the output folder")
    pdf, docx = _only(local, "*.pdf"), _only(local, "*.docx")
    review_path = os.path.join(local, "review.json")
    review = {}
    if os.path.isfile(review_path):
        with open(review_path, encoding="utf-8") as f:
            review = json.load(f)

    job_id = run["job_id"]
    n = user.next_application_version(job_id)
    rel_dir = f"cv_versions/{user.user_id}/{job_id}/v{n}"
    dest = os.path.join(data_root(), rel_dir)
    try:
        os.makedirs(dest)
        shutil.copy2(pdf, os.path.join(dest, os.path.basename(pdf)))
        shutil.copy2(docx, os.path.join(dest, os.path.basename(docx)))
        if os.path.isfile(review_path):
            shutil.copy2(review_path, os.path.join(dest, "review.json"))
        pages = render_pages(os.path.join(dest, os.path.basename(pdf)), os.path.join(dest, "pages"))
        revise = (decision or {}).get("kind") == "revise"
        return user.add_application_version(
            job_id, run_id=run["id"], trigger="revision" if revise else "first",
            notes=(decision or {}).get("notes") if revise else None,
            master_version=master_version, identity_version=identity_version, page_count=pages,
            rel_dir=rel_dir, pdf_sha256=_sha256(pdf), docx_sha256=_sha256(docx),
            pdf_size=os.path.getsize(pdf), docx_size=os.path.getsize(docx),
            lint_failed=review.get("failed_lint") or [],
            critique_unresolved=bool(review.get("critique_unresolved")),
            summary=cv_summary.build_summary(review, master_version, (user.get_master_cv(master_version) or {}).get("content")))
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)         # no half-written version stays behind
        raise


# ── the segment ─────────────────────────────────────────────────────────────

def _terminate(proc: subprocess.Popen, grace: float = 5.0) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def _spec(run: dict) -> dict:
    d = run.get("decision") or {}
    spec = {"job_id": run["job_id"], "directions": run.get("directions") or "",
            "fixes": {}, "master_version": run.get("master_version")}
    if d.get("kind") == "fix":
        spec["fixes"] = {k: v for k, v in d.items() if k != "kind" and v}
    elif d.get("kind") in ("approve", "revise"):
        spec["decision"] = d
    return spec


def run_task(db: JobStorage, task: dict, state, *, argv: list[str] | None = None,
             timeout: float | None = None, heartbeat_interval: float = 15.0) -> None:
    """Run one claimed ``cv_prepare`` / ``cv_resume`` task to completion."""
    task_id = task["id"]
    run_id = (task.get("params") or {}).get("run_id")
    user = JobStorage(db.db_path, user_id=task["user_id"])
    run = user.get_application_run(run_id) if run_id else None

    def finish(status, error=None, exit_code=None):
        db.finish_task(task_id, status, exit_code=exit_code, error=error)

    if run is None or run["status"] != "queued":
        finish("failed", error="the run is not waiting to start")
        return
    problem = _prerequisite_problem(user)
    if problem:
        user.transition_application_run(run_id, "failed", error=problem)
        finish("failed", error=problem)
        return

    master = user.get_master_cv()
    identity = user.get_cv_identity()
    master_version = run.get("master_version") or master["version"]
    run = user.transition_application_run(run_id, "running", step="started", task_id=task_id,
                                          master_version=master_version)
    spec = _spec({**run, "decision": user.get_application_run(run_id)["decision"] or run.get("decision")})
    spec["master_version"] = master_version
    decision = spec.get("decision") or {}
    if argv is None:
        argv = command_for(task["type"], task["params"])
    if timeout is None:
        timeout = TASK_TIMEOUTS.get(task["type"], 20 * 60)

    proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            env=scrubbed_env())
    try:
        proc.stdin.write(json.dumps(spec, ensure_ascii=False).encode("utf-8"))
    except OSError:
        pass
    finally:
        try:
            proc.stdin.close()
        except OSError:
            pass

    fd = proc.stdout.fileno()
    deadline = time.monotonic() + timeout
    pending: list[str] = []
    buf = b""
    outcome: dict = {"kind": None, "message": None}
    tail = collections.deque(maxlen=1)

    def flush():
        if pending:
            db.append_task_events(task_id, pending)
            pending.clear()

    def handle(line: str) -> None:
        if line.startswith(_CV_EVENT):
            try:
                ev = json.loads(line[len(_CV_EVENT):])
            except ValueError:
                return
            pending.append(line)
            kind = ev.get("type")
            try:
                if kind == "step" and ev.get("step"):
                    user.set_application_run_step(run_id, ev["step"])
                elif kind == "needs_you":
                    user.open_application_gate(run_id, "fix", ev.get("fields") or [])
                    outcome["kind"] = "needs_you"
                elif kind == "version":
                    _store_version(user, user.get_application_run(run_id), ev.get("dir") or "", decision,
                                   master_version, identity["version"])
                    user.open_application_gate(run_id, "approval", [])
                    outcome["kind"] = "version"
                elif kind == "done":
                    latest = (user.list_application_versions(run["job_id"]) or [None])[0]
                    chosen = decision.get("version") or (latest or {}).get("version")
                    if chosen is not None:
                        try:
                            user.approve_application_version(run["job_id"], chosen)
                        except AlreadyApproved:
                            pass
                    user.transition_application_run(run_id, "ready", step="approval")
                    outcome["kind"] = "done"
                elif kind == "error":
                    outcome["kind"], outcome["message"] = "error", (ev.get("message") or "The preparation failed.")
            except Exception:  # noqa: BLE001 — a storage failure is a failed run, never a crash loop
                outcome["kind"], outcome["message"] = "error", "Could not save the result of the preparation."
        elif line.startswith(_PROGRESS):
            pending.append(line)
        # any other line (library chatter) is dropped: it could carry document text

    def pump(chunk: bytes) -> None:
        nonlocal buf
        buf += chunk
        *lines, buf = buf.split(b"\n")
        for raw in lines:
            line = raw.decode("utf-8", errors="replace").rstrip("\r")
            if line:
                handle(line)
        if len(pending) >= _EVENT_BATCH:
            flush()

    last_beat = time.monotonic()
    swallow_busy("heartbeat", lambda: db.set_cv_worker_heartbeat(_now()))
    reason = None
    while proc.poll() is None:
        now = time.monotonic()
        if now - last_beat >= heartbeat_interval:
            if swallow_busy("heartbeat", lambda: db.set_cv_worker_heartbeat(_now())):
                last_beat = now
        try:
            ready, _, _ = select.select([fd], [], [], 0.25)
        except (ValueError, OSError):
            ready = []
        if ready:
            try:
                chunk = os.read(fd, 65536)
            except OSError:
                chunk = b""
            if chunk:
                pump(chunk)
        if getattr(state, "stop", False):
            reason = "restarted"
        elif db.is_cancel_requested(task_id):
            reason = "cancelled"
        elif time.monotonic() >= deadline:
            reason = "timeout"
        if reason:
            _terminate(proc)
            break

    try:                                                   # drain what is left
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            pump(chunk)
    except OSError:
        pass
    if buf:
        pump(b"\n")
    code = proc.wait()
    flush()

    def fail(message: str) -> None:
        run_now = user.get_application_run(run_id)
        if run_now and run_now["status"] in ("queued", "running"):
            user.transition_application_run(run_id, "failed", error=message)
        finish("failed", error=message, exit_code=code)

    if reason == "timeout":
        return fail("The preparation timed out and was stopped. You can retry.")
    if reason == "restarted":
        return fail("The CV service was restarted while preparing. You can retry.")
    if reason == "cancelled":
        run_now = user.get_application_run(run_id)
        if run_now and run_now["status"] == "running":
            user.transition_application_run(run_id, "failed", error="Cancelled.")
        return finish("cancelled")
    if outcome["kind"] == "error":
        return fail(outcome["message"])
    if code != 0:
        return fail(f"The CV service stopped unexpectedly (exit {code}). You can retry.")
    if outcome["kind"] is None:
        return fail("The preparation ended without a result. You can retry.")
    finish("succeeded", exit_code=0)
