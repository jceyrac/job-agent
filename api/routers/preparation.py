"""api/routers/preparation.py — in-app CV preparation (spec 054, contracts/prepare-api.md).

Handlers only enqueue a ``cv_prepare`` task and read run state: no LLM call and no long work here
(the cv-runner container does that). The user comes from the token (``get_user_db``). Error bodies
use the standard envelope and never echo directions or document text.
"""
import glob
import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from core.cv_agent.app_gate import decide_analysis
from core.storage import (ApplicationRunActive, FindingNotFound, IllegalTransition, JobStorage, StaleGate,
                          VersionNotFound)

from core import paths
from api import schemas
from api.deps import AuthContext, get_user_db, require_scope
from api.write_log import log_write

router = APIRouter()

read_me = require_scope("read:me")
write_me = require_scope("write:me")
tasks_run = require_scope("tasks:run")

MAX_DIRECTIONS = 2000
MAX_NOTES = 4000
HEARTBEAT_FRESH = timedelta(seconds=60)

_PLAIN = {
    "prepare_disabled": "CV preparation in the app is not switched on yet.",
    "no_master": "Import or fix your master CV first.",
    "no_identity": "Import your CV identity first.",
}


def data_root() -> str:
    return paths.DATA_DIR


def flag_on(db: JobStorage, key: str) -> bool:
    return (db.get_config(key) or "").strip().lower() in ("1", "true", "on", "yes")


def run_model(run: dict) -> schemas.Run:
    gate = None
    if run.get("gate_kind"):
        gate = schemas.RunGate(kind=run["gate_kind"], seq=run["gate_seq"], fields=run.get("gate_fields") or [])
    return schemas.Run(
        id=run["id"], job_id=run["job_id"], status=run["status"], step=run.get("step"),
        directions=run.get("directions"), gate=gate, error=run.get("error"),
        master_version=run.get("master_version"), created_at=run["created_at"], updated_at=run["updated_at"])


def badge(run: dict | None) -> schemas.PreparationBadge | None:
    if not run:
        return None
    return schemas.PreparationBadge(
        status=run["status"], step=run.get("step"),
        needs_you=run["status"] in ("needs_you", "awaiting_approval"),
        missing=len(run.get("gate_fields") or []) if run.get("gate_kind") == "fix" else 0,
        updated_at=run.get("updated_at"))


def sort_rank(run: dict | None) -> int:
    """Applications list order: Needs you, then Preparing, then Ready, then the rest."""
    if run is None:
        return 3
    if run["status"] in ("needs_you", "awaiting_approval"):
        return 0
    if run["status"] in ("queued", "running"):
        return 1
    return 2 if run["status"] == "ready" else 3


def service_state(db: JobStorage) -> str:
    beat = db.get_cv_worker_heartbeat()
    try:
        ts = datetime.fromisoformat(beat) if beat else None
    except ValueError:
        ts = None
    if ts is None:
        return "down"
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return "ok" if datetime.now(timezone.utc) - ts <= HEARTBEAT_FRESH else "down"


def version_model(v: dict) -> schemas.ApplicationVersion:
    return schemas.ApplicationVersion(
        version=v["version"], trigger=v["trigger"], notes=v.get("notes"),
        master_version=v.get("master_version"), identity_version=v.get("identity_version"),
        created_at=v["created_at"], approved=bool(v["approved"]), lint_failed=v.get("lint_failed") or [],
        critique_unresolved=bool(v["critique_unresolved"]), pdf_size=v["pdf_size"], docx_size=v["docx_size"],
        pdf_sha256=v["pdf_sha256"], page_count=v["page_count"])


def conflict(code: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=409, content={"error": code, "message": _PLAIN.get(code, code), **extra})


@router.post("/jobs/{job_id}/prepare", response_model=schemas.PrepareResponse, status_code=202,
             responses={200: {"model": schemas.PrepareResponse}})
def prepare(
    job_id: str,
    body: schemas.PrepareRequest,
    request: Request,
    db: JobStorage = Depends(get_user_db),
    auth: AuthContext = Depends(write_me),
    _: AuthContext = Depends(tasks_run),
):
    if len(body.directions) > MAX_DIRECTIONS:
        raise HTTPException(status_code=422, detail="Directions are too long")
    job = db.get_job_for_prepare(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if not flag_on(db, "cv_prepare_enabled"):
        return conflict("prepare_disabled")
    master = db.get_master_cv()
    if master is None:
        return conflict("no_master")
    if db.get_cv_identity() is None:
        return conflict("no_identity")

    active = db.get_active_application_run(job_id)
    if active is not None:
        return JSONResponse(status_code=200, content=schemas.PrepareResponse(
            run=run_model(active), already_running=True).model_dump(mode="json"))

    pre = decide_analysis({"job_title": job.get("title"), "job_company": job.get("company"),
                           "contact_profile_flag": None}, "", {})
    try:
        if pre["stop"]:                                   # blank title or company: no task, no LLM call
            run = db.create_application_run(job_id, body.directions, status="needs_you",
                                            gate_fields=pre["fields"], master_version=master["version"])
        else:
            run = db.create_application_run(job_id, body.directions, master_version=master["version"])
            db.enqueue_task("cv_prepare", {"run_id": run["id"]})
    except ApplicationRunActive as exc:                   # lost a race with a second tab
        return JSONResponse(status_code=200, content=schemas.PrepareResponse(
            run=run_model(exc.run), already_running=True).model_dump(mode="json"))
    if (job.get("status") or "new") == "new":
        db.set_status(job_id, "queued")
    log_write(request, auth, resource_id=job_id, status=202)
    return schemas.PrepareResponse(run=run_model(run))


def already_decided(db: JobStorage, job_id: str) -> JSONResponse:
    run = db.get_latest_application_run(job_id)
    return JSONResponse(status_code=409, content={
        "error": "already_decided", "message": "This was already decided, possibly on another device.",
        "run": run_model(run).model_dump(mode="json") if run else None})


def enqueue_for(db: JobStorage, run: dict) -> None:
    """A run that never reached the graph (no step yet) starts fresh; one that did, resumes."""
    db.enqueue_task("cv_prepare" if run.get("step") is None else "cv_resume", {"run_id": run["id"]})


@router.post("/jobs/{job_id}/preparation/decision", response_model=schemas.RunResponse,
             responses={409: {"description": "already_decided"}, 422: {"description": "missing fields"}})
def decision(
    job_id: str,
    body: schemas.PreparationDecision,
    request: Request,
    db: JobStorage = Depends(get_user_db),
    auth: AuthContext = Depends(write_me),
    _: AuthContext = Depends(tasks_run),
):
    run = db.get_latest_application_run(job_id)
    if run is None:
        raise HTTPException(status_code=404, detail="No preparation for this job")
    try:
        if body.kind == "stop":
            run = db.stop_application_run(run["id"], body.gate_seq)
        elif body.kind in ("approve", "revise"):
            if body.gate_seq is None:
                raise HTTPException(status_code=422, detail="gate_seq is required")
            if run["status"] != "awaiting_approval" or run["gate_seq"] != body.gate_seq:
                return already_decided(db, job_id)
            if body.kind == "approve":
                latest = (db.list_application_versions(job_id) or [None])[0]
                if body.version is None:
                    raise HTTPException(status_code=422, detail="version is required")
                if latest is None or body.version != latest["version"]:
                    return JSONResponse(status_code=409, content={
                        "error": "not_latest", "message": "Only the latest version can be approved.",
                        "run": run_model(run).model_dump(mode="json")})
                answer = {"kind": "approve", "version": body.version}
            else:
                notes = (body.notes or "").strip()
                if not notes or len(notes) > MAX_NOTES:
                    return JSONResponse(status_code=422, content={
                        "error": "validation_error", "message": "Say what should change (up to 4000 characters).",
                        "fields": ["notes"]})
                answer = {"kind": "revise", "notes": notes}
            run = db.decide_application_gate(run["id"], body.gate_seq, answer)
            enqueue_for(db, run)
        else:
            if body.gate_seq is None:
                raise HTTPException(status_code=422, detail="gate_seq is required")
            if run["status"] != "needs_you" or run["gate_seq"] != body.gate_seq:
                return already_decided(db, job_id)
            given = {"company": (body.company or "").strip(), "title": (body.title or "").strip(),
                     "contact_profile": body.contact_profile or ""}
            missing = [f for f in run["gate_fields"] if not given.get(f)]
            if missing:
                return JSONResponse(status_code=422, content={
                    "error": "validation_error", "message": "Some details are still missing.", "fields": missing})
            answer = {"kind": "fix"}
            for f in run["gate_fields"]:
                answer["proposed_profile" if f == "contact_profile" else f] = given[f]
            run = db.decide_application_gate(run["id"], body.gate_seq, answer)
            enqueue_for(db, run)
    except (StaleGate, IllegalTransition):
        return already_decided(db, job_id)
    log_write(request, auth, resource_id=job_id, status=200)
    return schemas.RunResponse(run=run_model(run))


@router.post("/jobs/{job_id}/preparation/retry", response_model=schemas.RunResponse,
             responses={409: {"description": "not_failed"}})
def retry(
    job_id: str,
    request: Request,
    db: JobStorage = Depends(get_user_db),
    auth: AuthContext = Depends(write_me),
    _: AuthContext = Depends(tasks_run),
):
    run = db.get_latest_application_run(job_id)
    if run is None:
        raise HTTPException(status_code=404, detail="No preparation for this job")
    if run["status"] != "failed":
        return JSONResponse(status_code=409, content={
            "error": "not_failed", "message": "Only a failed preparation can be retried.",
            "run": run_model(run).model_dump(mode="json")})
    try:
        run = db.transition_application_run(run["id"], "queued")
    except IllegalTransition:
        return already_decided(db, job_id)
    enqueue_for(db, run)
    log_write(request, auth, resource_id=job_id, status=200)
    return schemas.RunResponse(run=run_model(run))


@router.get("/jobs/{job_id}/preparation", response_model=schemas.Preparation)
def preparation(
    job_id: str,
    db: JobStorage = Depends(get_user_db),
    _: AuthContext = Depends(read_me),
) -> schemas.Preparation:
    run = db.get_latest_application_run(job_id)
    versions = db.list_application_versions(job_id)
    approved = next((v["version"] for v in versions if v["approved"]), None)
    return schemas.Preparation(run=run_model(run) if run else None,
                               versions=[version_model(v) for v in versions],
                               approved_version=approved, service=service_state(db))


# ── review: one version, its files and its page images ───────────────────────

def _version_or_404(db: JobStorage, job_id: str, n: int) -> dict:
    v = db.get_application_version(job_id, n)
    if v is None:
        raise HTTPException(status_code=404, detail="Version not found")
    return v


def _stored(v: dict, pattern: str) -> str:
    """The one stored file of a version. Nothing in the path comes from the request."""
    base = os.path.realpath(os.path.join(data_root(), v["rel_dir"]))
    found = glob.glob(os.path.join(glob.escape(base), pattern))
    if len(found) != 1 or not os.path.isfile(found[0]):
        raise HTTPException(status_code=404, detail="File not found")
    return found[0]


@router.get("/jobs/{job_id}/versions/{n}", response_model=schemas.VersionDetail)
def version_detail(
    job_id: str, n: int,
    db: JobStorage = Depends(get_user_db),
    _: AuthContext = Depends(read_me),
) -> schemas.VersionDetail:
    v = _version_or_404(db, job_id, n)
    return schemas.VersionDetail(**version_model(v).model_dump(), summary=v.get("summary") or {})


@router.post("/jobs/{job_id}/versions/{n}/findings/keep", response_model=schemas.VersionDetail)
def keep_finding(
    job_id: str, n: int, body: schemas.KeepFinding,
    request: Request,
    db: JobStorage = Depends(get_user_db),
    auth: AuthContext = Depends(write_me),
) -> schemas.VersionDetail:
    """"Keep it": the owner accepts a finding on this version. It never touches approval."""
    try:
        v = db.acknowledge_version_finding(job_id, n, body.finding_id)
    except (VersionNotFound, FindingNotFound):
        raise HTTPException(status_code=404, detail="Finding not found")
    log_write(request, auth, resource_id=job_id, status=200)
    return schemas.VersionDetail(**version_model(v).model_dump(), summary=v.get("summary") or {})


@router.get("/jobs/{job_id}/versions/{n}/file/{kind}",
            responses={200: {"content": {"application/pdf": {}, "application/vnd.openxmlformats-officedocument.wordprocessingml.document": {}}}})
def version_file(
    job_id: str, n: int, kind: schemas.CvFileKind,
    db: JobStorage = Depends(get_user_db),
    _: AuthContext = Depends(read_me),
) -> Response:
    v = _version_or_404(db, job_id, n)
    path = _stored(v, "*.pdf" if kind.value == "pdf" else "*.docx")
    with open(path, "rb") as f:
        data = f.read()
    media = "application/pdf" if kind.value == "pdf" else \
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(content=data, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{os.path.basename(path)}"',
        "Cache-Control": "private, no-store",
        "ETag": f'"{v["pdf_sha256"] if kind.value == "pdf" else v["docx_sha256"]}"'})


@router.get("/jobs/{job_id}/versions/{n}/pages/{p}", responses={200: {"content": {"image/png": {}}}})
def version_page(
    job_id: str, n: int, p: int,
    db: JobStorage = Depends(get_user_db),
    _: AuthContext = Depends(read_me),
) -> Response:
    v = _version_or_404(db, job_id, n)
    if p < 1 or p > v["page_count"]:
        raise HTTPException(status_code=404, detail="Page not found")
    base = os.path.realpath(os.path.join(data_root(), v["rel_dir"], "pages"))
    path = os.path.join(base, f"p-{p}.png")
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Page not found")
    with open(path, "rb") as f:
        return Response(content=f.read(), media_type="image/png", headers={"Cache-Control": "private, no-store"})
