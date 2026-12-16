"""notes.py — deterministic note splitting + verification (spec 036b, US2/US4b).

Pure Python, no LLM, no I/O. This is the deterministic bridge between human
``--reject`` notes (and the critique's quoted ``factuality_violations`` spans)
and the lint checks that verify a fix actually landed (Constitution §IV: the
structured checklist status is derived deterministically, never by the model).
"""

import re

# ── splitting (US2-1, Q5) ──────────────────────────────────────────────────

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-Þ0-9])")


def split_notes(text: str) -> list[str]:
    """Split a free-text note into atomic items.

    One item per line; when the note is a single paragraph (one line), split it
    into sentences (Q5). Blank lines and empty strings are dropped.
    """
    if not text:
        return []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) >= 2:
        return lines
    blob = lines[0] if lines else ""
    if not blob:
        return []
    parts = [s.strip() for s in _SENTENCE_SPLIT_RE.split(blob) if s.strip()]
    return parts or [blob]


# ── intent parsing + verification (US2-2) ──────────────────────────────────

# Quoted-span delimiters: double quotes and guillemets only (Q11) — '…' is not one.
_QUOTED = r'["“”«»]'
_REMOVE_RE = re.compile(
    r'^\s*(?:remove|drop|no)\s+' + _QUOTED + r'(.+?)' + _QUOTED + r'\s*$', re.IGNORECASE)
_WITHOUT_RE = re.compile(
    r'^\s*(?:rewrite|reword|rephrase)\s+the\s+(?:profile|title|summary)\s+without\s+' + _QUOTED + r'(.+?)' + _QUOTED + r'\s*$',
    re.IGNORECASE)
_REPLACE_ARROW_RE = re.compile(
    r'^\s*' + _QUOTED + r'(.+?)' + _QUOTED + r'\s*→\s*' + _QUOTED + r'(.+?)' + _QUOTED + r'\s*$')
_REPLACE_WITH_RE = re.compile(
    r'^\s*replace\s+' + _QUOTED + r'(.+?)' + _QUOTED + r'\s+with\s+' + _QUOTED + r'(.+?)' + _QUOTED + r'\s*$',
    re.IGNORECASE)


def _parse_intent(text: str):
    """Return ("remove", x) | ("replace", x, y) | None for a note item."""
    m = _REMOVE_RE.match(text)
    if m:
        return ("remove", m.group(1))
    m = _WITHOUT_RE.match(text)
    if m:
        return ("remove", m.group(1))
    m = _REPLACE_ARROW_RE.match(text)
    if m:
        return ("replace", m.group(1), m.group(2))
    m = _REPLACE_WITH_RE.match(text)
    if m:
        return ("replace", m.group(1), m.group(2))
    return None


def note_status(text: str, cv_blob: str) -> str:
    """Deterministic status of a note item against the whole CV text.

    - `remove "X"` / `drop "X"` / `no "X"` → `X` absent → "applied", else "open".
    - `replace "X" with "Y"` / `"X" → "Y"` → `X` absent and `Y` present → "applied", else "open".
    - anything else → "unverified" (shown to the reviewer, never retried).
    """
    intent = _parse_intent(text)
    if intent is None:
        return "unverified"
    blob = cv_blob.lower()
    if intent[0] == "remove":
        return "applied" if intent[1].lower() not in blob else "open"
    x, y = intent[1].lower(), intent[2].lower()
    return "applied" if (x not in blob and y in blob) else "open"


def removed_phrase(text: str) -> str | None:
    """The banned phrase a note removes (for the per-thread ban list), else None."""
    intent = _parse_intent(text)
    return intent[1] if intent else None


# ── quoted-span extraction + verbatim gate (US4b, Q11) ─────────────────────

_QUOTE_SPAN_RE = re.compile(r'["“”](.+?)["“”]|«(.+?)»')


def extract_quoted_spans(text: str) -> list[str]:
    """Extract `"…"` / `« … »` spans from a factuality_violations entry."""
    spans = []
    for m in _QUOTE_SPAN_RE.finditer(text):
        spans.append((m.group(1) or m.group(2)).strip())
    return [s for s in spans if s]


def normalise(text: str) -> str:
    """Case/whitespace/&↔and/quote-style normalisation for verbatim matching."""
    t = text.lower()
    t = re.sub(r"\s+", " ", t).strip()
    t = t.replace("&", " and ")
    t = re.sub(r"\s+", " ", t).strip()
    for q in ("“", "”", "«", "»", "‘", "’"):
        t = t.replace(q, '"')
    return t


def span_in_cv(span: str, cv_blob: str) -> bool:
    """True when a quoted span matches the CV verbatim after normalisation."""
    return normalise(span) in normalise(cv_blob)


# ── CV text blob ────────────────────────────────────────────────────────────

def cv_blob(data: dict) -> str:
    """Concatenate every text field of a CV-shaped dict for substring checks."""
    parts = []
    if data.get("title"):
        parts.append(str(data["title"]))
    if data.get("profile"):
        parts.append(str(data["profile"]))
    for label, text in (data.get("competencies") or []):
        if label:
            parts.append(str(label))
        if text:
            parts.append(str(text))
    for role in (data.get("roles") or []):
        for key in ("title", "dates", "sub"):
            if role.get(key):
                parts.append(str(role[key]))
        for bullet in role.get("bullets") or []:
            if bullet:
                parts.append(str(bullet))
    for label, text in (data.get("education") or []):
        if label:
            parts.append(str(label))
        if text:
            parts.append(str(text))
    for pair in (data.get("languages") or []):
        for x in pair:
            if x:
                parts.append(str(x))
    for pair in (data.get("interests") or []):
        for x in pair:
            if x:
                parts.append(str(x))
    return "\n".join(parts)
