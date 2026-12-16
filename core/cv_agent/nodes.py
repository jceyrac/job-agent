"""nodes.py — the CV agent's node functions (spec 029, FR-017).

Each function below is a LangGraph node: it reads from ``CVAgentState``, does its
job, and writes a **partial** state dict back (LangGraph merges it, honouring the
``revision_count`` reducer). Node naming matches the fixed pipeline in
``contracts/node-io-contract.md``:

    resolve_reference → refresh_context → extract_requirements → analyze_and_plan
      → analysis_gate ─(abort)─► mark_skipped ─► END
      → tailor_cv → draft_cover_letter → draft_recruiter_message → self_critique
      → render → publish → approval_gate ─(approve)─► file_and_record ─► END

"det" nodes make no LLM call; "llm" nodes make exactly one ``llm.call``; the two
"gate" nodes pause the graph via ``langgraph.types.interrupt()`` (the CLI resumes
them with ``Command(resume=...)``). This file is deliberately comment-heavy: it is
the project's first real LangGraph agent and the reusable foundation for future
human-validated agents.
"""

import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup
from langgraph.types import interrupt

from core import llm
from core.models import JobPosting, posting_from_dict
from core.paths import CV_PIPELINE_DIR
from core.geo_ch import compute_contact_profile

from core.cv_agent import api_client as api
from core.cv_agent import overrides as ov_mod
from core.cv_agent.prompts import (
    ANALYZE_AND_PLAN_PROMPT,
    DRAFT_COVER_LETTER_PROMPT,
    DRAFT_RECRUITER_MESSAGE_PROMPT,
    EXTRACT_REQUIREMENTS_PROMPT,
    JOB_CONTEXT,
    MASTER_ANCHOR,
    SELF_CRITIQUE_PROMPT,
    NOTE_INTENT_PROMPT,
    TAILOR_CV_PROMPT,
)
from core.cv_agent.nextcloud_publish import publish_application
from core.cv_agent.renderer import default_output_root, load_master, pin_master, render_documents
from core.cv_agent.lint import retryable_failures, run_lint
from core.cv_agent.notes import (
    cv_blob,
    extract_quoted_spans,
    note_status,
    removed_phrase,
    span_in_cv,
    split_notes,
)
from core.cv_agent.review import diff_cv, write_review
from core.cv_agent.select import select_cv

REVISION_LIMIT = 3  # hard integer bound on the revise loop (FR-010 / FR-012)


# ── small helpers ───────────────────────────────────────────────────────────

def _progress(msg: str) -> None:
    """Human-facing progress line to stderr (keeps stdout's result line clean).

    The slow LLM/render steps are otherwise silent, which reads as a hang — this
    tells the user the agent is still working, not stuck.
    """
    print(f"cv_agent: {msg}", file=sys.stderr, flush=True)


def _slugify(text: str) -> str:
    """ASCII slug for a company/title, e.g. "Ceffu" "Senior PM" → "ceffu-senior-pm"."""
    s = unicodedata.normalize("NFKD", text or "")
    s = s.encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s[:80] or "job"


def _parse_json(raw: str) -> dict:
    """Parse an LLM JSON payload defensively (strip fences, tolerate prose)."""
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            try:
                data = json.loads(m.group(0))
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}
        return {}


def _job_context_str(job: dict, description_text: str) -> str:
    """Assemble the job context block fed to every LLM node's user message."""
    parts = []
    for label, key in (
        ("Title", "title"), ("Company", "company"), ("Location", "location"),
        ("Work mode", "work_mode"), ("Geo zone", "geo_zone"),
        ("Company country", "company_country"), ("Industry", "industry_sector"),
    ):
        if job.get(key):
            parts.append(f"{label}: {job[key]}")
    desc = (description_text or job.get("description") or job.get("summary") or "").strip()
    if desc:
        parts.append(f"Description:\n{desc[:4000]}")
    return "\n".join(parts)


def _detect_entry_kind(reference: str) -> str:
    """Classify the CLI's ``reference`` as an id / url / paste entry.

    A 20-char lowercase-hex string is *always* an id — whether or not it exists
    locally. If it isn't found, ``resolve_reference`` raises a clear error
    instead of silently treating the hex as pasted posting text (a footgun when
    the job only exists on the Live server's DB, not the dev DB).
    """
    if reference.startswith(("http://", "https://")):
        return "url"
    if re.fullmatch(r"[0-9a-f]{20}", reference):
        return "id"
    return "paste"


def _fetch_url_job(url: str) -> JobPosting:
    """Best-effort fetch + HTML→text for a live URL (deterministic, no LLM).

    Quality is best-effort per the spec ("no per-URL scraping reliability is
    promised"); structured fields are filled later by the scorer's extractor.
    """
    resp = httpx.get(url, follow_redirects=True, timeout=25.0)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")

    title = None
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        title = (og_title["content"] or "").strip() or title

    company = ""
    og_site = soup.find("meta", property="og:site_name")
    if og_site and og_site.get("content"):
        company = og_site["content"].strip()
    if not company:
        company = urlparse(url).netloc

    for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()

    # Fail-loud on closed boards / login walls: warn, don't block — the human can
    # correct Company/Title at Gate 1 or switch to --paste (research: closed boards).
    host = (urlparse(url).netloc or "").lower()
    closed_host = any(h in host for h in ("linkedin.com", "indeed.", "glassdoor."))
    lowered = text.lower()
    login_wall = len(text) < 200 or "sign in" in lowered or "join now" in lowered
    if closed_host or login_wall:
        print(
            "cv_agent:   warning: closed board — fetched text is likely a login "
            "wall; prefer --paste, or correct Company/Title at Gate 1.",
            file=sys.stderr, flush=True,
        )

    return JobPosting(
        source="manual", title=title or "Untitled role", company=company or "",
        location="", url=url, description=text[:3000],
    )


def _persist_and_populate(job: JobPosting, profile_id: str, kind: str) -> dict:
    """Submit + score a fresh posting **through the server**, then read it back.

    The agent never scores (FR-002/FR-003, Constitution §I): it submits the raw
    posting, enqueues a ``score_job`` task, waits for the server to finish, and
    reads the extracted job + score from ``GET /v1/me/jobs/{id}`` — the same
    ``extract_one``/``score_one`` path the batch pipeline runs.
    """
    _progress("Submitting the posting and requesting a server-side score…")
    created = api.submit_job({
        "title": job.title or "",
        "company": job.company or "",
        "url": job.url or None,
        "location": job.location or None,
        "description": job.description or None,
        "source": job.source or "manual",
    })
    job_id = created["job_id"]
    task = api.enqueue_score_job(job_id, profile_id)
    _wait_for_task(task["id"])

    detail = api.get_job(job_id)
    row = detail["job"]
    score = _score_for_profile(detail.get("scores") or [], profile_id)
    out_job = posting_from_dict(row).to_json()
    return {
        "entry_kind": kind,
        "job": out_job,
        "job_id": job_id,
        "description_text": (row.get("description") or "") or (row.get("summary") or ""),
        "score": score["score"] if score else None,
        "score_reason": score["reason"] if score else None,
    }


# ── bounded wait on the score_job task ──────────────────────────────────────

_SCORE_POLL_INTERVAL = 2.0   # seconds between polls
_SCORE_MAX_WAIT = 660.0      # > the 10-min score_job timeout, so we don't race it
_TERMINAL_TASK_STATUSES = {"succeeded", "failed", "cancelled"}


def _score_for_profile(scores: list, profile_id: str) -> dict | None:
    """Pick the user-scoped score for ``profile_id`` out of a ``Score`` list."""
    for s in scores or []:
        if s.get("profile_id") == profile_id:
            return s
    return None


def _wait_for_task(task_id: str) -> dict:
    """Poll the ``score_job`` task until terminal; raise on failure or timeout.

    The server runs the task in its worker container; the agent only *follows* it
    (spec 043). A non-succeeded terminal status or an over-long wait raises an
    ``ApiError`` that the CLI turns into a clean non-zero exit.
    """
    deadline = time.monotonic() + _SCORE_MAX_WAIT
    while True:
        task = api.get_task(task_id)
        status = task.get("status")
        if status in _TERMINAL_TASK_STATUSES:
            if status != "succeeded":
                err = task.get("error") or status
                raise api.ApiError(
                    f"score_job task {task_id} finished with status {status}: {err}"
                )
            return task
        if time.monotonic() >= deadline:
            raise api.ApiError(
                f"score_job task {task_id} did not finish within {_SCORE_MAX_WAIT:.0f}s"
            )
        time.sleep(_SCORE_POLL_INTERVAL)


# ── node 1: resolve_reference ──────────────────────────────────────────────

def resolve_reference(state: dict) -> dict:
    """Resolve ``reference`` (job_id | url | paste) into a JobPosting-shaped state.

    Reads: ``reference``, ``profile_id``, ``contact_override``, ``country_override``.
    Writes: ``entry_kind``, ``job``, ``job_id``, ``description_text``,
            ``score``, ``score_reason``, ``proposed_profile``,
            ``contact_profile_source``, ``contact_profile_flag``.

    The contact profile is computed **here**, deterministically (Constitution §IV,
    spec 038) — never by ``analyze_and_plan``/the LLM.
    """
    reference = state["reference"]
    profile_id = state.get("profile_id")
    kind = _detect_entry_kind(reference)

    if kind == "id":
        detail = api.get_job(reference)
        row = detail["job"]
        job = posting_from_dict(row)
        score = _score_for_profile(detail.get("scores") or [], profile_id)
        out = {
            "entry_kind": "id",
            "job": job.to_json(),
            "job_id": job.id,
            "description_text": (row.get("description") or "") or (row.get("summary") or ""),
            "score": score["score"] if score else None,
            "score_reason": score["reason"] if score else None,
        }
    elif kind == "url":
        out = _persist_and_populate(_fetch_url_job(reference), profile_id, "url")
    else:
        # paste: the reference *is* the posting text (from stdin). Title/company are
        # seeded by the CLI (--title/--company, or an up-front prompt) because they
        # drive job_id and the output folder — never LLM-extracted (Constitution §IV).
        job = JobPosting(
            source="paste",
            title=(state.get("job_title") or "").strip(),
            company=(state.get("job_company") or "").strip(),
            location="", url="", description=reference[:3000],
        )
        out = _persist_and_populate(job, profile_id, "paste")

    # Deterministic contact profile (Constitution §IV / spec 038): --contact →
    # --country → jobs.country_code (id) → location detector → french.
    profile, source, flag = compute_contact_profile(
        out["entry_kind"], out["job"],
        state.get("contact_override"), state.get("country_override"),
    )
    out["proposed_profile"] = profile
    out["contact_profile_source"] = source
    out["contact_profile_flag"] = flag
    out.update(_pin_master(state))
    return out


def _pin_master(state: dict) -> dict:
    """Pin the master CV for the whole run (spec 052): one fetch, version kept in state.

    ``None`` in ``file`` mode. A resumed run re-uses the version already in state.
    """
    return {"master_version": pin_master(state.get("master_version"))}


# ── node 2: refresh_context (optional, deterministic) ──────────────────────

def refresh_context(state: dict) -> dict:
    """Optionally re-fetch a known URL when the stored description is too thin.

    State-only: never writes the DB. No LLM, and a fetch failure is swallowed so
    the pipeline degrades gracefully (FR-018 / Constitution §IX).
    """
    desc = (state.get("description_text") or "").strip()
    url = (state.get("job") or {}).get("url")
    if len(desc) >= 300 or not url:
        return {}
    try:
        resp = httpx.get(url, follow_redirects=True, timeout=25.0)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")
        for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
            tag.decompose()
        text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
        if text:
            return {"description_text": text[:4000]}
    except Exception:
        pass
    return {}


# ── node 3: extract_requirements (llm) ─────────────────────────────────────

def extract_requirements(state: dict) -> dict:
    """Extract the posting's requirements / keywords / contact (FR-005).

    Reads: ``job``, ``description_text``.
    Writes: ``requirements``, ``letter_required``, ``recruiter_contact``.
    """
    _progress("Extracting requirements…")
    job = state.get("job") or {}
    context = _job_context_str(job, state.get("description_text", ""))
    raw = llm.call(
        [
            {"role": "system", "content": EXTRACT_REQUIREMENTS_PROMPT},
            {"role": "user", "content": JOB_CONTEXT.format(context=context)},
        ],
        json_mode=True, max_tokens=600,
    )
    data = _parse_json(raw)
    requirements = {
        "critical_requirements": data.get("critical_requirements", []),
        "ats_keywords": data.get("ats_keywords", []),
        "letter_required": bool(data.get("letter_required", False)),
        "message_required": bool(data.get("message_required", False)),
        "recruiter_contact": data.get("recruiter_contact"),
    }
    return {
        "requirements": requirements,
        "letter_required": requirements["letter_required"],
        "recruiter_contact": requirements["recruiter_contact"] or None,
    }


# ── node 4: analyze_and_plan (llm) ─────────────────────────────────────────

def analyze_and_plan(state: dict) -> dict:
    """Produce the fit recap + angle only (FR-006).

    Reads the stored ``score`` / ``score_reason`` only — it **never emits a
    score** (the scorer is the sole fit judge, Constitution §I), and it no
    longer proposes the contact profile (that is deterministic in
    ``resolve_reference`` — Constitution §IV, spec 038).
    Writes: ``fit_analysis``.
    """
    _progress("Analyzing fit & planning the angle…")
    job = state.get("job") or {}
    context = _job_context_str(job, state.get("description_text", ""))
    user = (
        f"{JOB_CONTEXT.format(context=context)}\n\n"
        f"Score from scorer: {state.get('score')}\n"
        f"Stored score reason: {state.get('score_reason') or ''}\n"
        f"Extracted requirements: {json.dumps(state.get('requirements') or {}, ensure_ascii=False)}\n"
    )
    raw = llm.call(
        [
            {"role": "system", "content": ANALYZE_AND_PLAN_PROMPT},
            {"role": "user", "content": user},
        ],
        json_mode=True, max_tokens=800,
    )
    data = _parse_json(raw)

    fit_analysis = {
        "fit_recap": data.get("fit_recap", ""),
        "angle": data.get("angle", ""),
        "gaps": data.get("gaps", []),
    }
    return {"fit_analysis": fit_analysis}


# ── node 5: analysis_gate (gate) ───────────────────────────────────────────

def analysis_gate(state: dict) -> dict:
    """First human-in-the-loop gate (FR-007). Pauses the graph.

    ``interrupt(payload)`` suspends mid-node; the CLI renders ``payload``, prompts
    the user, and resumes with ``Command(resume=<decision>)`` whose value is
    returned here. ``decision`` ∈ {"proceed", "abort"}; "adjust" is "proceed" plus
    ``user_directives``, an optional ``proposed_profile`` override, and optional
    ``company``/``title`` overrides (closed-board correction). The payload also
    surfaces ``job_title``/``job_company`` so the CLI can require them when empty
    (``--paste`` entries start with both blank — the scorer never fills them).
    """
    job = state.get("job") or {}
    payload = {
        "score": state.get("score"),
        "score_reason": state.get("score_reason"),
        "fit_analysis": state.get("fit_analysis"),
        "proposed_profile": state.get("proposed_profile"),
        "contact_profile_source": state.get("contact_profile_source"),
        "contact_profile_flag": state.get("contact_profile_flag"),
        "job_title": job.get("title"),
        "job_company": job.get("company"),
    }
    decision = interrupt(payload)
    if not isinstance(decision, dict):
        decision = {"decision": decision or "proceed"}

    out = {
        "decision": decision.get("decision", "proceed"),
        "user_directives": decision.get("user_directives", "") or "",
        "title_override": (decision.get("title_override") or "").strip(),
    }
    override = decision.get("proposed_profile")
    if override in ("swiss", "french"):
        out["proposed_profile"] = override
        out["contact_profile_source"] = "explicit"
        out["contact_profile_flag"] = None
    # Company/Title overrides (closed-board correction): patch the job so the slug,
    # render folder, and the LLM context all see the corrected values downstream.
    patches = {
        k: v.strip() for k, v in (
            ("company", decision.get("company") or ""),
            ("title", decision.get("title") or ""),
        ) if v and v.strip()
    }
    if patches:
        out["job"] = {**job, **patches}
    return out


# ── node 6: mark_skipped (deterministic) ───────────────────────────────────

def mark_skipped(state: dict) -> dict:
    """Abort at analysis_gate → archive the job (FR-007, research §7)."""
    api.set_status(state["job_id"], "archived", notes="cv_agent: skipped at analysis_gate")
    return {}


# ── node 7: tailor_cv (llm) ────────────────────────────────────────────────

def _classify_call(lines: list[str]):
    """The closed classifier: one small JSON call, op from a fixed list, target words from the line."""
    raw = llm.call(
        [{"role": "system", "content": NOTE_INTENT_PROMPT},
         {"role": "user", "content": json.dumps(lines, ensure_ascii=False)}],
        json_mode=True, max_tokens=400,
    )
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return data.get("items") if isinstance(data, dict) else data


def _resolve_revision_notes(note_items, master, current, ovr):
    """Resolve every fresh reject note; returns ``(note_items, overrides, text_intents)``.

    A note is fresh when it came from the owner (``source == "reject"``) and has no ``result`` yet.
    ``text_intents`` maps a note text to its shorten intent for the writer step.
    """
    fresh = [i for i in note_items if i.get("source") == "reject" and "result" not in i]
    if not fresh:
        return note_items, ovr, {}
    intents = {i["text"]: ov_mod.parse_line(i["text"]) for i in fresh}
    missing = [t for t, it in intents.items() if it is None]
    if missing:
        for t, it in zip(missing, ov_mod.classify_with_llm(missing, _classify_call)):
            intents[t] = it
    text_intents, out = {}, []
    for item in note_items:
        if item not in fresh:
            out.append(item)
            continue
        r = ov_mod.apply_line(item["text"], master, current, ovr, intents.get(item["text"]))
        if r["status"] == "text":
            text_intents[item["text"]] = r["intent"]
            out.append({**item, "status": "open"})
        elif r["status"] == "not_understood":
            out.append({**item, "status": "open"})     # text-only: the writer sees it, the verifier reports it
        else:
            ovr = r["overrides"]
            out.append({**item, "status": r["status"], "result": {"status": r["status"], "reason": r["reason"],
                                                                  "candidates": r["candidates"]}})
    return out, ovr, text_intents


def _text_limits(ovr, text_intents, prior):
    limits = dict((ovr.get("limits") or {}))
    for intent in text_intents.values():
        field = "title" if intent["op"] == "shorten_title" else "profile"
        limits[field] = ov_mod.length_limit(intent, len(prior.get(field) or ""))
    return limits


def _settle_text_notes(note_items, text_intents, written, limits):
    """Shorten notes end ``applied`` when the written text is within its limit, else ``not_applied``."""
    out = []
    for item in note_items:
        intent = text_intents.get(item.get("text"))
        if intent is None:
            out.append(item)
            continue
        field = "title" if intent["op"] == "shorten_title" else "profile"
        n = limits[field]
        if ov_mod.within_limit(written[field], n):
            res = {"status": "applied", "reason": ""}
        else:
            res = {"status": "not_applied",
                   "reason": f"The {field} is {len(written[field])} characters, over the limit of {n}."}
        out.append({**item, "status": res["status"], "result": res})
    return out


def tailor_cv(state: dict) -> dict:
    """Select factual sections deterministically + LLM-write title/profile (US9).

    The factual sections (roles/bullets/competencies/education/languages/interests)
    are selected verbatim from the master by ``select_cv`` — the LLM never writes
    them. The LLM writes only ``title`` + ``profile``, from the selected content.
    Revision mode (US1) = any pass with a prior ``cv_content``: only title/profile
    regenerate, and note overrides act on the selection (US9-6).
    """
    _progress("Selecting CV content + writing title/profile (LLM)…")
    job = state.get("job") or {}
    context = _job_context_str(job, state.get("description_text", ""))
    master = load_master(state.get("master_version"))
    requirements = state.get("requirements") or {}
    fit_analysis = state.get("fit_analysis") or {}
    note_items = state.get("note_items") or []
    prior = state.get("cv_content")

    # spec 054: revision notes become explicit overrides (rules, then a closed classifier); every note
    # ends with a status the owner can read. Facts only: nothing outside the master can be selected.
    ovr = dict(state.get("overrides") or {})
    note_items, ovr, text_intents = _resolve_revision_notes(note_items, master, prior or {}, ovr)
    selected, selection = select_cv(master, requirements, note_items, overrides=ovr or None)

    user = (
        f"{JOB_CONTEXT.format(context=context)}\n\n"
        f"Requirements: {json.dumps(requirements, ensure_ascii=False)}\n"
        f"Fit plan: {json.dumps(fit_analysis, ensure_ascii=False)}\n"
        f"Selected CV content (verbatim — do not change):\n{json.dumps(selected, ensure_ascii=False)}\n"
    )
    if state.get("user_directives"):
        user += f"User directives: {state['user_directives']}\n"
    open_notes = [n["text"] for n in note_items if n.get("status") == "open"]
    if open_notes:
        user += "Open notes:\n" + "\n".join(f"- {n}" for n in open_notes) + "\n"
    if prior:
        user += "REVISION MODE: change only the title/profile to address the open notes.\n"
    limits = _text_limits(ovr, text_intents, prior or {})
    for field, n in limits.items():
        user += (f"LIMIT (owner request, overrides the sentence count): the {field} MUST be at most {n} "
                 f"characters (about {max(1, round(n / ov_mod.LINE_CHARS))} line(s)).\n")

    def _write(extra: str = "") -> dict:
        raw = llm.call(
            [
                {"role": "system", "content": TAILOR_CV_PROMPT},
                {"role": "user", "content": user + extra},
            ],
            json_mode=True, max_tokens=1000,
        )
        return _parse_json(raw) or {}

    data = _write()
    over = {f: len((data.get(f) or "")) for f, n in limits.items() if not ov_mod.within_limit(data.get(f) or "", n)}
    if over:  # one retry with the overshoot named (R4)
        data = _write("".join(f"Your {f} was {c} characters, over the limit of {limits[f]}. Rewrite it in at most {int(limits[f] * 0.85)} characters (a margin under the limit).\n" for f, c in over.items())) or data
    title = ov_mod.scrub_text(data.get("title") or master.get("title"), " | ")
    profile = ov_mod.scrub_text(data.get("profile") or master.get("profile"), ", ")   # R5: deterministic, never shipped
    note_items = _settle_text_notes(note_items, text_intents, {"title": title, "profile": profile}, limits)
    if limits:
        ovr["limits"] = {**(ovr.get("limits") or {}), **limits}

    cv_content = {"title": title, "profile": profile, **selected}

    slug = _slugify(job.get("title") or "job")
    out = {"cv_content": cv_content, "slug": slug, "revision_count": 1,
           "selection": selection}
    if ovr:
        out["overrides"] = ovr
    if note_items != (state.get("note_items") or []):
        out["note_items"] = note_items
    if prior:
        out["revision_diff"] = diff_cv(prior, cv_content)
    return out


# ── node 8: draft_cover_letter (llm, conditional) ──────────────────────────

def draft_cover_letter(state: dict) -> dict:
    """Draft a cover letter only when required or forced with --letter (FR-008)."""
    if not (state.get("letter_required") or state.get("force_letter")):
        return {"cover_letter": None}
    _progress("Drafting cover letter…")

    job = state.get("job") or {}
    context = _job_context_str(job, state.get("description_text", ""))
    user = (
        f"{JOB_CONTEXT.format(context=context)}\n\n"
        f"Requirements: {json.dumps(state.get('requirements') or {}, ensure_ascii=False)}\n"
        f"Fit plan: {json.dumps(state.get('fit_analysis') or {}, ensure_ascii=False)}\n"
    )
    if state.get("user_directives"):
        user += f"User directives: {state['user_directives']}\n"
    raw = llm.call(
        [
            {"role": "system", "content": DRAFT_COVER_LETTER_PROMPT},
            {"role": "user", "content": user},
        ],
        json_mode=True, max_tokens=1000,
    )
    return {"cover_letter": _parse_json(raw).get("cover_letter", "") or None}


# ── node 9: draft_recruiter_message (llm, conditional) ─────────────────────

def draft_recruiter_message(state: dict) -> dict:
    """Draft an outreach message only when a recruiter contact is named (FR-008)."""
    contact = state.get("recruiter_contact") or {}
    if not any(contact.get(k) for k in ("name", "email", "linkedin_url")):
        return {"recruiter_message": None}
    _progress("Drafting recruiter message…")

    job = state.get("job") or {}
    context = _job_context_str(job, state.get("description_text", ""))
    user = (
        f"{JOB_CONTEXT.format(context=context)}\n\n"
        f"Contact: {json.dumps(contact, ensure_ascii=False)}\n"
        f"Fit plan: {json.dumps(state.get('fit_analysis') or {}, ensure_ascii=False)}\n"
    )
    raw = llm.call(
        [
            {"role": "system", "content": DRAFT_RECRUITER_MESSAGE_PROMPT},
            {"role": "user", "content": user},
        ],
        json_mode=True, max_tokens=600,
    )
    return {"recruiter_message": _parse_json(raw).get("recruiter_message", "") or None}


# ── node 10: self_critique (llm) ───────────────────────────────────────────

def self_critique(state: dict) -> dict:
    """Review coverage/keywords/factuality vs the master (FR-010).

    A non-empty ``factuality_violations`` list forces a revise regardless of the
    model's ``needs_revision`` flag — factual integrity is the hard constraint.
    """
    _progress("Self-critique pass…")
    master = load_master(state.get("master_version"))
    user = (
        f"Requirements: {json.dumps(state.get('requirements') or {}, ensure_ascii=False)}\n"
        f"Tailored CV: {json.dumps(state.get('cv_content') or {}, ensure_ascii=False)}\n"
        f"Cover letter: {state.get('cover_letter') or '(none)'}\n"
        f"Recruiter message: {state.get('recruiter_message') or '(none)'}\n\n"
        + MASTER_ANCHOR.format(master_json=json.dumps(master, ensure_ascii=False))
    )
    raw = llm.call(
        [
            {"role": "system", "content": SELF_CRITIQUE_PROMPT},
            {"role": "user", "content": user},
        ],
        json_mode=True, max_tokens=1200,
    )
    data = _parse_json(raw)
    critique = {
        "needs_revision": bool(data.get("needs_revision", False)),
        "notes": data.get("notes", []),
        "coverage": data.get("coverage", []),
        "factuality_violations": data.get("factuality_violations", []),
    }
    needs_revision = critique["needs_revision"] or bool(critique["factuality_violations"])

    # spec 036b US4b: turn quoted factuality_violations spans into checklist items
    # (source "critique"), gated on a verbatim-after-normalisation CV match (Q11).
    cv_text = cv_blob(state.get("cv_content") or {})
    existing = {n.get("text") for n in (state.get("note_items") or [])}
    new_items = []
    for entry in critique["factuality_violations"] or []:
        for span in extract_quoted_spans(str(entry)):
            if span_in_cv(span, cv_text):
                item = {"text": f'remove "{span}"', "status": "open", "source": "critique"}
            else:
                item = {"text": span, "status": "unverified", "source": "critique"}
            if item["text"] not in existing:
                new_items.append(item)
                existing.add(item["text"])

    out = {"critique": critique, "needs_revision": needs_revision}
    if new_items:
        out["note_items"] = (state.get("note_items") or []) + new_items
    return out


# ── node 11: render (deterministic) ────────────────────────────────────────

def render(state: dict) -> dict:
    """Delegate to the deterministic renderer (FR-011)."""
    _progress("Rendering documents (.docx + .pdf)…")
    # Neutral local working dir, overridable per host: CV_OUTPUT_DIR env →
    # default. (The DB-backed `cv.output_dir` is gone with the API migration —
    # this is a Mac-side rendering setting, not shared data, spec 044 R7.)
    output_root = os.environ.get("CV_OUTPUT_DIR") or default_output_root()
    return {
        "output_paths": render_documents(
            state.get("cv_content") or {},
            state.get("proposed_profile"),
            state.get("slug") or "job",
            state.get("job") or {},
            output_root,
            title_override=state.get("title_override") or "",
            master_version=state.get("master_version"),
        )
    }


# ── node 12: lint (deterministic) ──────────────────────────────────────────

def _load_lint_allowlist() -> dict:
    """Personal lint allowlist from a sidecar next to the master (clarify Q2).

    The master carries the factual roles/figures, but an *extra* role or number
    the agent may legitimately produce is allowlisted in ``cv_lint_allowlist.json``
    in ``.cv_pipeline/``. It is personal data — never committed. Absent/unknown →
    ``{}`` (the master alone is the allowlist).
    """
    sidecar = os.path.join(CV_PIPELINE_DIR, "cv_lint_allowlist.json")
    if not os.path.isfile(sidecar):
        return {}
    try:
        with open(sidecar, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def lint(state: dict) -> dict:
    """Deterministic zero-LLM lint of the rendered CV (spec 036, US3/FR-008).

    Reads the rendered ``cv_data_<slug>.json`` + PDF from ``output_paths`` and the
    master (the factual source of truth), verifies the note checklist against the
    rendered text (spec 036b US2), runs the pure-Python checks, and writes
    ``lint`` / ``lint_ok``. On a retryable failure it also appends a human-readable
    note to ``refine_notes``. No LLM, no network, no subprocess except ``pypdf``
    (Constitution §IV: structure is deterministic).
    """
    output_paths = state.get("output_paths") or {}
    json_path = output_paths.get("json")
    pdf_path = output_paths.get("pdf")
    if not json_path or not os.path.isfile(json_path):
        return {"lint": [], "lint_ok": False}
    try:
        with open(json_path, encoding="utf-8") as f:
            rendered_data = json.load(f)
    except Exception:
        return {"lint": [], "lint_ok": False}

    # spec 036b US2: verify note_items against the rendered CV, update the ban list.
    rendered_text = cv_blob(rendered_data)
    updated_notes = []
    applied = []
    for item in (state.get("note_items") or []):
        status = item["status"] if item.get("result") else note_status(item.get("text", ""), rendered_text)
        updated_notes.append({**item, "status": status})
        if status == "applied":
            phrase = removed_phrase(item.get("text", ""))
            if phrase:
                applied.append(phrase)
    existing_bans = set(state.get("thread_ban_list") or [])
    new_bans = [p for p in applied if p not in existing_bans]

    results, all_pass = run_lint(
        rendered_data, pdf_path, load_master(state.get("master_version")), _load_lint_allowlist(),
        keywords=(state.get("requirements") or {}).get("ats_keywords"),
        gaps=(state.get("fit_analysis") or {}).get("gaps"),
        note_items=updated_notes,
        thread_ban_list=list(existing_bans) + new_bans,
    )
    out = {"lint": results, "lint_ok": all_pass, "note_items": updated_notes}
    if new_bans:
        out["thread_ban_list"] = new_bans
    retryable = retryable_failures(results)
    if retryable:
        out["refine_notes"] = [f"lint: {r['id']} — {r['detail']}" for r in retryable]
    return out


# ── node 13: publish (deterministic, optional) ─────────────────────────────

def publish(state: dict) -> dict:
    """Publish the rendered files to Nextcloud over WebDAV (FR-013).

    Reads ``output_paths.local_dir`` + ``job``; a clean no-op (returns ``{}``)
    when ``CV_NC_*`` is unset, so a pure-local dev run is unaffected. Writes
    ``nextcloud_web_url`` / ``pdf_url`` for the approval gate + record.
    """
    output_paths = state.get("output_paths") or {}
    local_dir = output_paths.get("local_dir")
    if not local_dir or not os.path.isdir(local_dir):
        return {}
    job = state.get("job") or {}
    result = publish_application(
        local_dir, job.get("company") or "Company", job.get("title") or "Role"
    )
    if not result:
        return {}
    return {
        "nextcloud_web_url": result.get("web_url"),
        "pdf_url": result.get("pdf_url"),
    }


# ── node 14: approval_gate (gate) ──────────────────────────────────────────

def approval_gate(state: dict) -> dict:
    """Second human-in-the-loop gate (FR-012). Pauses after render+publish.

    ``interrupt(payload)`` suspends; the CLI resumes with
    ``Command(resume={"approved": bool, "approval_notes": str})``.
    """
    payload = {
        "output_paths": state.get("output_paths"),
        "nextcloud_web_url": state.get("nextcloud_web_url"),
        "reject_count": len(state.get("refine_notes") or []),
        "lint_ok": bool(state.get("lint_ok")),
        "failed_lint": [r["id"] for r in (state.get("lint") or []) if r.get("status") == "fail"],
        "critique_unresolved": bool(state.get("needs_revision")),
    }
    write_review(state)  # fresh bundle on disk before every pause (FR-006)
    decision = interrupt(payload)
    if not isinstance(decision, dict):
        decision = {"approved": False}
    approved = bool(decision.get("approved", False))
    notes = decision.get("approval_notes", "") or ""
    out = {"approved": approved, "approval_notes": notes}
    if not approved and notes:
        out["refine_notes"] = [notes]  # reducer accumulates across reject passes
        out["note_items"] = (state.get("note_items") or []) + [
            {"text": item, "status": "open", "source": "reject"}
            for item in split_notes(notes)
        ]
    return out


# ── node 15: file_and_record (deterministic) ───────────────────────────────

def file_and_record(state: dict) -> dict:
    """Record the application and mark the job ready (FR-013, research §6).

    The rendered files live in the local working folder (written by ``render``,
    optionally published by ``publish``); this node only records the application
    — including the Nextcloud URLs when published — and flips the job status,
    both through the API (``write:me``).
    """
    job_id = state["job_id"]
    output_paths = state.get("output_paths") or {}

    analysis = json.dumps({
        "fit_recap": (state.get("fit_analysis") or {}).get("fit_recap", ""),
        "angle": (state.get("fit_analysis") or {}).get("angle", ""),
        "slug": state.get("slug"),
        "output_paths": output_paths,
        "nextcloud_web_url": state.get("nextcloud_web_url"),
        "pdf_url": state.get("pdf_url"),
        "recruiter_message": state.get("recruiter_message"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }, ensure_ascii=False)

    api.set_application(job_id, analysis, state.get("cover_letter") or "",
                        master_version=state.get("master_version"))
    pdf_name = os.path.basename(output_paths.get("pdf") or "")
    api.set_status(job_id, "ready", notes=f"cv_agent: {pdf_name}")
    return {}


# ── conditional-edge routers (called by graph.py) ──────────────────────────

def route_after_analysis(state: dict) -> str:
    """abort → mark_skipped; anything else (proceed/adjust) → tailor_cv."""
    return "mark_skipped" if state.get("decision") == "abort" else "tailor_cv"


def route_after_critique(state: dict) -> str:
    """Revise while needs_revision and under the cap; otherwise render.

    This is a **conditional edge** — the hard integer bound on revision_count
    is decided here in code, never by the model (Constitution §IV).
    """
    if state.get("needs_revision") and state.get("revision_count", 0) < REVISION_LIMIT:
        return "tailor_cv"
    return "render"


def route_after_lint(state: dict) -> str:
    """Retryable lint failure under the cap → tailor_cv; else publish (FR-008).

    This is a **conditional edge** — the retryable check set and the
    ``REVISION_LIMIT`` bound are decided here in code, never by the model
    (Constitution §IV). It shares the single ``revision_count`` reducer with the
    critique loop, so a lint-driven revise counts against the same cap.
    """
    if state.get("revision_count", 0) < REVISION_LIMIT and retryable_failures(
        state.get("lint") or []
    ):
        return "tailor_cv"
    return "publish"


def route_after_approval(state: dict) -> str:
    """approve → file_and_record; reject → tailor_cv (unbounded human loop).

    Unlike ``route_after_critique`` (which keeps the hard ``REVISION_LIMIT`` cap
    on the model-decided auto-revise), a human *reject* always returns to
    ``tailor_cv`` with no cap — each pass is human-validated, so the human, not
    the model, decides the bound (Constitution §IV).
    """
    return "file_and_record" if state.get("approved") else "tailor_cv"
