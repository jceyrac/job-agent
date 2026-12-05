"""api/static.py — serve the built web front at `/` (spec 046, FR-001/FR-013).

The front is a static SPA (React + Vite) copied into the image at
``/app/web/dist``. It is served on the same edge listener as the API, at the root
path ``/`` (the API lives under ``/v1``; ``tailscale serve`` exposes both on one
8443 origin with the API under ``/api``), so the browser needs no CORS and no
second origin.

FR-013: ``web_front_enabled`` is read at request time — flipping it off in the DB
makes ``/`` serve nothing, while ``/api``, ``/docs`` and Streamlit are unaffected.

Note: the SPA is served by a plain route, **not** ``app.mount``. The app runs with
``root_path="/api"`` (Tailscale strips ``/api`` before the API), which shifts a
``Mount`` to ``/api/assets``; a route is matched against the real path, so ``/``
and ``/assets/…`` resolve correctly.
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, Response

from core.storage import JobStorage
from api.deps import get_db

# Path prefixes the SPA fallback must never shadow with ``index.html``.
_RESERVED_PREFIXES = ("v1/", "docs", "openapi.json", "health")

_TRUTHY = {"1", "true", "on", "yes"}


def web_front_enabled(db: JobStorage) -> bool:
    """True when the platform ``web_front_enabled`` config key is truthy."""
    return (db.get_config("web_front_enabled") or "").strip().lower() in _TRUTHY


def install(app: FastAPI) -> None:
    """Mount the built front + SPA fallback. No-op if the bundle is absent."""
    dist = Path(os.environ.get("WEB_DIST", "/app/web/dist")).resolve()
    if not (dist / "index.html").is_file():
        return

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str, db: JobStorage = Depends(get_db)) -> Response:
        if not web_front_enabled(db):
            raise HTTPException(status_code=404, detail="web front disabled")
        # A reserved path that fell through (e.g. /v1/unknown) stays a JSON 404.
        if path.startswith(_RESERVED_PREFIXES):
            raise HTTPException(status_code=404, detail="Not found")
        if path:
            candidate = (dist / path).resolve()
            # Serve a real asset (js/css/icon) verbatim; refuse to escape `dist`.
            if candidate.is_relative_to(dist) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(dist / "index.html")
