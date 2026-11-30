# Quickstart — 036b Phase 1 validation

## Prereqs

- `pip install -e ".[dev]"`; `.env` with LLM key (DeepSeek via `llm.call()`).
- A staging master + agent env so runs don't touch prod output (see CLAUDE.md cv_agent staging commands).

## Static + unit

```bash
ruff check .
python -m pytest tests/test_cv_agent_gate.py
python -m pytest tests/ -k cv_agent
```

## New lint seeds (SC-002)

Each new check fails on its seeded defect string and passes on the approved
Hivemind CV once "on-chain asset migration" is removed:

- `spaced_dash` — "0 to 1 — from MVP" (em-dash is `em_dash`; spaced-dash seed from the run).
- `unsupported_terms` — "entity-matching", "subscription & checkout", "Customer Success partnership" (defects 15/16/18).
- `notes_applied` / `banned_phrases` — the Hivemind/Overstory reject-note strings (defects 3/4/12/13).

## Replay Jobgether (SC-008)

```bash
python -m core.cv_agent.cli 14e26a4c64ffddf932a9 --auto
```

Expected: the bundle reaching the reviewer contains **none** of "subscription",
"checkout", "entity resolution", "entity-matching", "Customer Success"; or, on
budget exhaustion, it carries `critique_unresolved: true` + the `review-warn`
status (Phase 2 behaviour — for Phase 1, the claims must simply be gone).

## Replay Hivemind (SC-001)

```bash
python -m core.cv_agent.cli 2279da59ed44885eb480 --auto
```

Expected: the first revision has every checkable note `applied`, and
`unsupported_terms` finds nothing. Use the two original reject notes **minus the
DAO-governance line** (Q2: there is no DAO governance fact, so the agent must not
claim it); treat any DAO-governance claim in the output as a failure.

## Definition of done

Both replays above, plus `ruff check .` and the full `pytest` suite green.
