"""core/cv_agent/app_gate.py — gate 1 answered automatically from the app (spec 054, T023).

Pure: no I/O, no LLM, no logging. ``decide_analysis`` looks at the ``analysis_gate`` payload and
either answers it (``proceed``) or says the owner must supply fields (a stop). A stop is NEVER an
``abort``: ``abort`` routes to ``mark_skipped``, which archives the job (the CLI's meaning); in the
app a stop leaves the job in To prepare and waits for the owner. A missing score is not a stop.

The CLI builds its own decision dicts through ``proceed_decision`` too, so the keys
``analysis_gate`` reads (decision, user_directives, title_override, proposed_profile, company,
title) cannot drift between the two paths.
"""
from __future__ import annotations

_PROFILES = ("swiss", "french")


def _blank(v) -> bool:
    return not (v or "").strip()


def proceed_decision(directives: str = "", *, title: str = "", company: str = "",
                     proposed_profile: str = "", title_override: str = "",
                     always_title_override: bool = False) -> dict:
    """The resume value for ``analysis_gate``: keys only when there is something to say."""
    out = {"decision": "proceed", "user_directives": directives or ""}
    if title_override or always_title_override:
        out["title_override"] = title_override or ""
    if title and title.strip():
        out["title"] = title.strip()
    if company and company.strip():
        out["company"] = company.strip()
    if proposed_profile in _PROFILES:
        out["proposed_profile"] = proposed_profile
    return out


def decide_analysis(payload: dict, directions: str | None = "", fixes: dict | None = None) -> dict:
    """Answer gate 1 or ask for the missing fields.

    Returns ``{"stop": False, "decision": {...}}`` or ``{"stop": True, "fields": [...]}`` with the
    field names in the fixed order ``title``, ``company``, ``contact_profile`` (names only, never
    values). ``fixes`` carries the owner's answers (``title``, ``company``, ``proposed_profile``).
    """
    fixes = fixes or {}
    fix_title = (fixes.get("title") or "").strip()
    fix_company = (fixes.get("company") or "").strip()
    fix_profile = fixes.get("proposed_profile")
    fix_profile = fix_profile if fix_profile in _PROFILES else ""

    fields = []
    if _blank(payload.get("job_title")) and not fix_title:
        fields.append("title")
    if _blank(payload.get("job_company")) and not fix_company:
        fields.append("company")
    if payload.get("contact_profile_flag") and not fix_profile:
        fields.append("contact_profile")
    if fields:
        return {"stop": True, "fields": fields}
    return {"stop": False, "decision": proceed_decision(
        directions or "", title=fix_title, company=fix_company, proposed_profile=fix_profile,
        always_title_override=True)}
