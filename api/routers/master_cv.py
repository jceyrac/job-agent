"""api/routers/master_cv.py — the user's master CV (spec 052).

Reads need `read:me`. The user comes from the token (`get_user_db`), never a
parameter. Master content is personal data: nothing here logs or echoes it.
"""
from fastapi import APIRouter, Depends, HTTPException

from core.storage import JobStorage

from api.deps import AuthContext, get_user_db, require_scope
from api import schemas

router = APIRouter()

read_me = require_scope("read:me")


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
