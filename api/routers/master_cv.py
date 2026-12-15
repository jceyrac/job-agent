"""api/routers/master_cv.py — the user's master CV (spec 052).

Reads need `read:me`. The user comes from the token (`get_user_db`), never a
parameter. Master content is personal data: nothing here logs or echoes it.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from core.master_cv import MasterCVConflict, MasterCVInvalid, MasterCVMissing
from core.storage import JobStorage

from api.deps import AuthContext, get_user_db, require_scope
from api import schemas
from api.write_log import log_write

router = APIRouter()

read_me = require_scope("read:me")
write_me = require_scope("write:me")


def _version(row: dict) -> schemas.MasterCVVersion:
    return schemas.MasterCVVersion(
        version=row["version"], created_at=row["created_at"], author=row["author"],
        summary=row["summary"], export_sha256=row["export_sha256"], content=row["content"],
    )


@router.get("/master-cv", response_model=schemas.MasterCVVersion)
def get_master_cv(
    db: JobStorage = Depends(get_user_db),
    _: AuthContext = Depends(read_me),
) -> schemas.MasterCVVersion:
    row = db.get_master_cv()
    if row is None:
        raise HTTPException(status_code=404, detail="No master CV")
    return _version(row)


@router.get("/master-cv/versions", response_model=schemas.MasterCVVersionList)
def list_master_cv_versions(
    db: JobStorage = Depends(get_user_db),
    _: AuthContext = Depends(read_me),
) -> schemas.MasterCVVersionList:
    rows = db.list_master_cv_versions()
    items = [schemas.MasterCVVersionItem(
        version=r["version"], created_at=r["created_at"], author=r["author"],
        summary=r["summary"], size_bytes=r["size_bytes"]) for r in rows]
    return schemas.MasterCVVersionList(items=items, total=len(items))


@router.get("/master-cv/versions/{version}", response_model=schemas.MasterCVVersion)
def get_master_cv_version(
    version: int,
    db: JobStorage = Depends(get_user_db),
    _: AuthContext = Depends(read_me),
) -> schemas.MasterCVVersion:
    row = db.get_master_cv(version)
    if row is None:
        raise HTTPException(status_code=404, detail="Master CV version not found")
    return _version(row)


@router.put("/master-cv", response_model=schemas.MasterCVVersion)
def put_master_cv(
    body: schemas.MasterCVUpdate,
    request: Request,
    db: JobStorage = Depends(get_user_db),
    auth: AuthContext = Depends(write_me),
):
    """Save a whole document. Order of checks (S4): identical content is a no-op,
    then a stale `based_on` is 409, then validation is 422, then a new version.
    Nothing here logs or echoes the submitted text."""
    try:
        row, _created = db.save_master_cv(body.based_on, body.content, "app")
    except MasterCVConflict as e:
        return JSONResponse(status_code=409, content={
            "error": "conflict", "message": "master changed elsewhere",
            "current_version": e.current_version})
    except MasterCVInvalid as e:
        return JSONResponse(status_code=422, content={
            "error": "validation_error", "message": "invalid master CV",
            "errors": [{"path": x["path"], "message": x["message"]} for x in e.errors]})
    except MasterCVMissing:
        raise HTTPException(status_code=404, detail="No master CV")
    log_write(request, auth, resource_id=row["version"], status=200)
    return _version(row)
