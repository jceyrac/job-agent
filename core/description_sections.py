"""Deterministic job-description sectioning + key-fact extraction (spec 050).

Pure functions, no LLM (Principle IV). The heading → section mapping is a
versioned JSON file (`config/heading_vocabulary.json`) loaded with a short TTL
cache so an edit applies without a redeploy (cto E4). The splitter runs on
Markdown (`description_md`) or, for flat text, a conservative best-effort split.
"""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata

from core.paths import PROJECT_ROOT

_VOCAB_PATH = os.path.join(PROJECT_ROOT, "config", "heading_vocabulary.json")

# The fixed reading order (spec U1); `other` is always last.
SECTION_KEYS = (
    "about_the_role", "responsibilities", "requirements", "nice_to_have",
    "benefits", "about_the_company", "other",
)

_CACHE_TTL = 30.0
_vocab_cache: tuple[float, dict] | None = None


def _strip_accents(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", s)
        if not unicodedata.combining(c)
    )


def _fold_punct(s: str) -> str:
    """Fold curly quotes/dashes to ASCII so "what you'll do" matches "what you’ll do"."""
    return (
        s.replace("‘", "'").replace("’", "'")
         .replace("“", '"').replace("”", '"')
         .replace("–", "-").replace("—", "-")
    )


def load_vocabulary() -> dict[str, list[str]]:
    """The heading vocabulary: `section -> [lowercased, accent-folded phrases]`.

    Loaded from the versioned JSON with a short TTL cache so a prose edit is
    picked up without a redeploy.
    """
    global _vocab_cache
    now = time.monotonic()
    if _vocab_cache is not None and now - _vocab_cache[0] < _CACHE_TTL:
        return _vocab_cache[1]
    with open(_VOCAB_PATH, encoding="utf-8") as fh:
        raw = json.load(fh)
    vocab = {
        section: [_strip_accents(_fold_punct(p)).lower() for p in phrases]
        for section, phrases in raw.items()
    }
    _vocab_cache = (now, vocab)
    return vocab


def _normalize_heading(line: str) -> str:
    h = re.sub(r"^#{1,6}\s*", "", line.strip())
    h = re.sub(r"[*_`>]", "", h)
    return _strip_accents(_fold_punct(h)).strip(" .:;-").lower()


def _section_for_heading(heading: str, vocab: dict) -> str | None:
    h = _normalize_heading(heading)
    if not h:
        return None
    for section, phrases in vocab.items():
        for phrase in phrases:
            if h == phrase or phrase in h:
                return section
    return None


# Keyword fallback (substring) — checked in this fixed order after exact-vocab
# matching returns nothing. Each keyword is a lowercased, accent-folded stem.
# Order matters: benefits runs first so a growth heading like
# "Skills you'll develop" beats the requirements "skills" stem.
_KEYWORD_FALLBACK: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("benefits", (
        "benefit", "perks", "offer", "avantages", "vorteile", "wir bieten",
        "develop", "learn", "grow",
    )),
    ("about_the_company", ("about us", "who we are", "uber uns", "a propos")),
    ("responsibilities", (
        "responsibilit", "what you'll do", "your role", "missions", "aufgaben",
    )),
    ("requirements", (
        "requir", "qualification", "skills", "experience", "profile", "profil",
        "competences", "anforderungen",
    )),
)


def _section_for_keyword(heading: str) -> str | None:
    """Substring fallback after exact-vocab matching returns nothing."""
    h = _normalize_heading(heading)
    if not h:
        return None
    for section, keywords in _KEYWORD_FALLBACK:
        for kw in keywords:
            if kw in h:
                return section
    return None


# Regex patterns (checked last) — company-agnostic shapes that a substring can't
# express. "why stripe" / "why join …" → benefits; "Product at Brex" → company.
_PATTERN_RULES: tuple[tuple[str, "re.Pattern[str]"], ...] = (
    ("benefits", re.compile(r"^why\s+\w+\??$", re.IGNORECASE)),
    ("about_the_company", re.compile(r"^\w+\s+at\s+\w+$", re.IGNORECASE)),
)


def _section_for_pattern(heading: str) -> str | None:
    h = _normalize_heading(heading)
    if not h:
        return None
    for section, pattern in _PATTERN_RULES:
        if pattern.match(h):
            return section
    return None


def _is_bold_title(line: str) -> bool:
    """A line that is only bold short text (`**Title**` / `**Title:**`) is a
    heading — JobSpy and many ATS use bold for section titles, not `##`."""
    t = line.strip()
    if not (t.startswith("**") and t.endswith("**") and t.count("**") == 2):
        return False
    inner = t[2:-2].strip().rstrip(":")
    return bool(inner) and len(inner) <= 80 and "**" not in inner


def _heading_text(stripped: str) -> str:
    """The heading's visible text — `#`/`**` markers and a trailing colon removed."""
    h = re.sub(r"^#{1,6}\s*", "", stripped.strip())
    if h.startswith("**") and h.endswith("**"):
        h = h[2:-2]
    return h.strip().rstrip(":")


def _is_list_item(line: str) -> bool:
    """A markdown list item (`- `, `* `, `1. `…) is content, not a heading."""
    t = line.lstrip()
    if t.startswith(("- ", "* ", "+ ", "• ")):
        return True
    return bool(re.match(r"^\d+[.)]\s", t))


def _is_junk_heading(stripped: str, title: str | None) -> bool:
    """Skip a heading line that is a LinkedIn tag, a job ref code, or the job title."""
    h = _normalize_heading(stripped).lstrip("#")
    if not h:
        return True
    if re.match(r"^li[-_]", h):                      # "li-at3", "li-hybrid", "#LI-…"
        return True
    if re.match(r"^[a-z]{1,3}\d{3,}$", h):          # job ref code "p77114"
        return True
    if title and h == _normalize_heading(title):
        return True
    return False


def _is_sentence_like(stripped: str) -> bool:
    """A sentence, not a title: > 8 words, or it ends with sentence punctuation."""
    h = _heading_text(stripped).strip()
    words = h.split()
    if not words:
        return False
    if len(words) > 8:
        return True
    return h.rstrip().endswith((".", "?", "!"))


def split_sections(md: str, title: str | None = None) -> dict[str, str]:
    """Split Markdown into `{section_key: markdown}`.

    The text before the first heading is `about_the_role`; recognized headings
    map to their section (repeated headings append); unrecognized headings keep
    their own heading and land in `other` (document order). Junk lines (LinkedIn
    tags, job ref codes, the job title), list items, and sentence-like bold lines
    are treated as content, not headings.
    """
    vocab = load_vocabulary()
    sections: dict[str, list[str]] = {}
    current: str | None = None  # section key for the text being accumulated
    intro: list[str] = []

    for line in (md or "").split("\n"):
        stripped = line.strip()
        heading_like = stripped.startswith("#") or _is_bold_title(stripped)
        if heading_like and _is_junk_heading(stripped, title):
            continue  # filter junk (LinkedIn tags, ref codes, the job title)
        if (heading_like
                and not _is_list_item(line)
                and not _is_sentence_like(stripped)):
            key = (_section_for_heading(stripped, vocab)
                   or _section_for_keyword(stripped)
                   or _section_for_pattern(stripped)
                   or "other")
            if current is None:
                # This is the first heading: the intro text becomes about_the_role.
                if intro:
                    sections.setdefault("about_the_role", []).extend(intro)
                    intro = []
            else:
                sections.setdefault(current, []).append("")  # blank between blocks
            sections.setdefault(key, []).append(stripped)
            current = key
            continue
        if current is None:
            intro.append(line)
        else:
            sections.setdefault(current, []).append(line)

    if current is None:
        # No headings at all — the whole text is the intro.
        sections["about_the_role"] = intro
    elif intro:
        sections.setdefault("about_the_role", []).extend(intro)

    result: dict[str, str] = {}
    for key in SECTION_KEYS:
        lines = sections.get(key)
        if not lines:
            continue
        text = "\n".join(lines).strip()
        if text:
            result[key] = text
    return result


def split_flat_text(text: str) -> dict[str, str]:
    """Conservative best-effort split of flat text (no Markdown headings, K7/C2).

    Only a vocabulary phrase at a sentence boundary (start of text, or after
    `. ! ? :` / a newline) that is followed by a colon is treated as a heading.
    Mid-sentence words ("…meets the requirements of…") are ignored, so a wrong
    split is avoided. Returns {} when nothing looks safe to split.
    """
    vocab = load_vocabulary()
    phrases = sorted({p for ps in vocab.values() for p in ps}, key=len, reverse=True)
    alt = "|".join(re.escape(p) for p in phrases)
    pat = re.compile(
        rf"(?:(?<=^)|(?<=[.!?:]\s)|(?<=\n))"   # sentence boundary
        rf"({alt})"                              # the heading phrase
        rf"\s*:\s*",                             # required colon
        re.IGNORECASE,
    )

    matches = list(pat.finditer(text))
    if not matches:
        return {}

    sections: dict[str, list[str]] = {}
    intro = text[: matches[0].start()].strip()
    if intro:
        sections.setdefault("about_the_role", []).append(intro)

    for i, m in enumerate(matches):
        key = _section_for_heading(m.group(1), vocab) or "other"
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        content = text[start:end].strip()
        if content:
            sections.setdefault(key, []).append(content)

    result: dict[str, str] = {}
    for key in SECTION_KEYS:
        lines = sections.get(key)
        if lines:
            joined = "\n\n".join(lines).strip()
            if joined:
                result[key] = joined
    return result


# ── key facts ─────────────────────────────────────────────────────────────────

_CURRENCY = r"(?:CHF|EUR|GBP|USD|€|£|\$)"
_AMOUNT = r"[\d][\d\s,.'’]*(?:k)?"
_SALARY_RE = re.compile(
    rf"({_CURRENCY})\s*({_AMOUNT})\s*(?:[-–—]|to|–)\s*(?:(?:{_CURRENCY})\s*)?({_AMOUNT})",
    re.IGNORECASE,
)
_SALARY_SINGLE_RE = re.compile(rf"({_CURRENCY})\s*({_AMOUNT})", re.IGNORECASE)
# FR/DE order — amount then currency ("120.000 €", "90.000 EUR").
_SALARY_AMOUNT_CURRENCY_RE = re.compile(
    rf"({_AMOUNT})\s*({_CURRENCY})", re.IGNORECASE,
)

_LANGUAGES = {
    "english", "french", "german", "spanish", "italian", "dutch", "portuguese",
}
# Raw phrase → clean display label (P2: Junior/Mid/Senior/Lead/Head of/Director).
_SENIORITY_LABELS = {
    "junior": "Junior",
    "mid-level": "Mid",
    "mid level": "Mid",
    "senior": "Senior",
    "staff": "Senior",
    "lead": "Lead",
    "principal": "Lead",
    "director": "Director",
    "head of": "Head of",
    "vp of": "Director",
    "c-level": "Director",
}


def _salary_sized(amount: str) -> bool:
    """A lone figure is a salary only when it has a magnitude marker.

    Rejects per-unit budget figures like "€500 per year learning budget" or
    "€50 per person" (K7 precision) while keeping real salaries ("€120,000",
    "90.000 €", "120k"): a `k`/`K` suffix, a thousands separator, or 4+ digits.
    """
    a = amount.strip()
    if re.search(r"[kK]$", a):
        return True
    if re.search(r"[.,'\s]\d{3}\b", a) or len(re.findall(r"\d", a)) >= 4:
        return True
    return False


def _clean_amount(a: str) -> str:
    """Normalize a matched amount: drop a trailing separator (a cut-off range
    end like "90,000,") and any internal spaces."""
    a = a.strip().rstrip(".,'")
    return re.sub(r"\s+", "", a)


def _fmt_salary(cur: str, amount: str) -> str:
    """Currency + amount: symbol currencies (€ $ £) are glued, ISO codes spaced."""
    a = _clean_amount(amount)
    return f"{cur}{a}" if len(cur) == 1 else f"{cur} {a}"


def _extract_salary(text: str) -> str | None:
    m = _SALARY_RE.search(text)
    if m:
        cur, lo, hi = m.group(1), m.group(2), m.group(3)
        return f"{_fmt_salary(cur, lo)}–{_clean_amount(hi)}"
    m = _SALARY_SINGLE_RE.search(text)
    if m and _salary_sized(m.group(2)):
        return _fmt_salary(m.group(1), m.group(2))
    m = _SALARY_AMOUNT_CURRENCY_RE.search(text)
    if m and _salary_sized(m.group(1)):
        return _fmt_salary(m.group(2), m.group(1))
    return None


def _extract_languages(text: str) -> list[str] | None:
    low = text.lower()
    found = [lang for lang in sorted(_LANGUAGES) if lang in low]
    return found or None


def _extract_seniority(text: str) -> str | None:
    low = text.lower()
    for phrase in sorted(_SENIORITY_LABELS, key=len, reverse=True):
        if phrase in low:
            return _SENIORITY_LABELS[phrase]
    return None


def _extract_onsite_remote(text: str) -> str | None:
    low = text.lower()
    if "remote" in low and "hybrid" not in low and "on-site" not in low and "onsite" not in low:
        return "Remote"
    if "hybrid" in low:
        return "Hybrid"
    if "on-site" in low or "onsite" in low or "on site" in low:
        return "On-site"
    return None


def _extract_start_date(text: str) -> str | None:
    m = re.search(
        r"(?:start(?:ing)? date|start date|starting|available to start)\s*[:\-]?\s*([A-Za-z]{3,9}\s+\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|[A-Za-z]{3,9}\s+\d{4})",
        text, re.IGNORECASE,
    )
    return m.group(1).strip() if m else None


def extract_key_facts(text: str) -> dict:
    """Deterministic key facts — only the ones stated, never guessed (K7)."""
    facts: dict = {}
    salary = _extract_salary(text)
    if salary:
        facts["salary_range"] = salary
    langs = _extract_languages(text)
    if langs:
        facts["languages"] = langs
    seniority = _extract_seniority(text)
    if seniority:
        facts["seniority"] = seniority
    onsite = _extract_onsite_remote(text)
    if onsite:
        facts["onsite_remote"] = onsite
    start = _extract_start_date(text)
    if start:
        facts["start_date"] = start
    return facts
