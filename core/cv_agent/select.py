"""select.py — deterministic CV selection + assembly (spec 036b, US9).

The LLM never writes a factual section: roles, bullets, competencies, education,
languages and interests are selected **verbatim** from the master and assembled
here. The LLM writes only the CV ``title`` and ``profile`` (in ``nodes.tailor_cv``).
This makes an invented claim structurally impossible (Constitution IV) instead of
merely detectable after the fact (defect 20).
"""

import json
import re

from core.cv_agent.notes import removed_phrase
from core.cv_agent.overrides import apply_overrides
from core.cv_agent.stem import stem, tokenize

# Bullet caps per role position (Q15): current role 5, next two 4, older 2.
_BULLET_CAPS = (5, 4, 4, 2)

_ADD_RE = re.compile(r'^\s*add\s+["“”«»](.+?)["“”«»]\s*$', re.IGNORECASE)


def _keyword_stems(requirements: dict) -> set:
    terms = (requirements.get("ats_keywords") or []) + \
            (requirements.get("critical_requirements") or [])
    return {stem(w) for term in terms for w in tokenize(term)}


def _score(text: str, kw_stems: set) -> int:
    return len({stem(w) for w in tokenize(text)} & kw_stems)


def _cap_for(index: int) -> int:
    return _BULLET_CAPS[index] if index < len(_BULLET_CAPS) else _BULLET_CAPS[-1]


def select_cv(master: dict, requirements: dict, note_items: list | None = None, overrides: dict | None = None):
    """Deterministic selection + assembly → ``(cv_content, selection)``.

    ``cv_content`` holds the factual sections verbatim (roles with capped bullets,
    competencies, education, languages, interests). ``selection`` is the review
    metadata (per role: included/excluded bullets + scores, and competency scores).
    ``note_items`` apply remove/add overrides (US9-6).
    """
    kw_stems = _keyword_stems(requirements or {})
    opt_bullets = master.get("optional_bullets") or {}

    roles = []
    selection_roles = []
    for idx, role in enumerate(master.get("roles") or []):
        cap = _cap_for(idx)
        bullets = list(role.get("bullets") or [])
        opt = list(opt_bullets.get(role.get("title")) or [])
        pooled = [(b, _score(b, kw_stems)) for b in bullets] + \
                 [(b, _score(b, kw_stems)) for b in opt]
        pooled.sort(key=lambda p: -p[1])  # stable — ties keep master order
        included = [b for b, _ in pooled[:cap]]
        roles.append({"title": role.get("title"), "dates": role.get("dates"),
                      "sub": role.get("sub"), "bullets": included})
        selection_roles.append({
            "title": role.get("title"),
            "included": included,
            "excluded": [b for b in bullets if b not in included],
            "scores": {b: _score(b, kw_stems) for b in bullets + opt},
        })

    # optional_roles: include verbatim only when it scores (Q14 — no LLM selection).
    for r in (master.get("optional_roles") or []):
        if _score(json.dumps(r, ensure_ascii=False), kw_stems) > 0:
            roles.append({"title": r.get("title"), "dates": r.get("dates"),
                          "sub": r.get("sub"), "bullets": list(r.get("bullets") or [])})

    # "Present" roles must be first (current_role_first invariant) — a selected
    # optional role ending "Present" (e.g. a personal project) sorts to the front.
    roles.sort(key=lambda r: 0 if "present" in (r.get("dates") or "").lower() else 1)

    # competencies: select min(6, n) groups by score (Q15: 4–6).
    comps = list(master.get("competencies") or [])
    scored = [(c, _score(f"{c[0]} {c[1]}", kw_stems)) for c in comps]
    scored.sort(key=lambda p: -p[1])
    competencies = [c for c, _ in scored[:6]]

    education = [list(e) for e in (master.get("education") or [])]
    for e in (master.get("optional_education") or []):
        if _score(" ".join(str(x) for x in e), kw_stems) > 0:
            education.append(list(e))

    cv_content = {
        "competencies": competencies,
        "roles": roles,
        "education": education,
        "languages": list(master.get("languages") or []),
        "interests": list(master.get("interests") or []),
    }
    selection = {
        "roles": selection_roles,
        "competencies": [{"label": c[0], "score": _score(f"{c[0]} {c[1]}", kw_stems)}
                         for c in comps],
    }

    if note_items:
        cv_content = _apply_note_overrides(cv_content, master, note_items)
    if overrides:  # spec 054: explicit owner overrides, master items only; absent = unchanged output
        cv_content = apply_overrides(cv_content, master, overrides)

    return cv_content, selection


def _apply_note_overrides(cv_content: dict, master: dict, note_items: list) -> dict:
    """US9-6: ``remove "X"`` deselects items containing X; ``add "X"`` selects a
    master/optional item containing X. Notes on title/profile are handled by the
    US1 title/profile revision path, not here."""
    for item in note_items or []:
        text = item.get("text", "")
        x = removed_phrase(text)
        if x:
            x = x.lower()
            for role in cv_content["roles"]:
                role["bullets"] = [b for b in role["bullets"] if x not in b.lower()]
            cv_content["competencies"] = [
                c for c in cv_content["competencies"] if x not in f"{c[0]} {c[1]}".lower()
            ]
            continue
        m = _ADD_RE.match(text)
        if m:
            _add_item_containing(cv_content, master, m.group(1))
    return cv_content


def _add_item_containing(cv_content: dict, master: dict, needle: str) -> None:
    """Best-effort: add the first master/optional bullet or competency whose text
    contains ``needle`` (case-insensitive). No-op when nothing matches (the note
    stays ``unverified``)."""
    needle = needle.lower()

    for role in (master.get("roles") or []):
        for b in (role.get("bullets") or []):
            if needle in b.lower():
                for cv_role in cv_content["roles"]:
                    if cv_role.get("title") == role.get("title") and b not in cv_role["bullets"]:
                        cv_role["bullets"].append(b)
                        return

    opt = master.get("optional_bullets") or {}
    for role_title, bullets in opt.items():
        for b in bullets:
            if needle in b.lower():
                for cv_role in cv_content["roles"]:
                    if cv_role.get("title") == role_title and b not in cv_role["bullets"]:
                        cv_role["bullets"].append(b)
                        return

    for c in (master.get("competencies") or []):
        if needle in f"{c[0]} {c[1]}".lower() and list(c) not in cv_content["competencies"]:
            cv_content["competencies"].append(list(c))
            return
