"""review.py — write the compact review bundle (spec 036, US4).

At **every** stop at ``approval_gate`` the agent writes ``review.json`` to
``output_paths.local_dir``, so a reviewer (human, or a later ``--resume``) has
everything needed to approve/reject without re-reading logs. Target ≤ 20 KB.

This module imports no ``llm`` and no network — it is a deterministic dump of the
in-memory state plus the rendered data file (Constitution §IV).
"""

import json
import os


def diff_cv(old: dict, new: dict) -> list[dict]:
    """Recursive path diff of two CV-shaped dicts → ``[{path, before, after}]``.

    Dict keys become ``.key``; list indices become ``[i]``, so a changed bullet is
    reported as e.g. ``roles[3].bullets[0]`` (spec 036b, US1).
    """
    diffs: list[dict] = []

    def walk(a, b, path: str) -> None:
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                p = f"{path}.{k}" if path else str(k)
                if k not in a:
                    diffs.append({"path": p, "before": None, "after": b[k]})
                elif k not in b:
                    diffs.append({"path": p, "before": a[k], "after": None})
                else:
                    walk(a[k], b[k], p)
        elif isinstance(a, list) and isinstance(b, list):
            for i in range(max(len(a), len(b))):
                p = f"{path}[{i}]"
                if i >= len(a):
                    diffs.append({"path": p, "before": None, "after": b[i]})
                elif i >= len(b):
                    diffs.append({"path": p, "before": a[i], "after": None})
                else:
                    walk(a[i], b[i], p)
        elif a != b:
            diffs.append({"path": path, "before": a, "after": b})

    walk(old, new, "")
    return diffs


def write_review(state: dict) -> str:
    """Build + write ``review.json`` to ``output_paths.local_dir``; return its path.

    The bundle is shaped per ``data-model.md`` §4: ``job`` narrowed to its
    id/title/company/url/entry_kind; ``requirements`` and ``fit_analysis`` narrowed
    to the spec-listed fields; ``cv`` read from the **rendered** ``output_paths.json``
    minus ``photo``/``interests`` (so the reviewer sees exactly what was produced,
    not ``cv_content``); plus critique/lint/lint_ok/revision_count/refine_notes/
    output_paths/thread_id. Returns ``""`` when there is no local dir to write to.
    """
    output_paths = state.get("output_paths") or {}
    local_dir = output_paths.get("local_dir")
    if not local_dir:
        return ""
    json_path = output_paths.get("json")

    cv = {}
    if json_path and os.path.isfile(json_path):
        try:
            with open(json_path, encoding="utf-8") as f:
                cv = json.load(f)
        except Exception:
            cv = {}
    # the owner's identity, contact block and photo path are personal data (spec 054): never in the bundle
    cv = {k: v for k, v in cv.items() if k not in ("photo", "interests", "identity", "contact_block")}

    job = state.get("job") or {}
    requirements = state.get("requirements") or {}
    fit_analysis = state.get("fit_analysis") or {}

    bundle = {
        "job": {
            "id": state.get("job_id"),
            "title": job.get("title"),
            "company": job.get("company"),
            "url": job.get("url"),
            "entry_kind": state.get("entry_kind"),
        },
        "requirements": {
            "critical_requirements": requirements.get("critical_requirements", []),
            "ats_keywords": requirements.get("ats_keywords", []),
        },
        "fit_analysis": {
            "fit_recap": fit_analysis.get("fit_recap", ""),
            "angle": fit_analysis.get("angle", ""),
            "gaps": fit_analysis.get("gaps", []),
        },
        "contact_profile": state.get("proposed_profile"),
        "contact_profile_source": state.get("contact_profile_source"),
        "contact_profile_flag": state.get("contact_profile_flag"),
        "cv": cv,
        "critique": state.get("critique") or {},
        "lint": state.get("lint") or [],
        "lint_ok": bool(state.get("lint_ok")),
        "revision_count": state.get("revision_count", 0),
        "refine_notes": state.get("refine_notes") or [],
        "revision_diff": state.get("revision_diff") or [],
        "notes_checklist": state.get("note_items") or [],
        "uncovered_gaps": fit_analysis.get("gaps", []),
        "failed_lint": [r["id"] for r in (state.get("lint") or []) if r.get("status") == "fail"],
        "critique_unresolved": bool(state.get("needs_revision")),
        "selection": state.get("selection") or {},
        "output_paths": output_paths,
        "thread_id": state.get("thread_id"),
    }

    path = os.path.join(local_dir, "review.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(bundle, f, ensure_ascii=False, indent=2)
    return path
