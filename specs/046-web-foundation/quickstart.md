# Quickstart — 046 web front foundation (R0) validation

## Prereqs

- `pip install -e ".[dev]"`; Node ≥ 20 (Vite build only, no server at runtime).
- `web/` deps: `cd web && npm ci`.
- Tailscale on the Mac/phone, with both as user (untagged) devices on the allowed list.

## Static + unit

```bash
ruff check .
python -m pytest tests/                     # incl. FR-003 + session/CSRF regression tests
cd web && npm run lint && npm run typecheck && npm run test
```

## FR-003 regression test (must fail before the fix)

```bash
python -m pytest tests/test_session_identity.py -k forged_header_on_internal_port
```

Expected: a request to the **internal** listener (`http://api:8600`) with a forged
`Tailscale-User-Login` header is anonymous — `GET /v1/me` → 401, no session minted. Before the
fix the shared port trusts it and a session is minted.

## End-to-end on the tailnet

1. **US1 (sign-in)**: from the phone on the tailnet, open `https://<verva>…:8443/` → shell loads,
   shows the signed-in name from `/v1/me`, no login form. Off-tailnet → unreachable. A tailnet
   device not on the allowed list → "This device isn't allowed", all `/v1` calls 401.
2. **US2 (shell)**: at 390 px and 1440 px, the four sections show (bottom bar / left rail); the
   three placeholders link to the Streamlit page; keyboard reaches every tab.
3. **US3 (Feed)**: first page of scored jobs (score first, then newest), scroll loads the next
   page ("Loading more jobs…"), Hot/Solid/Maybe chips filter, tapping a row opens the job with
   score/reason/attributes/sources/description + "Open in Streamlit".
4. **US4 (ship)**: staging `:10000` first, then prod; nightly cron OK, tracker smoke test OK; the
   flag turns the front off in < 1 min without touching `/api` or Streamlit.

## Definition of done

SC-001…SC-007 per spec.md — phone sign-in < 2 s, zero credentials; SC-002 (forged header rejected);
allowed-list isolation; Principle XI checks; flag on/off < 1 min; Lighthouse accessibility ≥ 95.
