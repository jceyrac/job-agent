"""api/routers/preparation.py — in-app CV preparation (spec 054, contracts/prepare-api.md).

Handlers only enqueue a ``cv_prepare`` task and read run state: no LLM call and no long work here
(the cv-runner container does that). The user comes from the token (``get_user_db``). Error bodies
use the standard envelope and never echo directions or document text.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from core.cv_agent.app_gate import decide_analysis
from core.storage import ApplicationRunActive, JobStorage

from api import schemas
from api.deps import AuthContext, get_user_db, require_scope
from api.write_log import log_write

router = APIRouter()

read_me = require_scope("read:me")
write_me = require_scope("write:me")
tasks_run = require_scope("tasks:run")

MAX_DIRECTIONS = 2000
HEARTBEAT_FRESH = timedelta(seconds=60)

_PLAIN = {
    "prepare_disabled": "CV preparation in the app is not switched on yet.",
    "no_master": "Import or fix your master CV first.",
    "no_identity": "Import your CV identity first.",
}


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
    return schemas.PreparationBadge(status=run["status"], step=run.get("step"),
                                    needs_you=run["status"] in ("needs_you", "awaiting_approval"))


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
