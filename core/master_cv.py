"""master_cv.py — the master CV document: shape, validation, export (spec 052).

Pure functions, no I/O, no database, no network (Constitution VIII spirit). The
API, the one-time import script and the CV agent all import this module, so it
must not import ``core.storage`` nor anything under ``core.cv_agent``.

Two shapes:

- the **legacy** shape is the ``cv_data_master.json`` file the CV agent, the lint
  and the render harness already read (``optional_bullets`` keyed by role title,
  ``[label, text]`` pairs);
- the **content** shape (v2) is what the app stores and serves: every item has a
  stable ``id`` and optional bullets live under their role with a ``use`` flag.

``to_legacy(from_legacy(x)) == x``: the legacy shape is regenerated exactly, so
selection, lint and prompt code keep reading what they read today.

Master text is personal data: errors and summaries produced here carry paths,
counts and rule names, never the text itself.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid

# ── constants ──────────────────────────────────────────────────────────────

# Legacy top-level keys in the order the file uses them; also the default order
# when content comes from the app and carries no recorded layout.
LEGACY_KEYS = (
    "_note", "contact", "relocation", "filename", "photo", "title", "profile",
    "competencies", "roles", "optional_roles", "optional_bullets",
    "education", "optional_education", "languages", "interests",
)
_SCALAR_KEYS = {  # legacy key -> content key
    "_note": "notes", "contact": "contact_profile", "relocation": "relocation",
    "filename": "filename", "photo": "photo", "title": "title", "profile": "profile",
}
_PAIR_KEYS = ("competencies", "education", "optional_education", "languages", "interests")
_ROLE_KEYS = ("roles", "optional_roles")
_ROLE_FIELDS = ("title", "dates", "sub", "bullets")

MAX_COMPETENCIES = 10
EM_DASH = "—"  # U+2014; the en dash (U+2013) in date ranges is fine

# Mirrors core.cv_agent.lint_config.BANNED_PHRASES. Duplicated on purpose: a
# domain module must not import core.cv_agent (boundary rule C). A test asserts
# the two lists are equal so they cannot drift.
BANNED_PHRASES = ("fully willing to relocate",)

_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
_DATE = rf"(?:{_MONTH} )?\d{{4}}"          # month optional on either side (PO, T012 decision)
_DATES_RE = re.compile(rf"^{_DATE} – (?:{_DATE}|Present)$")
# Same pattern as core.cv_agent.lint._SPACED_DASH_RE (hyphen or en dash with spaces).
_SPACED_DASH_RE = re.compile(r"\s[-–]\s")


class MasterCVError(ValueError):
    """Structural problem in a master document. The message never holds master text."""


class MasterCVConflict(Exception):
    """A save named a version older than the current one (nothing was written)."""

    def __init__(self, current_version: int):
        super().__init__("master changed elsewhere")
        self.current_version = current_version


class MasterCVInvalid(Exception):
    """A save failed validation (nothing was written). ``errors`` is ``[{path, rule, message}]``;
    messages never contain the submitted text."""

    def __init__(self, errors: list):
        super().__init__("invalid master CV")
        self.errors = errors


class MasterCVExists(Exception):
    """The import was refused: the user already has at least one version."""


class MasterCVMissing(Exception):
    """A save was attempted before the master was imported."""


# ── canonical form and hashes ──────────────────────────────────────────────

def canonical_dumps(obj) -> str:
    """The one serialisation used for hashes and the exported file."""
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def content_sha256(content: dict) -> str:
    return sha256_text(json.dumps(content, ensure_ascii=False, sort_keys=True))


def export_sha256(content: dict) -> str:
    return sha256_text(canonical_dumps(to_legacy(content)))


# ── ids ────────────────────────────────────────────────────────────────────

def _det_id(kind: str, seed: str, used: set) -> str:
    """Deterministic 8-hex id; position is part of the seed so duplicates differ."""
    n = 0
    while True:
        h = hashlib.sha1(f"{kind}|{seed}|{n}".encode("utf-8")).hexdigest()[:8]
        if h not in used:
            used.add(h)
            return h
        n += 1


def _new_id(used: set) -> str:
    while True:
        h = uuid.uuid4().hex[:8]
        if h not in used:
            used.add(h)
            return h


def _items(content: dict):
    """Yield every dict that carries an id: roles, bullets, pairs."""
    for key in _ROLE_KEYS:
        for role in content.get(key) or []:
            yield role
            yield from role.get("bullets") or []
    for key in _PAIR_KEYS:
        yield from content.get(key) or []


def assign_ids(content: dict) -> dict:
    """Fill missing ids with random ones (in place). Existing ids are never changed."""
    used = {it["id"] for it in _items(content) if isinstance(it, dict) and it.get("id")}
    for it in _items(content):
        if isinstance(it, dict) and not it.get("id"):
            it["id"] = _new_id(used)
    return content


# ── legacy <-> content ─────────────────────────────────────────────────────

def _pair(entry, where: str) -> tuple[str, str]:
    if not isinstance(entry, (list, tuple)) or len(entry) != 2:
        raise MasterCVError(f"{where}: expected a [label, text] pair")
    return entry[0], entry[1]


def from_legacy(legacy: dict) -> dict:
    """Legacy file dict -> content v2 with deterministic ids (import only)."""
    if not isinstance(legacy, dict):
        raise MasterCVError("the master must be a JSON object")
    used: set = set()
    content: dict = {}
    for lk, ck in _SCALAR_KEYS.items():
        content[ck] = legacy.get(lk, "")
    for key in _PAIR_KEYS:
        out = []
        for i, entry in enumerate(legacy.get(key) or []):
            label, text = _pair(entry, f"{key}[{i}]")
            out.append({"id": _det_id(key, f"{i}|{label}|{text}", used), "label": label, "text": text})
        content[key] = out
    all_roles: list[dict] = []
    for key in _ROLE_KEYS:
        out = []
        for i, r in enumerate(legacy.get(key) or []):
            if not isinstance(r, dict):
                raise MasterCVError(f"{key}[{i}]: expected an object")
            role = {
                "id": _det_id("role", f"{key}|{i}|{r.get('title')}", used),
                "title": r.get("title", ""), "dates": r.get("dates", ""), "sub": r.get("sub", ""),
                "bullets": [],
            }
            for j, b in enumerate(r.get("bullets") or []):
                role["bullets"].append({"id": _det_id("bullet", f"{key}|{i}|always|{j}|{b}", used),
                                        "text": b, "use": "always"})
            extra = {k: v for k, v in r.items() if k not in _ROLE_FIELDS}
            if extra:
                role["extra"] = extra
            out.append(role)
            all_roles.append(role)
        content[key] = out
    optional_order: list[str] = []
    for n, (title, bullets) in enumerate((legacy.get("optional_bullets") or {}).items()):
        role = next((r for r in all_roles if r["title"] == title), None)
        if role is None:
            raise MasterCVError(f"optional_bullets entry {n + 1} matches no role")
        optional_order.append(role["id"])
        for j, b in enumerate(bullets or []):
            role["bullets"].append({"id": _det_id("bullet", f"{role['id']}|if|{j}|{b}", used),
                                    "text": b, "use": "if_relevant"})
    known = set(LEGACY_KEYS)
    extra = {k: v for k, v in legacy.items() if k not in known}
    if extra:
        content["extra"] = extra
    content["layout"] = {"key_order": list(legacy.keys()), "optional_order": optional_order}
    return content


def to_legacy(content: dict) -> dict:
    """Content v2 -> the exact legacy file dict (same keys, same order)."""
    layout = content.get("layout") or {}
    key_order = layout.get("key_order") or [k for k in LEGACY_KEYS if k != "optional_bullets"]
    roles_all = [r for key in _ROLE_KEYS for r in content.get(key) or []]
    optional_order = layout.get("optional_order") or []
    has_optional = any(b.get("use") == "if_relevant" for r in roles_all for b in r.get("bullets") or [])
    if "optional_bullets" not in key_order and (has_optional or optional_order):
        key_order = list(key_order)
        at = key_order.index("optional_roles") + 1 if "optional_roles" in key_order else len(key_order)
        key_order.insert(at, "optional_bullets")

    def role_out(r: dict) -> dict:
        d = {"title": r.get("title", ""), "dates": r.get("dates", ""), "sub": r.get("sub", ""),
             "bullets": [b["text"] for b in r.get("bullets") or [] if b.get("use", "always") == "always"]}
        d.update(r.get("extra") or {})
        return d

    def optional_bullets() -> dict:
        by_id = {r["id"]: r for r in roles_all if r.get("id")}
        order = [i for i in optional_order if i in by_id]
        order += [r["id"] for r in roles_all
                  if r.get("id") not in order and any(b.get("use") == "if_relevant" for b in r.get("bullets") or [])]
        return {by_id[i]["title"]: [b["text"] for b in by_id[i].get("bullets") or [] if b.get("use") == "if_relevant"]
                for i in order}

    extra = content.get("extra") or {}
    out: dict = {}
    for key in key_order:
        if key in _SCALAR_KEYS:
            out[key] = content.get(_SCALAR_KEYS[key], "")
        elif key in _PAIR_KEYS:
            out[key] = [[e.get("label", ""), e.get("text", "")] for e in content.get(key) or []]
        elif key in _ROLE_KEYS:
            out[key] = [role_out(r) for r in content.get(key) or []]
        elif key == "optional_bullets":
            out[key] = optional_bullets()
        elif key in extra:
            out[key] = extra[key]
    return out


# ── validation (FR-005) ────────────────────────────────────────────────────

def _err(path: str, rule: str, message: str) -> dict:
    return {"path": path, "rule": rule, "message": message}


def _texts(content: dict):
    """Yield (path, text, kinds) for every text field. kinds: {'em','spaced'} to apply.

    Em dash covers every text that can reach a CV (a superset of what
    ``lint._iter_text`` checks); spaced dash covers profile, competencies and
    bullets, exactly like ``lint._iter_claim_text``.
    """
    em, both = {"em"}, {"em", "spaced"}
    yield "title", content.get("title"), em
    yield "profile", content.get("profile"), both
    for i, c in enumerate(content.get("competencies") or []):
        yield f"competencies[{i}].label", c.get("label"), both
        yield f"competencies[{i}].text", c.get("text"), both
    for key in _ROLE_KEYS:
        for i, r in enumerate(content.get(key) or []):
            for f in ("title", "dates", "sub"):
                yield f"{key}[{i}].{f}", r.get(f), em
            for j, b in enumerate(r.get("bullets") or []):
                yield f"{key}[{i}].bullets[{j}]", b.get("text"), both
    for key in ("education", "optional_education", "languages", "interests"):
        for i, e in enumerate(content.get(key) or []):
            yield f"{key}[{i}].label", e.get("label"), em
            yield f"{key}[{i}].text", e.get("text"), em


def validate(content: dict) -> list[dict]:
    """Deterministic save rules. Returns ``[{path, rule, message}]``; empty = valid.

    Messages are plain words and never quote the submitted text.
    """
    errors: list[dict] = []
    if not isinstance(content, dict):
        return [_err("", "structure", "The master must be an object.")]
    for key in ("title", "profile"):
        if not str(content.get(key) or "").strip():
            errors.append(_err(key, "required", f"The {key} is empty."))
    roles = content.get("roles") or []
    if not roles:
        errors.append(_err("roles", "required", "Add at least one role."))
    for key in _ROLE_KEYS:
        for i, r in enumerate(content.get(key) or []):
            label = "Role" if key == "roles" else "Optional role"
            for f in ("title", "dates", "sub"):
                if not str(r.get(f) or "").strip():
                    errors.append(_err(f"{key}[{i}].{f}", "required", f"{label} {i + 1}: the {f} is empty."))
            dates = str(r.get("dates") or "").strip()
            if dates and not _DATES_RE.match(dates):
                errors.append(_err(f"{key}[{i}].dates", "dates",
                                   f"{label} {i + 1}: dates should look like 'Jan 2021 – Sep 2021', '2021 – 2022' or 'Jan 2024 – Present' (month optional)."))
            for j, b in enumerate(r.get("bullets") or []):
                if not str(b.get("text") or "").strip():
                    errors.append(_err(f"{key}[{i}].bullets[{j}]", "required", f"{label} {i + 1}: a bullet is empty."))
    comps = content.get("competencies") or []
    if not comps:
        errors.append(_err("competencies", "required", "Add at least one competency."))
    if len(comps) > MAX_COMPETENCIES:
        errors.append(_err("competencies", "competencies_max",
                           f"At most {MAX_COMPETENCIES} competencies (you have {len(comps)})."))
    for i, c in enumerate(comps):
        if not str(c.get("label") or "").strip() or not str(c.get("text") or "").strip():
            errors.append(_err(f"competencies[{i}]", "required", f"Competency {i + 1}: label and text are required."))
    interests = content.get("interests") or []
    if not any(str(e.get("label") or "").strip() or str(e.get("text") or "").strip() for e in interests):
        errors.append(_err("interests", "required", "Add at least one interest."))
    ids = [it.get("id") for it in _items(content) if isinstance(it, dict) and it.get("id")]
    if len(ids) != len(set(ids)):
        errors.append(_err("", "structure", "Some items share the same id."))
    for path, text, kinds in _texts(content):
        if not isinstance(text, str) or not text:
            continue
        if "em" in kinds and EM_DASH in text:
            errors.append(_err(path, "em_dash", "Remove the long dash from this line."))
        if "spaced" in kinds and _SPACED_DASH_RE.search(text):
            errors.append(_err(path, "spaced_dash", "Remove ' - ' between words; rephrase the line."))
        low = text.lower()
        if any(p in low for p in BANNED_PHRASES):
            errors.append(_err(path, "banned_phrase", "This wording is on the banned list."))
    return errors


def rule_counts(errors: list[dict]) -> dict[str, int]:
    """Failures per rule: the import report (S3)."""
    out: dict[str, int] = {}
    for e in errors:
        out[e["rule"]] = out.get(e["rule"], 0) + 1
    return dict(sorted(out.items()))


IMPORT_RULES = ("banned_phrase", "competencies_max", "dates", "em_dash", "required", "spaced_dash", "structure")


# ── summary line (FR-011) ──────────────────────────────────────────────────

def _by_id(items) -> dict:
    return {it["id"]: it for it in items if it.get("id")}


def _list_delta(old: list, new: list) -> tuple[int, int, int]:
    o, n = _by_id(old), _by_id(new)
    added = len(n.keys() - o.keys())
    removed = len(o.keys() - n.keys())
    edited = sum(1 for i in n.keys() & o.keys() if n[i] != o[i])
    return added, removed, edited


def _delta_text(a: int, r: int, e: int, noun: str) -> str:
    parts = [f"{a} added" if a else "", f"{r} removed" if r else "", f"{e} edited" if e else ""]
    return f"{noun}: " + ", ".join(p for p in parts if p)


def summarize_diff(old: dict | None, new: dict) -> str:
    """One line, at most 120 chars: sections and counts only, never the text."""
    if old is None:
        return "Initial version"
    parts: list[str] = []
    for key, label in (("title", "Title"), ("profile", "Profile"), ("notes", "Notes")):
        if old.get(key) != new.get(key):
            parts.append(f"{label} changed")
    for key, noun in (("competencies", "Competencies"), ("education", "Education"),
                      ("optional_education", "Optional education"), ("languages", "Languages"),
                      ("interests", "Interests")):
        a, r, e = _list_delta(old.get(key) or [], new.get(key) or [])
        if a or r or e:
            parts.append(_delta_text(a, r, e, noun))
    for key, noun in (("roles", "Role"), ("optional_roles", "Optional role")):
        old_roles, new_roles = old.get(key) or [], new.get(key) or []
        a, r, e = _list_delta(old_roles, new_roles)
        o_ids = _by_id(old_roles)
        for pos, role in enumerate(new_roles, 1):
            prev = o_ids.get(role.get("id"))
            if prev is None:
                continue
            ba, br, be = _list_delta(prev.get("bullets") or [], role.get("bullets") or [])
            head = {k: v for k, v in role.items() if k != "bullets"}
            phead = {k: v for k, v in prev.items() if k != "bullets"}
            bits = [f"{n} bullet{'s' if n != 1 else ''} {w}" for n, w in ((be, "edited"), (ba, "added"), (br, "removed")) if n]
            if head != phead:
                bits.insert(0, "details changed")
            if bits:
                parts.append(f"{noun} {pos}: " + ", ".join(bits))
        if a or r:
            parts.append(_delta_text(a, r, 0, f"{noun}s"))
    for key in ("contact_profile", "relocation", "filename", "photo", "extra", "layout"):
        if old.get(key) != new.get(key):
            parts.append("Other details changed")
            break
    line = "; ".join(parts) or "No change"
    return line if len(line) <= 120 else line[:119] + "…"
