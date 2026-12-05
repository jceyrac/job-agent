"""T005 — next-statuses, status idempotency/refusal, note-only save (E2)."""


def _headers(api_env):
    token = api_env.make_token(["read:me", "write:me"])
    return {"Authorization": f"Bearer {token}"}


def test_next_statuses_offered_only(api_env):
    r = api_env.client.get("/v1/me/jobs/job-2/next-statuses", headers=_headers(api_env))
    assert r.status_code == 200
    body = r.json()
    assert body["current_status"] == "new"
    statuses = {t["status"] for t in body["allowed"]}
    assert statuses == {"queued", "applied", "archived"}  # ready/expired hidden


def test_next_statuses_404_unknown(api_env):
    r = api_env.client.get("/v1/me/jobs/nope/next-statuses", headers=_headers(api_env))
    assert r.status_code == 404


def test_status_same_status_is_noop(api_env):
    h = _headers(api_env)
    before = _history_count(api_env, "job-2")
    r = api_env.client.put("/v1/me/jobs/job-2/status", json={"status": "new"}, headers=h)
    assert r.status_code == 200
    assert _history_count(api_env, "job-2") == before  # no new row


def test_status_disallowed_is_refused(api_env):
    # job-1 is `applied`; `applied → new` is not on the graph.
    r = api_env.client.put("/v1/me/jobs/job-1/status", json={"status": "new"}, headers=_headers(api_env))
    assert r.status_code == 422
    job = api_env.client.get("/v1/me/jobs/job-1", headers=_headers(api_env)).json()["job"]
    assert job["status"] == "applied"  # nothing written


def test_note_only_no_history_no_interaction(api_env):
    h = _headers(api_env)
    before_h = _history_count(api_env, "job-1")
    before_i = _interaction_count(api_env, "job-1")
    r = api_env.client.put("/v1/me/jobs/job-1/note", json={"note": "new note"}, headers=h)
    assert r.status_code == 200
    assert r.json()["notes"] == "new note"
    assert _history_count(api_env, "job-1") == before_h
    assert _interaction_count(api_env, "job-1") == before_i
    # status unchanged
    job = api_env.client.get("/v1/me/jobs/job-1", headers=h).json()["job"]
    assert job["status"] == "applied"


def test_undo_history_id_null_422(api_env):
    # I1b: history_id is required — null is refused with nothing changed.
    h = _headers(api_env)
    before_h = _history_count(api_env, "job-1")
    r = api_env.client.post(
        "/v1/me/jobs/job-1/undo",
        json={
            "history_id": None,
            "interaction_id": None,
            "previous": {"status": "new", "notes": None, "had_row": False, "changed_at": None},
        },
        headers=h,
    )
    assert r.status_code == 422
    assert _history_count(api_env, "job-1") == before_h


def _history_count(api_env, job_id):
    with api_env.db._conn() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM status_history WHERE job_id = ? AND user_id = ?",
            (job_id, api_env.db.user_id),
        ).fetchone()[0]


def _interaction_count(api_env, job_id):
    with api_env.db._conn() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM interactions WHERE job_id = ? AND user_id = ?",
            (job_id, api_env.db.user_id),
        ).fetchone()[0]
