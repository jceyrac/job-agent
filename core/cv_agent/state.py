"""CVAgentState — the LangGraph state schema for the CV agent (spec 029).

This is the agent's *own* data model (see ``specs/029-.../data-model.md`` §1);
it does **not** change the SQLite schema — every persistent write goes through the
FastAPI v1 API (`api_client`), which writes the same tables server-side
(``jobs``, ``job_scores``, ``job_applications``, ``job_tracking``).

One field uses a reducer: ``revision_count`` is ``Annotated[int, operator.add]``
so each re-entry into ``tailor_cv`` *accumulates* the count (the node returns
``{"revision_count": 1}`` and LangGraph folds it into the running total). Every
other field is last-writer-wins. This is the pedagogical "state reducer" the
spec calls out (FR-017).
"""

import operator
from typing import Annotated, TypedDict


class CVAgentState(TypedDict, total=False):
    """Mutable state threaded through the graph.

    ``total=False`` makes every key optional, so the CLI may seed only a handful
    of input fields and let each node fill in the rest as the pipeline runs.
    """

    # ── Inputs (seeded by the CLI) ─────────────────────────────────────────
    reference: str          # raw job_id | url | pasted posting text
    profile_id: str         # active profile id (fallback DEFAULT_PROFILE_ID)
    force_letter: bool      # --letter: draft a letter even if the posting doesn't ask
    thread_id: str          # deterministic checkpoint key (seeded by the CLI; surfaced in review.json)
    job_title: str          # job title (--title); required for --paste --auto — drives job_id + folder
    job_company: str        # company name (--company); required for --paste --auto — drives job_id + folder
    contact_override: str   # --contact swiss|french (explicit override; wins over everything)
    country_override: str   # --country <ISO2|name> (explicit country; wins over db/detector)

    master_version: int     # master CV version pinned for this run (api mode; None in file mode, spec 052)

    # ── resolve_reference / refresh_context ────────────────────────────────
    entry_kind: str         # "id" | "url" | "paste" (recorded for audit)
    job: dict               # JobPosting.to_json()-shaped dict
    job_id: str             # 20-char lowercase hex id
    description_text: str   # effective description used downstream
    score: int              # read-only downstream — the scorer is the sole judge
    score_reason: str
    proposed_profile: str   # "swiss" | "french" — deterministic (never the LLM), spec 038
    contact_profile_source: str  # explicit | explicit_country | db_country | detected | default
    contact_profile_flag: str    # mixed_locations | unknown_country | None

    # ── extract_requirements ───────────────────────────────────────────────
    requirements: dict      # {critical_requirements, ats_keywords, letter_required, ...}
    letter_required: bool
    recruiter_contact: dict  # {name, email, linkedin_url} | None

    # ── analyze_and_plan ───────────────────────────────────────────────────
    fit_analysis: dict      # {fit_recap, angle, gaps} (no profile decision, spec 038)

    # ── analysis_gate ──────────────────────────────────────────────────────
    decision: str           # "proceed" | "abort"
    user_directives: str    # free-text directives merged into tailor/draft prompts
    title_override: str     # CV header title (subtitle); wins over the LLM-adapted and master title when set

    # ── tailor_cv ──────────────────────────────────────────────────────────
    slug: str               # "company-title" ASCII slug; names cv_data_<slug>.json
    cv_content: dict        # re-angled content fields (render-harness shape)

    # ── drafts ─────────────────────────────────────────────────────────────
    cover_letter: str       # None when skipped
    recruiter_message: str  # None when no contact

    # ── self_critique ──────────────────────────────────────────────────────
    critique: dict
    needs_revision: bool

    # ── reducer: hard-bound ≤ 3 revise loop (FR-010 / FR-012) ──────────────
    revision_count: Annotated[int, operator.add]

    # ── reducer: accumulated human refine feedback (FR-012) ─────────────────
    refine_notes: Annotated[list, operator.add]

    # ── spec 036b Phase 1: note checklist + per-thread ban list + diff ──────
    note_items: list[dict]                       # [{text, status, source}] — last-writer-wins (verifier rewrites statuses)
    thread_ban_list: Annotated[list, operator.add]  # phrases removed by verified notes (reducer)
    revision_diff: list[dict]                    # [{path, before, after}] from the last revision pass (US1)

    # ── spec 036b Phase 1b: deterministic selection metadata (US9) ─────────
    overrides: dict                              # spec 054: owner overrides from revision notes (run state only, never the master)
    selection: dict                              # {roles: [{title, included, excluded, scores}], competencies: [{label, score}]}

    # ── approval_gate ──────────────────────────────────────────────────────
    approved: bool
    approval_notes: str

    # ── render ─────────────────────────────────────────────────────────────
    output_paths: dict      # {json, docx, pdf, local_dir}

    # ── lint (deterministic zero-LLM check of the rendered CV, spec 036) ───
    lint: list[dict]        # [{id, status, detail}] — 9 checks; last-writer-wins
    lint_ok: bool           # all(r["status"] == "pass") — derived in code (§IV)

    # ── publish (optional WebDAV step; None when CV_NC_* unset) ────────────
    nextcloud_web_url: str  # browser Files-app URL of the published folder
    pdf_url: str            # WebDAV URL of the published .pdf
