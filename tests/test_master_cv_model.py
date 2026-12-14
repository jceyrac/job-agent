"""Master CV model (spec 052, T003): legacy <-> content round trip, ids, summary."""

import copy
import json
import os

import pytest

from core import master_cv as mc

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "master_cv", "legacy_master.json")
SENTINEL = "SENTINEL-052"


@pytest.fixture
def legacy():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


def test_round_trip_parsed_and_canonical_bytes(legacy):
    content = mc.from_legacy(legacy)
    back = mc.to_legacy(content)
    assert back == legacy
    assert list(back.keys()) == list(legacy.keys())          # same key order
    assert mc.canonical_dumps(back) == mc.canonical_dumps(legacy)
    assert mc.export_sha256(content) == mc.sha256_text(mc.canonical_dumps(legacy))


def test_round_trip_with_non_default_key_and_optional_order(legacy):
    odd = {k: legacy[k] for k in reversed(list(legacy))}
    odd["optional_bullets"] = dict(reversed(list(legacy["optional_bullets"].items())))
    assert mc.to_legacy(mc.from_legacy(odd)) == odd
    assert list(mc.to_legacy(mc.from_legacy(odd))) == list(odd)
    assert list(mc.to_legacy(mc.from_legacy(odd))["optional_bullets"]) == list(odd["optional_bullets"])


def test_missing_keys_stay_missing_and_empty_optional_key_survives(legacy):
    legacy.pop("photo")
    legacy["optional_bullets"]["Role Title 3"] = []
    assert mc.to_legacy(mc.from_legacy(legacy)) == legacy


def test_optional_bullets_attach_to_their_role_by_id(legacy):
    content = mc.from_legacy(legacy)
    role1 = content["roles"][0]
    uses = [b["use"] for b in role1["bullets"]]
    assert uses == ["always", "always", "if_relevant", "if_relevant"]
    # optional roles carry their own optional bullets too
    assert [b["use"] for b in content["optional_roles"][0]["bullets"]] == ["always", "if_relevant"]


def test_rename_keeps_optional_bullets_attached(legacy):
    content = mc.from_legacy(legacy)
    content["roles"][0]["title"] = "Renamed Role"
    out = mc.to_legacy(content)
    assert out["optional_bullets"]["Renamed Role"] == legacy["optional_bullets"]["Role Title 1"]
    assert "Role Title 1" not in out["optional_bullets"]


def test_orphan_optional_bullet_key_raises_without_text(legacy):
    legacy["optional_bullets"]["No Such Role SENTINEL-052"] = ["x"]
    with pytest.raises(mc.MasterCVError) as exc:
        mc.from_legacy(legacy)
    msg = str(exc.value)
    assert "optional_bullets" in msg and SENTINEL not in msg


def test_bad_pair_raises(legacy):
    legacy["education"][0] = ["only one"]
    with pytest.raises(mc.MasterCVError):
        mc.from_legacy(legacy)


def test_unknown_top_level_keys_survive_in_extra(legacy):
    content = mc.from_legacy(legacy)
    assert content["extra"] == {"future_unknown_key": {"keep": "me"}}
    assert mc.to_legacy(content)["future_unknown_key"] == {"keep": "me"}


def test_ids_deterministic_unique_and_duplicates_distinct(legacy):
    legacy["roles"].append(copy.deepcopy(legacy["roles"][1]))          # a duplicate role
    legacy["competencies"].append(list(legacy["competencies"][0]))     # a duplicate pair
    a, b = mc.from_legacy(legacy), mc.from_legacy(copy.deepcopy(legacy))
    assert a == b                                                       # idempotent import
    ids = [it["id"] for it in mc._items(a)]
    assert len(ids) == len(set(ids)) and all(len(i) == 8 for i in ids)


def test_assign_ids_fills_missing_and_keeps_existing(legacy):
    content = mc.from_legacy(legacy)
    keep = content["roles"][0]["id"]
    content["roles"].append({"title": "New", "dates": "Jan 2025 – Present", "sub": "X", "bullets": [{"text": "b", "use": "always"}]})
    content["competencies"].append({"label": "L", "text": "T"})
    mc.assign_ids(content)
    assert content["roles"][0]["id"] == keep
    ids = [it["id"] for it in mc._items(content)]
    assert len(ids) == len(set(ids)) and all(ids)


def test_summary_names_sections_and_counts_never_text(legacy):
    old = mc.from_legacy(legacy)
    new = copy.deepcopy(old)
    new["roles"][0]["bullets"][0]["text"] = "Edited " + SENTINEL
    new["roles"][0]["bullets"].append({"id": "ffffffff", "text": "added " + SENTINEL, "use": "always"})
    new["competencies"].append({"id": "eeeeeeee", "label": "L " + SENTINEL, "text": "T"})
    new["profile"] = "New profile " + SENTINEL
    line = mc.summarize_diff(old, new)
    assert SENTINEL not in line and len(line) <= 120
    assert "Profile changed" in line and "Competencies: 1 added" in line
    assert "Role 1: 1 bullet edited, 1 bullet added" in line
    assert mc.summarize_diff(None, new) == "Initial version"
    assert mc.summarize_diff(old, copy.deepcopy(old)) == "No change"


def test_hashes_are_stable_and_change_with_content(legacy):
    c = mc.from_legacy(legacy)
    assert mc.content_sha256(c) == mc.content_sha256(copy.deepcopy(c))
    d = copy.deepcopy(c)
    d["title"] = "Other"
    assert mc.content_sha256(c) != mc.content_sha256(d)
