# Quickstart — Structured job sections (050)

Validation scenarios, all runnable on a local DB copy — never the live DB.

## 1. HTML → Markdown keeps structure

```bash
python - <<'PY'
from core.html_to_markdown import html_to_markdown
html = "<h3>Responsibilities</h3><ul><li>Ship the roadmap</li></ul><p>We use Rust.</p>"
md = html_to_markdown(html)
assert "### Responsibilities" in md and "- Ship the roadmap" in md
print(md)
PY
```

## 2. Section split is deterministic and correct

Feed EN/FR/DE fixtures through the splitter; assert the six headings each land in the right section, the intro goes to `about_the_role`, and an unrecognized heading lands in `other`:

```bash
python -m pytest tests/test_description_sections.py -q
```

Run the same fixture twice and assert byte-identical output (determinism, no LLM).

## 3. Key facts are only shown when stated

A posting stating a salary and languages yields those two facts; a posting stating neither yields no salary/language key.

## 4. Flat-text precision gate

On 50 sampled flat jobs (reviewed by the PO), the best-effort split must be ≥ 90 % correct; below that, the job page shows the raw text instead of a wrong split. While `flat_split_enabled` is off, a job without `description_md` shows the raw text.

## 5. The vocabulary applies without a redeploy

Edit `config/heading_vocabulary.yml` (e.g. add a heading phrase), reload the splitter (short TTL cache), and confirm the change takes effect and the EN/FR/DE fixtures still pass.

## 6. Config switches

`job_sections_enabled=off` renders today's job page; `on` renders key facts → "In short" → sections. Both flip at runtime, no redeploy.

## 7. Job page renders in reading order

On a job with sections: key facts → "In short" (AI-labelled `summary`) → Responsibilities (open) → Requirements (open) → Nice to have → Benefits → About the role → About the company (collapsed) → Other (collapsed). A job with no sections renders its raw description unchanged.

## 8. Backfill is a small aid

Run the backfill on a chosen handful of jobs; confirm those jobs get sections, the rest are untouched, and a run never blocks ingestion.
