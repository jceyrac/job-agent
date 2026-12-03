"""lint.py — deterministic, zero-LLM lint of the rendered CV (spec 036, US3).

Pure Python: no LLM, no network, no subprocess except reading the PDF page
count with ``pypdf``. Each check is a pure function returning
``{"id", "status", "detail"}``; :func:`run_lint` applies all nine and returns
``(results, all_pass)``. :func:`retryable_failures` selects the checks that
route back to ``tailor_cv`` (US5).

The lint reads the **rendered** ``cv_data_<slug>.json`` (exactly what the
reviewer sees) plus the master (the factual source of truth). Personal
allowlists are passed in — never imported from the repo (clarify Q2).
"""

import json
import re

from pypdf import PdfReader

from core.cv_agent.lint_config import (
    BANNED_PHRASES,
    CH_LOCATIONS,
    FR_LOCATIONS,
    IN_PROGRESS_COURSES,
    RETRYABLE_LINT_IDS,
    STEM_STOP_WORDS,
)

EM_DASH = "—"  # U+2014 — banned in checked fields (en-dash – is allowed)

# A digit run with optional thousands/decimal separators ("30", "1,000", "3.5").
_NUM_RE = re.compile(r"\d[\d,.]*")

# A residence/base claim ("based in X", "located in X", "currently in X", …) —
# the only context in which a location token contradicts the contact profile
# (spec 038, US2). Future intent ("relocating to X") and bare country tokens
# ("France's market-leading bank") are deliberately NOT matched.
_BASE_CLAIM_RE = re.compile(
    r"\b(?:based|residing|resident|located|living|currently|situated|positioned)"
    r"\s+(?:in|at|of)\s+([^,.;|\n]+)",
    re.IGNORECASE,
)


def _result(check_id: str, ok: bool, detail: str = "") -> dict:
    return {"id": check_id, "status": "pass" if ok else "fail", "detail": detail or ""}


# ── text collectors ─────────────────────────────────────────────────────────

def _iter_text(data: dict):
    """Yield (field, text) for every checked text field: title, profile,
    competencies, role title/dates/sub/bullets, education. Excludes the fixed
    ``_note``/``photo``/``filename`` and derived ``contact`` (never linted)."""
    if data.get("title"):
        yield ("title", data["title"])
    if data.get("profile"):
        yield ("profile", data["profile"])
    for label, text in data.get("competencies") or []:
        if label:
            yield ("competencies", str(label))
        if text:
            yield ("competencies", str(text))
    for role in data.get("roles") or []:
        for key in ("title", "dates", "sub"):
            if role.get(key):
                yield (f"role.{key}", str(role[key]))
        for bullet in role.get("bullets") or []:
            if bullet:
                yield ("role.bullet", str(bullet))
    for label, text in data.get("education") or []:
        if label:
            yield ("education", str(label))
        if text:
            yield ("education", str(text))


def _iter_fact_text(data: dict):
    """Yield the factual-figure fields for ``facts_numbers``: profile,
    competencies and role bullets (never titles/subs/education/dates)."""
    if data.get("profile"):
        yield data["profile"]
    for _label, text in data.get("competencies") or []:
        if text:
            yield str(text)
    for role in data.get("roles") or []:
        for bullet in role.get("bullets") or []:
            if bullet:
                yield str(bullet)


# ── the nine checks ─────────────────────────────────────────────────────────

def _check_pages(pdf_path: str) -> dict:
    """PDF has ≤ 2 pages (page count read with pypdf)."""
    try:
        n = len(PdfReader(pdf_path).pages)
    except Exception as exc:  # unreadable PDF → fail loudly, don't pass silently
        return _result("pages", False, f"cannot read PDF: {exc}")
    return _result("pages", n <= 2, f"{n} pages")


def _check_em_dash(data: dict) -> dict:
    """No U+2014 em-dash in any checked text field (en-dash in dates is fine)."""
    offenders = [text.strip()[:60] for _field, text in _iter_text(data) if EM_DASH in text]
    return _result("em_dash", not offenders, "; ".join(offenders))


def _number_allowed(token: str, master_text: str, allowed_numbers: set) -> bool:
    """A numeric token passes if it appears in the master or the allowlist,
    tolerating thousands/decimal separator variation (1,000 vs 1000)."""
    if token in allowed_numbers or token in master_text:
        return True
    return any(
        variant in master_text or variant in allowed_numbers
        for variant in (token.replace(",", ""), token.replace(".", ""))
    )


def _check_facts_numbers(data: dict, master_text: str, allowlist: dict) -> dict:
    """Every numeric token in profile/competencies/bullets appears in the
    master or the personal allowlist (catches LLM-invented figures)."""
    allowed_numbers = set(allowlist.get("numbers") or [])
    offenders = [
        token
        for text in _iter_fact_text(data)
        for token in _NUM_RE.findall(text)
        if not _number_allowed(token, master_text, allowed_numbers)
    ]
    return _result("facts_numbers", not offenders, ", ".join(offenders))


def _check_roles_match_master(data: dict, master_roles: list, allowlist: dict) -> dict:
    """Each role's ``dates`` + ``sub`` (employer + location) must match a master
    role exactly; an allowlisted extra role (by title) is permitted (US3)."""
    extra_roles = set(allowlist.get("extra_roles") or [])
    master_pairs = {(r.get("dates"), r.get("sub")) for r in master_roles}
    offenders = []
    for role in data.get("roles") or []:
        if (role.get("title") or "") in extra_roles:
            continue
        pair = (role.get("dates"), role.get("sub"))
        if pair not in master_pairs:
            offenders.append(f"{role.get('title')} ({role.get('dates')} · {role.get('sub')})")
    return _result("roles_match_master", not offenders, "; ".join(offenders))


def _check_current_role_first(data: dict) -> dict:
    """A role whose dates end in 'Present' must be the first role."""
    for i, role in enumerate(data.get("roles") or []):
        if "present" in (role.get("dates") or "").lower() and i != 0:
            return _result(
                "current_role_first", False,
                f"{role.get('title')} ({role.get('dates')}) is not first",
            )
    return _result("current_role_first", True)


def _check_contact_consistency(data: dict) -> dict:
    """Profile/relocation must not *claim a base* contradicting the contact
    profile (e.g. 'Based in Lausanne' with contact 'FR'). A bare country token
    describing a past product/employer ("France's market-leading bank") is not a
    residence claim and must not fire (spec 038, US2)."""
    contact = (data.get("contact") or "CH").upper()
    blob = " ".join(
        filter(None, [data.get("profile") or "", data.get("relocation") or ""])
    ).lower()
    if contact not in ("CH", "FR"):
        return _result("contact_consistency", True)
    bad = CH_LOCATIONS if contact == "FR" else FR_LOCATIONS
    claims = [m.group(1).strip() for m in _BASE_CLAIM_RE.finditer(blob)]
    offenders = [loc for loc in bad if any(loc in claim for claim in claims)]
    return _result("contact_consistency", not offenders, ", ".join(offenders))


def _check_in_progress_courses(data: dict) -> dict:
    """Any allowlisted in-progress course must be labelled 'in progress'."""
    offenders = []
    for label, text in data.get("education") or []:
        blob = f"{label} {text}".lower()
        for course in IN_PROGRESS_COURSES:
            if course.lower() in blob and "in progress" not in blob:
                offenders.append(course)
    return _result("in_progress_courses", not offenders, "; ".join(offenders))


def _check_banned_phrases(data: dict, thread_ban_list: list | None = None) -> dict:
    """None of the configured banned phrases (or the per-thread ban list) may
    appear in any text field. Spec 036b: extended to the union and retryable."""
    phrases = list(BANNED_PHRASES) + [p for p in (thread_ban_list or []) if p and p.strip()]
    offenders = []
    for _field, text in _iter_text(data):
        lowered = text.lower()
        for phrase in phrases:
            if phrase.lower() in lowered:
                offenders.append(phrase)
    return _result("banned_phrases", not offenders, "; ".join(offenders))


def _check_interests_present(data: dict) -> dict:
    """An interests section must be present (non-empty)."""
    interests = data.get("interests") or []
    ok = bool(interests) and any(any(item for item in pair if item) for pair in interests)
    return _result("interests_present", ok, "" if ok else "interests section missing")


# ── spec 036b Phase 1 checks ───────────────────────────────────────────────

def _iter_claim_text(data: dict):
    """Yield profile, competencies (label + text) and role bullets — the fields
    where a *claim* is made (spaced_dash)."""
    if data.get("profile"):
        yield str(data["profile"])
    for label, text in data.get("competencies") or []:
        if label:
            yield str(label)
        if text:
            yield str(text)
    for role in data.get("roles") or []:
        for bullet in role.get("bullets") or []:
            if bullet:
                yield str(bullet)


def _iter_prose_text(data: dict):
    """Yield title + profile + competencies only — the prose scanned for
    unsupported claims (US4c: profile/title/competencies, NOT role bullets)."""
    if data.get("title"):
        yield str(data["title"])
    if data.get("profile"):
        yield str(data["profile"])
    for label, text in data.get("competencies") or []:
        if label:
            yield str(label)
        if text:
            yield str(text)


_SPACED_DASH_RE = re.compile(r"\s[-–]\s")  # " - " or " – " (hyphen/en-dash with spaces)


def _check_spaced_dash(data: dict) -> dict:
    """No ` – ` / ` - ` between words in profile, competencies, bullets; allowed
    in dates, role title, sub and education (spec 036b, US4)."""
    offenders = [t.strip()[:60] for t in _iter_claim_text(data) if _SPACED_DASH_RE.search(t)]
    return _result("spaced_dash", not offenders, "; ".join(offenders))


# Light in-house stemmer (spec 036b, US4c/Q12). Repeatedly strips a known suffix so
# related word forms share one root — tokenized/tokenization → "token",
# stake/staking → "stak", service/services → "servic" (evals round 3). The root is
# not linguistically exact; it only needs to be *consistent* across target/CV/master.
_WORD_RE = re.compile(r"[a-z0-9]+")
_STEM_SUFFIXES = (
    "ization", "isation", "ized", "ised", "ize", "ise", "ing", "ed", "es", "s", "e",
)


def _stem(word: str) -> str:
    w = word.lower()
    while len(w) >= 3:
        stripped = False
        for suf in _STEM_SUFFIXES:
            if w.endswith(suf) and len(w) - len(suf) >= 3:
                w = w[: -len(suf)]
                stripped = True
                break
        if not stripped:
            break
    return w


def _tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(str(text).lower())


# Stemmed stop-words, so a plural/suffixed form of a stop word is also skipped
# ("experiences" ~ "experience").
_STOP_STEMS = frozenset(_stem(w) for w in STEM_STOP_WORDS)


def _check_unsupported_terms(data: dict, master_facts_text: str,
                             keywords: list, gaps: list) -> dict:
    """A content word from ATS keywords / gaps whose stem appears in the CV prose
    (title/profile/competencies) and in no master fact field → flag (US4/US4c)."""
    target_stems: dict[str, str] = {}
    for term in list(keywords or []) + list(gaps or []):
        for w in _tokenize(term):
            s = _stem(w)
            if w in STEM_STOP_WORDS or s in _STOP_STEMS:
                continue
            if s:
                target_stems.setdefault(s, w)

    if not target_stems:
        return _result("unsupported_terms", True)

    cv_stems = {_stem(w) for w in _tokenize(" ".join(_iter_prose_text(data)))}
    master_stems = {_stem(w) for w in _tokenize(master_facts_text)}

    offenders = sorted(
        w for s, w in target_stems.items() if s in cv_stems and s not in master_stems
    )
    return _result("unsupported_terms", not offenders, ", ".join(offenders))


def _check_notes_applied(note_items: list | None) -> dict:
    """Fail when any checklist item is still ``open`` (spec 036b, US2-4)."""
    open_items = [
        it.get("text", "") for it in (note_items or []) if it.get("status") == "open"
    ]
    return _result("notes_applied", not open_items, "; ".join(open_items))


# Master fact fields (Q4/evals round 3): the allowlist of fields that hold facts
# the CV may legitimately draw from. `_note`/`photo`/`relocation` and any metadata
# key are excluded by not being listed here.
_MASTER_FACT_FIELDS = (
    "profile", "competencies", "roles",
    "optional_bullets", "optional_roles", "education",
)


def _flatten_values(obj, out: list) -> None:
    """Recursively collect the leaf string values of a master field (no keys)."""
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _flatten_values(v, out)
    elif isinstance(obj, list):
        for item in obj:
            _flatten_values(item, out)
    elif obj is not None:
        out.append(str(obj))


def _master_facts_text(master: dict) -> str:
    """The unsupported_terms allowlist: values only, from the fact fields."""
    parts: list[str] = []
    for k in _MASTER_FACT_FIELDS:
        if k in master:
            _flatten_values(master[k], parts)
    return " ".join(parts)


def _master_strings(master: dict) -> set:
    """Every exact fact string in the master (roles/bullets/competencies/education)."""
    strings: set = set()
    for role in (master.get("roles") or []) + (master.get("optional_roles") or []):
        for key in ("title", "dates", "sub"):
            if role.get(key):
                strings.add(str(role[key]))
        for b in role.get("bullets") or []:
            if b:
                strings.add(str(b))
    for label, text in (master.get("competencies") or []):
        if label:
            strings.add(str(label))
        if text:
            strings.add(str(text))
    for pair in (master.get("education") or []) + (master.get("optional_education") or []):
        for x in pair:
            if x:
                strings.add(str(x))
    for bullets in (master.get("optional_bullets") or {}).values():
        for b in bullets:
            if b:
                strings.add(str(b))
    return strings


def _check_verbatim_from_master(data: dict, master: dict) -> dict:
    """Invariant (spec 036b, US9-4): every competency group, bullet, role
    title/date/sub and education line is an exact master string. A failure is a
    code bug (selection/assembly), never a revision — so it is not retryable."""
    strings = _master_strings(master)
    offenders: list[str] = []
    for label, text in data.get("competencies") or []:
        if label and str(label) not in strings:
            offenders.append(str(label))
        if text and str(text) not in strings:
            offenders.append(str(text))
    for role in data.get("roles") or []:
        for key in ("title", "dates", "sub"):
            if role.get(key) and str(role[key]) not in strings:
                offenders.append(f"{role.get('title')}.{key}")
        for b in role.get("bullets") or []:
            if b and str(b) not in strings:
                offenders.append(str(b))
    for pair in data.get("education") or []:
        for x in pair:
            if x and str(x) not in strings:
                offenders.append(str(x))
    return _result("verbatim_from_master", not offenders, "; ".join(offenders[:10]))


# ── public entry ────────────────────────────────────────────────────────────

def run_lint(rendered_data: dict, pdf_path: str, master: dict, allowlist: dict | None = None,
             *, keywords: list | None = None, gaps: list | None = None,
             note_items: list | None = None, thread_ban_list: list | None = None):
    """Run all checks; return ``(results, all_pass)``.

    ``rendered_data`` is the ``cv_data_<slug>.json`` content; ``pdf_path`` the
    rendered PDF; ``master`` the master CV data (factual source of truth);
    ``allowlist`` the runtime personal allowlist (``{"numbers", "extra_roles", …}``).
    The keyword/gap/note inputs drive the spec-036b checks (``unsupported_terms``,
    ``notes_applied``, the thread part of ``banned_phrases``).
    """
    allowlist = allowlist or {}
    master_text = json.dumps(master, ensure_ascii=False)
    master_roles = (master.get("roles") or []) + (master.get("optional_roles") or [])
    # Fact-only master values (allowlist of fact fields, values only) — the
    # unsupported_terms allowlist (Q4, evals round 3: no JSON keys, no _note).
    master_facts_text = _master_facts_text(master)
    results = [
        _check_pages(pdf_path),
        _check_em_dash(rendered_data),
        _check_facts_numbers(rendered_data, master_text, allowlist),
        _check_roles_match_master(rendered_data, master_roles, allowlist),
        _check_current_role_first(rendered_data),
        _check_contact_consistency(rendered_data),
        _check_in_progress_courses(rendered_data),
        _check_banned_phrases(rendered_data, thread_ban_list),
        _check_interests_present(rendered_data),
        _check_spaced_dash(rendered_data),
        _check_unsupported_terms(rendered_data, master_facts_text, keywords, gaps),
        _check_notes_applied(note_items),
        _check_verbatim_from_master(rendered_data, master),
    ]
    return results, all(r["status"] == "pass" for r in results)


def retryable_failures(results: list) -> list:
    """The failing checks that route back to ``tailor_cv`` (US5)."""
    return [r for r in results if r["status"] == "fail" and r["id"] in RETRYABLE_LINT_IDS]
