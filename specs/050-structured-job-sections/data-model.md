# Data model — Structured job sections (050)

One additive nullable column on `jobs` (shared catalogue, no user). `jobs.description` is unchanged; `sections` and `key_facts` are **computed on read**, never stored (K3).

## Stored column on `jobs`

| Column | Type | Meaning | Null? |
|---|---|---|---|
| `description_md` | TEXT | Markdown rendering of the original structure (JobSpy native, or sanitized HTML→Markdown) | NULL until ingestion writes it |

## Computed on read (not stored)

The API computes these in `GET /v1/me/jobs/{id}` from `description_md` (or `description` when `description_md` is absent):

**`sections`** — `{section_key: markdown}`; only the present keys appear. Text before the first heading is `about_the_role`; unrecognized headings keep their own heading in `other` (document order); legal boilerplate also lands in `other`.

```json
{
  "about_the_role": "…markdown…",
  "responsibilities": "…markdown…",
  "requirements": "…markdown…",
  "nice_to_have": "…markdown…",
  "benefits": "…markdown…",
  "about_the_company": "…markdown…",
  "other": "…markdown…"
}
```

**`key_facts`** — only the facts the posting states; absent keys are never guessed.

```json
{
  "salary_range": "€120k–160k",
  "languages": ["English", "French"],
  "seniority": "Senior",
  "contract_type": "Permanent",
  "onsite_remote": "Remote",
  "start_date": "Jan 2026"
}
```

`contract_type` (and work mode/language where the catalogue already holds them) come from the existing `jobs` columns rather than re-extraction.

## The heading vocabulary + fact patterns (prose, versioned)

A curated, git-versioned mapping of EN/FR/DE heading phrases → section key, plus the salary/date patterns per currency/language (K7). Editable without a deploy (Principle II); the splitter/extractor are the code that read it. Because outputs are computed on read, a vocabulary fix applies to every job at once with no re-processing.

## Relations

- `jobs.description_md` is a **catalogue fact** per job — written by ingestion, read by the API.
- `sections` / `key_facts` are **derived views** — computed from the description, returned by the API, rendered by the job page; they are never persisted and never user-scoped.
- `jobs.summary` (already present) feeds the "In short" block; unchanged.
