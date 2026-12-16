"""core/cv_findings.py — one card per lint/fact finding (spec 054 addition).

Pure and deterministic: no I/O, no logging. From a ``review.json`` (the lint results with their detail
strings, the rendered CV, the critique flag) it builds findings the owner can act on: the exact term or
rule, the field it sits in, a short context with the term's position (so the screen can highlight it),
a prefilled revision note for "Remove it", and a hint for "Keep it". Text comes from the CV itself and
is shown only to its owner; nothing here is logged.
"""
from __future__ import annotations

import re

_TITLE = {
    "unsupported_terms": "A term is not backed by your master CV",
    "facts_numbers": "A number does not match your master CV",
    "em_dash": "A long dash slipped in",
    "spaced_dash": "A spaced dash was used",
    "banned_phrases": "A phrase to avoid is used",
    "pages": "The CV is longer than two pages",
    "roles_match_master": "A role differs from your master CV",
    "current_role_first": "The current role is not first",
    "contact_consistency": "The contact details do not match",
    "in_progress_courses": "A course in progress is not marked",
    "interests_present": "The interests line is missing",
    "verbatim_from_master": "A line differs from your master CV",
}
_TERM_CHECKS = {"unsupported_terms", "facts_numbers", "banned_phrases", "em_dash", "spaced_dash"}
_COMMA_DETAIL = {"unsupported_terms", "facts_numbers", "contact_consistency"}
_MISSING_FACT_HINT = "If it is true, add it to your master CV so the agent can use it next time."
_CONTEXT = 70


def _fields(cv: dict):
    """``(field, text)`` pairs in the order they are searched."""
    yield "title", str(cv.get("title") or "")
    yield "profile", str(cv.get("profile") or "")
    for c in cv.get("competencies") or []:
        yield "competency", " ".join(str(x) for x in c)
    for r in cv.get("roles") or []:
        for b in r.get("bullets") or []:
            yield "bullet", str(b)


def _find(text: str, term: str):
    low, t = text.lower(), term.lower()
    i = low.find(t)
    if i >= 0:
        return i, i + len(t)
    if len(t) >= 5:  # a stemmed keyword ("payment") also matches its inflection ("payments")
        m = re.search(r"\b" + re.escape(t[: max(4, len(t) - 2)]) + r"\w*", text, re.I)
        if m:
            return m.start(), m.end()
    return None


def _locate(cv: dict, term: str):
    """``(field, matched, context, start, end)`` for the first field holding ``term``, else ``None``."""
    for field, text in _fields(cv):
        hit = _find(text, term) if text else None
        if hit:
            s, e = hit
            lo = max(0, s - _CONTEXT)
            hi = min(len(text), e + _CONTEXT)
            ctx = ("…" if lo else "") + text[lo:hi] + ("…" if hi < len(text) else "")
            off = len("…") if lo else 0
            return field, text[s:e], ctx, s - lo + off, e - lo + off
    return None


def _remove_note(field, term, matched):
    if field in ("title", "profile"):
        return f'Rewrite the {field} without "{term}"'
    if field in ("competency", "bullet"):
        return f'Remove "{matched}"'
    return None


def _terms(check: str, detail: str) -> list[str]:
    parts = re.split(r",\s*" if check in _COMMA_DETAIL else r";\s*", detail or "")
    return [p.strip() for p in parts if p.strip()]


def build_findings(review: dict) -> list[dict]:
    cv = (review or {}).get("cv") or {}
    out: list[dict] = []
    for r in (review or {}).get("lint") or []:
        check = r.get("id")
        if r.get("status") != "fail" or check == "notes_applied" or check not in _TITLE:
            continue
        if check == "pages":
            out.append({"id": "pages", "check": check, "title": _TITLE[check], "term": r.get("detail") or None,
                        "field": None, "context": None, "start": None, "end": None,
                        "remove_note": "Shorten the profile to 3 lines", "hint": None})
            continue
        if check in _TERM_CHECKS:
            for snippet in _terms(check, r.get("detail")) or [""]:
                dash = check in ("em_dash", "spaced_dash")
                term = {"em_dash": "\u2014", "spaced_dash": "-"}.get(check, snippet)
                # a dash offender is a snippet of the field text; a term is looked up as itself
                loc = (_locate(cv, snippet[:30]) if dash and snippet else None) or (_locate(cv, term) if term else None)
                field, matched, ctx, s0, e0 = loc if loc else (None, term, None, None, None)
                if field is None and check != "unsupported_terms":
                    field = "profile"            # LLM-written text lives in the profile and title
                key = term if not dash else (snippet[:40] or check)
                out.append({"id": f"{check}:{key}", "check": check, "title": _TITLE[check], "term": term,
                            "field": field, "context": ctx, "start": s0, "end": e0,
                            "remove_note": _remove_note(field, term, matched),
                            "hint": _MISSING_FACT_HINT if check in ("unsupported_terms", "facts_numbers") else None})
            continue
        out.append({"id": check, "check": check, "title": _TITLE[check], "term": (r.get("detail") or None),
                    "field": None, "context": None, "start": None, "end": None, "remove_note": None, "hint": None})
    if (review or {}).get("critique_unresolved"):
        out.append({"id": "critique", "check": "critique", "title": "The agent's own review still has doubts",
                    "term": None, "field": None, "context": None, "start": None, "end": None,
                    "remove_note": None, "hint": None})
    return out
