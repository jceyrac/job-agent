# Data model — Structured job sections (050)

Additive columns on the existing `jobs` table (shared catalogue, no user). `jobs.description` is unchanged.

## New columns on `jobs`

| Column | Type | Meaning | Null? |
|---|---|---|---|
| `description_md` | TEXT | Markdown rendering of the original structure (headings/lists preserved) | NULL for JobSpy/flat sources |
| `sections` | TEXT (JSON) | The deterministic split, `{section_key: markdown}` | NULL until split |
| `key_facts` | TEXT (JSON) | The deterministic facts, only the ones stated | NULL until extracted |

## `sections` shape (JSON object)

Keys are the fixed section set; only the present ones appear. Text before the first heading is `about_the_role`; unrecognized headings go in `other` (their own heading kept, in document order); legal boilerplate also lands in `other`.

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

## `key_facts` shape (JSON object)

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

Any fact the posting doesn't state is absent. `contract_type` (and work mode/language where the catalogue already holds them) come from the existing `jobs` columns rather than re-extraction.

## The heading vocabulary (prose, versioned)

A curated, git-versioned mapping of EN/FR/DE heading phrases → section key (e.g. "Your responsibilities", "Missions", "Deine Aufgaben" → `responsibilities`). Editable without a deploy (Principle II); the splitter and fact extractor are the code that reads it.

## Relations

- `jobs.sections` / `jobs.key_facts` / `jobs.description_md` are **catalogue facts** per job — written by ingestion/split, read by the API and the job page; never user-scoped.
- `jobs.summary` (already present) feeds the "In short" block; it is unchanged.
