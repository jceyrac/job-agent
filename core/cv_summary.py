"""core/cv_summary.py — the "What changed" summary of a version (spec 054, T044).

Pure: no I/O, no logging. Built from ``review.json`` (which carries no identity, contact block or
photo) and the pinned master CV content. The result is user-space document data: stored on the
version row and served to the owner, never logged.
"""
from __future__ import annotations
from core.cv_findings import build_findings


def _norm(s) -> str:
    return " ".join(str(s or "").split())


def build_summary(review: dict, master_version: int | None, master: dict | None = None) -> dict:
    review = review or {}
    master = master or {}
    cv = review.get("cv") or {}
    fit = review.get("fit_analysis") or {}

    cv_roles = {_norm(r.get("title")): r for r in cv.get("roles") or []}
    cv_comp = {_norm(c[0]) for c in cv.get("competencies") or [] if c}
    cv_edu = {_norm(e[0]) for e in cv.get("education") or [] if e}

    roles = []
    for r in master.get("roles") or []:
        shown = cv_roles.get(_norm(r.get("title")))
        total = len(r.get("bullets") or [])
        kept_texts = {_norm(b) for b in (shown or {}).get("bullets") or []}
        kept = sum(1 for b in r.get("bullets") or [] if _norm(b.get("text")) in kept_texts)
        roles.append({"title": r.get("title"), "kept": shown is not None,
                      "bullets_kept": kept, "bullets_total": total})
    optional_added = [r.get("title") for r in master.get("optional_roles") or []
                      if _norm(r.get("title")) in cv_roles]
    optional_added += [e.get("label") for e in master.get("optional_education") or []
                       if _norm(e.get("label")) in cv_edu]

    education = [{"title": e.get("label"), "kept": _norm(e.get("label")) in cv_edu}
                 for e in (master.get("education") or [])]
    gaps = list(fit.get("gaps") or review.get("uncovered_gaps") or [])
    return {
        "master_version": master_version,
        "roles": roles,
        "competencies": [{"label": c.get("label"), "kept": _norm(c.get("label")) in cv_comp}
                         for c in master.get("competencies") or []],
        "education": education,
        "optional_added": optional_added,
        "written": {"title": cv.get("title"), "profile": cv.get("profile")},
        "contact_profile": review.get("contact_profile"),
        "not_claimed": gaps,
        "fit": {"recap": fit.get("fit_recap"), "angle": fit.get("angle"), "gaps": gaps},
        "revision_diff": list(review.get("revision_diff") or []),
        "notes": _notes(review),
        "findings": build_findings(review),
        "acknowledged": [],
    }


_STATUS = {"applied": "applied", "open": "not_applied", "unverified": "not_checked"}


def _notes(review: dict) -> list:
    """Every checklist note, the owner's and the reviewer's, with a plain status (CTO R6: none silent)."""
    out = []
    for it in review.get("notes_checklist") or []:
        res = it.get("result") or {}
        status = res.get("status") or _STATUS.get(it.get("status"), "not_checked")
        row = {"text": it.get("text"), "by": "you" if it.get("source") == "reject" else "reviewer",
               "status": status, "reason": res.get("reason") or ""}
        if res.get("candidates"):
            row["candidates"] = list(res["candidates"])
        out.append(row)
    return out
