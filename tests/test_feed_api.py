"""T006 — multi-status feed + facets (E2, S2, FR-020)."""


def _headers(api_env):
    token = api_env.make_token(["read:me"])
    return {"Authorization": f"Bearer {token}"}


def test_feed_multi_status_exact_total(api_env):
    # job-1 is `applied`; job-2 is `new` (no tracking row).
    r = api_env.client.get("/v1/me/feed", params={"status": ["applied", "queued"]}, headers=_headers(api_env))
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == "job-1"


def test_feed_min_score(api_env):
    # job-1 scored 8; job-2 unscored.
    r = api_env.client.get("/v1/me/feed", params={"min_score": 5}, headers=_headers(api_env))
    assert r.status_code == 200
    assert r.json()["total"] == 1


def test_facets_include_source_and_unknown(api_env):
    r = api_env.client.get("/v1/me/feed/facets", headers=_headers(api_env))
    assert r.status_code == 200
    facets = r.json()["facets"]
    # source: both jobs are 'board'
    src = {v["value"]: v["count"] for v in facets["source"]}
    assert src == {"board": 2}
    # work_mode: both are coalesced 'unknown'
    wm = {v["value"]: v["count"] for v in facets["work_mode"]}
    assert wm == {"unknown": 2}
