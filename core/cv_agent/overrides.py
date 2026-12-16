"""core/cv_agent/overrides.py — revision notes become explicit selection overrides (spec 054 addition).

Pure and deterministic: no I/O, no logging, no provider. A note line is turned into one intent from a
closed list (rules first, an injected classifier second), the intent's target words are matched
against the owner's master CV, and the result is a small ``overrides`` dict that ``select_cv``
applies. Nothing here writes CV text, and nothing can name an item that is not in the master:
include and move only ever pick items the master holds (CTO R2). The overrides live in the run
state only and are never written to the master (R3).
"""
from __future__ import annotations

import copy
import json
import re

OPS = ("exclude", "include", "move", "shorten_profile", "shorten_title", "other")
LINE_CHARS = 100          # one rendered line of the profile, stated limit per line (R4)
EM_DASH = "—"

_STOP = frozenset("""
the a an my of from at in on to for and or with about back it its this that please
cv resume résumé experience experiences role roles job jobs position positions work section
bullet bullets point points line lines competency competencies skill skills item items
le la les l un une des du de d mon ma mes sur dans au aux et ou avec poste postes expérience
expériences compétence compétences puce puces ligne lignes
""".split())

_EXCLUDE = r"remove|delete|drop|exclude|omit|leave out|take out|get rid of|supprim\w*|retire\w*|enl[eè]ve\w*|enlever|omets|omettre|exclure|exclus"
_INCLUDE = r"add|include|restore|put back|bring back|ajout\w*|inclure|inclus|remets|remettre"
_MOVE = r"move|put|place|reorder|d[ée]plac\w*|mets|monte|remonte"
_SHORTEN = r"shorten|shorter|trim|reduce|cut down|condense|raccourci\w*|r[ée]duis\w*|plus court|plus courte"
_PROFILE = r"profile|summary|description|profil|r[ée]sum[ée]|pr[ée]sentation"
_TITLE = r"title|headline|titre|sous-titre|subtitle"
_POS = r"first|top|up|down|before|above|after|below|premier|premi[eè]re|haut|bas|avant|apr[eè]s"

_NUMBER = {"one": 1, "un": 1, "une": 1, "two": 2, "deux": 2, "three": 3, "trois": 3, "four": 4, "quatre": 4}


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", (text or "").lower())


def _target_words(text: str) -> str:
    return " ".join(t for t in _tokens(text) if t not in _STOP)


def role_key(role: dict) -> str:
    return f"{role.get('title')}||{role.get('dates')}"


def _is_current(role: dict) -> bool:
    return "present" in (role.get("dates") or "").lower()


# ── parsing: rules ───────────────────────────────────────────────────────────

def _lines_count(text: str):
    m = re.search(r"\b(\d+|one|two|three|four|une?|deux|trois|quatre)\s+(?:short\s+)?(?:line|lines|ligne|lignes)\b", text, re.I)
    if not m:
        return None
    w = m.group(1).lower()
    return int(w) if w.isdigit() else _NUMBER.get(w)


def parse_line(line: str):
    """One note line → an intent dict, or None when no rule matches."""
    low = (line or "").strip().lower()
    if not low:
        return None
    if re.match(r"^(rewrite|reword|rephrase|r[ée][ée]cri\w*)\b", low):
        return {"op": "other", "target": ""}        # a text note for the writer; no classifier call
    if re.search(rf"\b({_SHORTEN})\b", low):
        if re.search(rf"\b({_TITLE})\b", low):
            return {"op": "shorten_title", "target": "title", "lines": None}
        if re.search(rf"\b({_PROFILE})\b", low):
            return {"op": "shorten_profile", "target": "profile", "lines": _lines_count(low)}
    m = re.search(rf"\b({_MOVE})\b\s+(.*)", low)
    if m:
        rest = m.group(2)
        pm = re.search(rf"\b({_POS})\b", rest)
        if pm:
            a, pos, b = rest[:pm.start()], pm.group(1), rest[pm.end():]
            return {"op": "move", "target": _target_words(a), "pos": pos, "ref": _target_words(b)}
    m = re.search(rf"\b({_EXCLUDE})\b\s+(.*)", low)
    if m:
        return {"op": "exclude", "target": _target_words(m.group(2))}
    m = re.search(rf"\b({_INCLUDE})\b\s+(.*)", low)
    if m:
        return {"op": "include", "target": _target_words(m.group(2))}
    return None


def length_limit(intent: dict, prior_len: int) -> int:
    """Explicit character limit for a shorten note: N lines of ``LINE_CHARS``, else 60% of the prior."""
    n = intent.get("lines")
    if n:
        return int(n) * LINE_CHARS
    return max(LINE_CHARS, int(prior_len * 0.6))


def within_limit(text: str, limit: int) -> bool:
    return len(text or "") <= limit


# ── parsing: the closed classifier fallback (R2) ────────────────────────────

def classify_with_llm(lines: list[str], call) -> list:
    """Ask an injected classifier for ops; accept only the closed vocabulary and the owner's own words.

    ``call(lines)`` returns a list (one per line) of ``{"op", "target"}``. Anything else, an op outside
    ``OPS``, an ``other`` op, an empty target, or target words not present in the line, becomes ``None``.
    """
    try:
        raw = call(lines)
    except Exception:  # noqa: BLE001 — a classifier failure leaves the line "not understood"
        return [None] * len(lines)
    if not isinstance(raw, list) or len(raw) != len(lines):
        return [None] * len(lines)
    out = []
    for line, item in zip(lines, raw):
        if not isinstance(item, dict) or item.get("op") not in OPS or item.get("op") == "other":
            out.append(None)
            continue
        target = str(item.get("target") or "").strip()
        words = _tokens(target)
        if item["op"].startswith("shorten"):
            out.append({"op": item["op"], "target": "title" if item["op"].endswith("title") else "profile",
                        "lines": _lines_count(line.lower())})
            continue
        if not words or not set(words) <= set(_tokens(line)):
            out.append(None)
            continue
        out.append({"op": item["op"], "target": " ".join(w for w in words if w not in _STOP)})
    return out


# ── resolution against the master ───────────────────────────────────────────

def _match(target: str, haystacks: list[tuple]) -> list:
    want = set(_tokens(target))
    return [ref for ref, text in haystacks if want and want <= set(_tokens(text))]


def _classes(master: dict, current: dict):
    """Per class: ``(in_cv, in_master_not_cv)`` lists of ``(ref, haystack)`` pairs."""
    cur_roles = {role_key(r): r for r in (current.get("roles") or [])}
    all_roles = list(master.get("roles") or []) + list(master.get("optional_roles") or [])
    roles_in = [(role_key(r), f"{r.get('title')} {r.get('sub')}") for r in cur_roles.values()]
    roles_out = [(role_key(r), f"{r.get('title')} {r.get('sub')}") for r in all_roles if role_key(r) not in cur_roles]

    cur_comp = {c[0] for c in (current.get("competencies") or []) if c}
    comps_in = [(c[0], f"{c[0]} {c[1] if len(c) > 1 else ''}") for c in (current.get("competencies") or []) if c]
    comps_out = [(c[0], f"{c[0]} {c[1] if len(c) > 1 else ''}") for c in (master.get("competencies") or [])
                 if c and c[0] not in cur_comp]

    shown = {(r.get("title"), b) for r in (current.get("roles") or []) for b in (r.get("bullets") or [])}
    b_in = [((r.get("title"), b), f"{r.get('title')} {b}") for r in (current.get("roles") or []) for b in (r.get("bullets") or [])]
    b_out = []
    opt = master.get("optional_bullets") or {}
    for r in master.get("roles") or []:
        for b in list(r.get("bullets") or []) + list(opt.get(r.get("title")) or []):
            if (r.get("title"), b) not in shown and r.get("title") in {x.get("title") for x in (current.get("roles") or [])}:
                b_out.append(((r.get("title"), b), f"{r.get('title')} {b}"))
    return (roles_in, roles_out), (comps_in, comps_out), (b_in, b_out)


def _label(kind: str, ref) -> str:
    if kind == "role":
        return str(ref).split("||")[0]
    if kind == "bullet":
        return f"{ref[0]}: {str(ref[1])[:40]}"
    return str(ref)


def _done(status, overrides, reason="", candidates=None):
    return {"status": status, "reason": reason, "candidates": candidates or [], "overrides": overrides}


def _add(o: dict, key: str, value) -> None:
    lst = list(o.get(key) or [])
    if value not in lst:
        lst.append(value)
    o[key] = lst


def _drop(o: dict, key: str, value) -> bool:
    lst = list(o.get(key) or [])
    if value in lst:
        lst.remove(value)
        if lst:
            o[key] = lst
        else:
            o.pop(key, None)
        return True
    return False


def apply_line(line: str, master: dict, current: dict, overrides: dict | None, intent: dict | None = None) -> dict:
    """Resolve one note line. Returns ``{status, reason, candidates, overrides}``; never raises.

    ``status``: ``applied`` | ``not_applied`` | ``ambiguous`` | ``not_found`` | ``not_understood`` | ``text``
    (``text`` = a shorten intent, handled by the writer step with an explicit limit; ``intent`` is returned).
    """
    o = copy.deepcopy(overrides or {})
    intent = intent or parse_line(line)
    if intent is None:
        return _done("not_understood", o, "I could not tell what to change.")
    op = intent["op"]
    if op in ("shorten_profile", "shorten_title"):
        return {**_done("text", o), "intent": intent}
    if op == "other":
        return _done("not_understood", o, "I could not tell what to change.")

    (r_in, r_out), (c_in, c_out), (b_in, b_out) = _classes(master, current)
    target = intent.get("target") or ""
    if not target:
        return _done("not_understood", o, "Say what to change, for example the company or the competency name.")

    if op == "exclude":
        pools = (("role", r_in), ("competency", c_in), ("bullet", b_in))
    elif op == "include":
        pools = (("role", r_out + r_in), ("competency", c_out + c_in), ("bullet", b_out + b_in))
    else:  # move: roles and competencies only
        pools = (("role", r_in), ("competency", c_in))

    for kind, pool in pools:
        hits = _match(target, pool)
        if not hits:
            continue
        if len(hits) > 1:
            return _done("ambiguous", o, "More than one item matches.", [_label(kind, h) for h in hits][:6])
        ref = hits[0]
        if op == "exclude":
            return _exclude(kind, ref, o, current)
        if op == "include":
            return _include(kind, ref, o, current, r_in, c_in, b_in)
        return _move(kind, ref, intent, o, current, r_in, c_in)
    return _done("not_found", o, "Nothing in your master CV matches those words.")


def _exclude(kind, ref, o, current):
    if kind == "role":
        roles = current.get("roles") or []
        if roles and role_key(roles[0]) == ref:
            return _done("not_applied", o, "The current role must stay on the CV.")
        _drop(o, "include_roles", ref)
        _add(o, "exclude_roles", ref)
    elif kind == "competency":
        _drop(o, "include_competencies", ref)
        _add(o, "exclude_competencies", ref)
    else:
        _drop(o, "include_bullets", [ref[0], ref[1]])
        _add(o, "exclude_bullets", ref[1])
    return _done("applied", o)


def _include(kind, ref, o, current, r_in, c_in, b_in):
    if kind == "role":
        if any(ref == k for k, _ in r_in):
            return _done("not_applied", o, "It is already on the CV.")
        if not _drop(o, "exclude_roles", ref):
            _add(o, "include_roles", ref)
    elif kind == "competency":
        if any(ref == k for k, _ in c_in):
            return _done("not_applied", o, "It is already on the CV.")
        if not _drop(o, "exclude_competencies", ref):
            _add(o, "include_competencies", ref)
    else:
        if any(ref == k for k, _ in b_in):
            return _done("not_applied", o, "It is already on the CV.")
        if not _drop(o, "exclude_bullets", ref[1]):
            _add(o, "include_bullets", [ref[0], ref[1]])
    return _done("applied", o)


def _move(kind, ref, intent, o, current, r_in, c_in):
    pos = (intent.get("pos") or "first").lower()
    items = [k for k, _ in (r_in if kind == "role" else c_in)]
    order = [k for k in (o.get("role_order" if kind == "role" else "competency_order") or []) if k in items]
    order += [k for k in items if k not in order]
    i = order.index(ref)
    cur_first = role_key((current.get("roles") or [{}])[0]) if kind == "role" else None
    if pos in ("first", "top", "premier", "première", "premiere", "haut"):
        new = [ref] + [k for k in order if k != ref]
        if kind == "role" and cur_first and order and order[0] == cur_first and cur_first != ref:
            new = [cur_first, ref] + [k for k in order if k not in (ref, cur_first)]
    elif pos in ("up", "down", "bas"):
        j = i - 1 if pos == "up" else i + 1
        if j < 0 or j >= len(order):
            return _done("not_applied", o, "It cannot move further.")
        if kind == "role" and cur_first and (order[j] == cur_first or ref == cur_first):
            return _done("not_applied", o, "The current role must stay first.")
        new = list(order)
        new[i], new[j] = new[j], new[i]
    else:  # before / above / after / below another item
        other = _match(intent.get("ref") or "", [(k, t) for k, t in (r_in if kind == "role" else c_in)])
        if len(other) != 1:
            return _done("not_found", o, "I could not tell which item to move it next to.")
        o2 = other[0]
        before = pos in ("before", "above", "avant", "haut")
        if kind == "role" and before and o2 == cur_first:
            return _done("not_applied", o, "The current role must stay first.")
        if kind == "role" and ref == cur_first:
            return _done("not_applied", o, "The current role must stay first.")
        rest = [k for k in order if k != ref]
        j = rest.index(o2)
        rest.insert(j if before else j + 1, ref)
        new = rest
    o["role_order" if kind == "role" else "competency_order"] = new
    return _done("applied", o)


# ── applying overrides to a selected CV ─────────────────────────────────────

def apply_overrides(cv_content: dict, master: dict, o: dict) -> dict:
    """Apply ``o`` to a freshly selected ``cv_content``. Only master items can ever be added."""
    cv = cv_content
    all_roles = list(master.get("roles") or []) + list(master.get("optional_roles") or [])

    drop_roles = set(o.get("exclude_roles") or [])
    cv["roles"] = [r for r in cv["roles"] if role_key(r) not in drop_roles]
    have = {role_key(r) for r in cv["roles"]}
    for key in o.get("include_roles") or []:
        src = next((r for r in all_roles if role_key(r) == key), None)
        if src is not None and key not in have:
            cv["roles"].append({"title": src.get("title"), "dates": src.get("dates"), "sub": src.get("sub"),
                                "bullets": list(src.get("bullets") or [])})
            have.add(key)

    drop_b = set(o.get("exclude_bullets") or [])
    if drop_b:
        for r in cv["roles"]:
            r["bullets"] = [b for b in r["bullets"] if b not in drop_b]
    opt = master.get("optional_bullets") or {}
    for title, text in o.get("include_bullets") or []:
        pool = []
        for r in all_roles:
            if r.get("title") == title:
                pool += list(r.get("bullets") or [])
        pool += list(opt.get(title) or [])
        if text in pool:
            for r in cv["roles"]:
                if r.get("title") == title and text not in r["bullets"]:
                    r["bullets"].append(text)

    drop_c = set(o.get("exclude_competencies") or [])
    cv["competencies"] = [c for c in cv["competencies"] if c[0] not in drop_c]
    have_c = {c[0] for c in cv["competencies"]}
    for label in o.get("include_competencies") or []:
        src = next((c for c in (master.get("competencies") or []) if c and c[0] == label), None)
        if src is not None and label not in have_c:
            cv["competencies"].append(list(src))
            have_c.add(label)

    if o.get("competency_order"):
        rank = {k: i for i, k in enumerate(o["competency_order"])}
        cv["competencies"].sort(key=lambda c: rank.get(c[0], len(rank)))
    if o.get("role_order"):
        rank = {k: i for i, k in enumerate(o["role_order"])}
        cv["roles"].sort(key=lambda r: rank.get(role_key(r), len(rank)))
        cv["roles"].sort(key=lambda r: 0 if _is_current(r) else 1)   # the current-role-first invariant
    return cv


# ── text hygiene (R5) ───────────────────────────────────────────────────────

def scrub_text(text: str, sep: str = ", ") -> str:
    """No em dash in LLM-written text: ``a — b`` and ``a—b`` become ``a{sep}b``. En dashes are untouched."""
    return re.sub(rf"\s*{EM_DASH}\s*", sep, text or "")
