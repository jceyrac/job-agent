# Quickstart — 046 web front foundation (R0) validation

## Prereqs

- `pip install -e ".[dev]"`; Node ≥ 20 (Vite build only, no server at runtime).
- `web/` deps: `cd web && npm ci`.
- Tailscale on the Mac/phone, both as user (untagged) devices on the allowed list.

## Static + unit

```bash
ruff check .
python -m pytest tests/                     # incl. identity/Origin + FR-003 tests
cd web && npm run lint && npm run typecheck && npm run test
```

## FR-003 topology test (must fail before the fix, run on staging)

```bash
# from inside the worker container:
curl -H 'Tailscale-User-Login: x' http://127.0.0.1:8601/v1/me     # MUST fail to connect (edge unreachable)
curl -H 'Tailscale-User-Login: x' http://host.docker.internal:8600/v1/me  # MUST return 401 (header stripped)
```

The unit test on `scope["server"]` proves the middleware logic; this proves the network split.
Before the fix, the forged header on the shared port is trusted and a request is treated as
signed-in.

## End-to-end on the tailnet

1. **US1 (identity)**: phone on the tailnet → shell shows the signed-in name from `/v1/me`, no login
   form. Off-tailnet → unreachable. A tailnet device not on the allowed list → "This device isn't
   allowed", all `/v1` calls 401.
2. **US2 (shell)**: 390 px and 1440 px, four sections (bottom bar / left rail), placeholders link to
   the Streamlit page, keyboard reaches every tab.
3. **US3 (Feed)**: first page of scored jobs (score first, then newest), scroll loads the next page,
   Hot/Solid/Maybe chips filter, tapping a row opens the job + "Open in Streamlit".
4. **US4 (ship)**: staging `:10000` first, then prod; nightly cron OK, tracker smoke test OK;
   `web_front_enabled` off → the front stops serving in < 1 min, `/api` and Streamlit unaffected.

## Definition of done

SC-001…SC-007 per spec.md — phone sign-in < 2 s, zero credentials; SC-002 (forged header rejected on
the internal listener, edge unreachable from containers); allowed-list isolation; Principle XI checks;
flag on/off < 1 min; Lighthouse accessibility ≥ 95.
