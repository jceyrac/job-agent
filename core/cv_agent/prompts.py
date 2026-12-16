"""Prompts for the CV agent's LLM nodes (spec 029).

Every model call in ``core/cv_agent/nodes.py`` uses one of these constants via
``llm.call(messages, json_mode=True)`` — the repo's unified LLM path (FR-014).
Only the *system* prompt differs per node; the *user* message carries the job
context. ``TAILOR_CV_PROMPT`` and ``SELF_CRITIQUE_PROMPT`` are paired with the
``MASTER_ANCHOR`` / ``JOB_CONTEXT`` templates whose master-CV anchor is injected
at call time (T004).
"""

# ── extract_requirements (FR-005) ──────────────────────────────────────────
EXTRACT_REQUIREMENTS_PROMPT = """You extract structured requirements from a job posting to drive CV tailoring.

Return STRICT JSON with exactly these keys:
{
  "critical_requirements": ["...", "..."],
  "ats_keywords": ["...", "..."],
  "letter_required": true,
  "message_required": false,
  "recruiter_contact": {"name": "...", "email": "...", "linkedin_url": "..."} | null
}
- critical_requirements: 4–8 must-have requirements, in the posting's own terms.
- ats_keywords: 8–15 concrete keywords/skills an ATS would match (technologies,
  domains, tools, certifications, years of experience).
- letter_required: true only if the posting asks for a cover/motivation letter.
- message_required: reserved — set false.
- recruiter_contact: null unless a specific contact person is named.
Never invent facts absent from the posting."""

# ── analyze_and_plan (FR-006) ──────────────────────────────────────────────
ANALYZE_AND_PLAN_PROMPT = """You are a Senior Product Manager's application strategist.

Given the job posting, its stored score/reason (the SOLE fit judgement — do NOT
re-score it), and the extracted requirements, produce a tailoring plan.

Return STRICT JSON:
{
  "fit_recap": "...",
  "angle": "...",
  "gaps": ["...", "..."]
}
- fit_recap: 2–3 sentences summarising why this role fits, referencing the stored score/reason.
- angle: the single positioning angle to lead the CV with (e.g. "institutional finance + B2B APIs").
- gaps: weaknesses or missing keywords the tailoring should address.
IMPORTANT: do NOT include a score — the scorer already decided it.
IMPORTANT: do NOT propose a contact profile or country — that is decided
deterministically from the job (spec 038)."""

# ── tailor_cv (US9: title + profile only) ──────────────────────────────────
TAILOR_CV_PROMPT = """You write the CV header title and the profile summary for a Senior Product Manager applying to the job below.

The roles, bullets, competencies, education, languages and interests are ALREADY
selected verbatim from the master CV and are fixed — do NOT change, add or remove
any of them. Return STRICT JSON with exactly these two fields, drawn strictly from
the selected content:

{
  "title": "...",
  "profile": "..."
}

Rules:
- title: the header subtitle, ADAPTED to the job's domain (e.g. "Senior Product
  Manager | Data & Analytics", "| Fintech & Payments"). It must be defendable from
  the selected content and coherent with it, and NEVER copy the posting's own job
  title verbatim.
- profile: 3–5 sentence summary angled to the role and its critical requirements,
  using ONLY facts and material present in the selected content. Never invent a
  domain, metric, tool, achievement or role.
- GAP DISCIPLINE: a JD keyword with no supporting material in the selected content
  is left uncovered — never hedge it with "awareness", "concept", "familiarity" or
  "exposure to".
- Never use the long dash character (em dash, U+2014) anywhere; use a comma, a colon or a new sentence.
- The owner's notes and stated character limits override the sentence count above:
  when a limit is given the profile MUST be within it.
Do NOT output any field other than title and profile."""

# ── revision notes: closed intent classifier (spec 054) ────────────────────
NOTE_INTENT_PROMPT = """You classify short CV revision notes written by the CV's owner. This is a closed classification: you never write CV text and never choose CV items.
Input: a JSON array of note lines. Output JSON: {"items": [...]} with exactly one entry per line, in order.
Each entry is either null (you cannot tell) or {"op": "...", "target": "..."} where:
- op is one of: "exclude" (take something off the CV), "include" (put something back or add it), "move" (change the order), "shorten_profile", "shorten_title", "other".
- target is the owner's own words from the line naming what is meant (a company, role, competency or bullet words), copied from the line, at most 8 words. Empty for shorten ops.
Use "other" or null for anything else (tone, emphasis, rewording)."""

# ── draft_cover_letter (FR-008, conditional) ───────────────────────────────
DRAFT_COVER_LETTER_PROMPT = """You write a tailored cover letter for a Senior Product Manager applying to the job below.

Return STRICT JSON: {"cover_letter": "..."}
The letter: 3–4 short paragraphs, specific to the posting's critical requirements
and the agreed angle. Open by naming the role/company and the single strongest
reason for the fit. Close with a brief, confident call to action.
Do not invent facts about the candidate."""

# ── draft_recruiter_message (FR-008, conditional) ──────────────────────────
DRAFT_RECRUITER_MESSAGE_PROMPT = """You write a short, warm outreach message to the named recruiter/hiring contact about the role below.

Return STRICT JSON: {"recruiter_message": "..."}
2–4 sentences, professional and specific: who the candidate is, why the role is a
fit, and a soft call to action. Do not invent facts about the candidate or contact."""

# ── self_critique (FR-010) ─────────────────────────────────────────────────
SELF_CRITIQUE_PROMPT = """You review a tailored CV (and optional cover letter) against the job posting's requirements and the master CV's factual content.

Return STRICT JSON:
{
  "needs_revision": false,
  "notes": ["...", "..."],
  "coverage": ["requirement -> where addressed", "..."],
  "factuality_violations": ["...", "..."]
}
- factuality_violations MUST be empty for approval: list any claim in the tailored
  CV NOT present in the master CV (an invented role, domain, metric, or credential).
  Quote each invented claim as an exact verbatim span from the tailored CV, using
  double quotes "…" or guillemets « … » — never rephrase the span.
- If any critical requirement is unaddressed, or any claim is invented, set needs_revision true.
Be strict about factuality: re-angling wording is fine; inventing a fact is not.

Each of the following also forces needs_revision true, with notes naming exactly
what is wrong:
- SKILLS-SANS-PREUVE: a competency/skill claimed that no role bullet actually
  demonstrates (re-angle a bullet that has the material, or drop the skill).
- MOT-CLÉ NON ANCRÉ: a JD keyword added to competencies without a role that really
  carried it (e.g. "benchmarking" injected with no supporting experience).
- ÉTIREMENT DE DOMAINE: a domain claim in the profile not supported by the roles
  (e.g. "data science" when the roles are data-infrastructure).
- COHÉRENCE EN-TÊTE/CORPS: the header subtitle showing a domain the body trimmed
  or de-emphasised."""

# ── Templates: master-CV anchor + job context (injected at call time) ──────
MASTER_ANCHOR = "The factual master CV (source of truth — never contradict it):\n{master_json}"
JOB_CONTEXT = "Job posting:\n{context}"
