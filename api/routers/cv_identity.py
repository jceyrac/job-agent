"""api/routers/cv_identity.py — the CV owner's identity (spec 054), read-only.

Contact details and the photo are personal data in the database (user space). The
CV agent reads them at render time (scope `read:me`); the only writer is
`scripts/cv_identity.py`, run by the owner. The user comes from the token
(`get_user_db`), never a parameter. Nothing here logs or echoes a value.
"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from core.storage import JobStorage

from api.deps import AuthContext, get_user_db, require_scope
from api import schemas

router = APIRouter()

read_me = require_scope("read:me")


@router.get("/cv-identity", response_model=schemas.CVIdentity)
def get_cv_identity(
    db: JobStorage = Depends(get_user_db),
    _: AuthContext = Depends(read_me),
) -> schemas.CVIdentity:
    row = db.get_cv_identity()
    if row is None:
        raise HTTPException(status_code=404, detail="No CV identity")
    return schemas.CVIdentity(version=row["version"], content=row["content"],
                              content_sha256=row["content_sha256"], photo_sha256=row["photo_sha256"])


@router.get("/cv-identity/photo", responses={200: {"content": {"image/png": {}}}})
def get_cv_identity_photo(
    db: JobStorage = Depends(get_user_db),
    _: AuthContext = Depends(read_me),
) -> Response:
    photo = db.get_cv_identity_photo()
    if photo is None:
        raise HTTPException(status_code=404, detail="No CV identity photo")
    return Response(content=photo, media_type="image/png",
                    headers={"Cache-Control": "private, no-store"})
