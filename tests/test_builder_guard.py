"""Tests for the builder guardrail (spec 048): status line, prompt hook, usage log.

The scripts live in `.claude/hooks/` and are pure stdlib. They are loaded as
modules (same pattern as `tests/test_dev_hooks.py`); `now` and the environment
are injected, nothing here spawns a subprocess, touches the network or reads
the real `.claude/` state (every path is under `tmp_path`).

The tests deliberately name providers and their variables: dev tooling under
`.claude/` and its tests may do so (Constitution VII, v2.1.3).
"""
from __future__ import annotations

import importlib.util
import json
import os
import stat
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOKS_DIR = REPO_ROOT / ".claude" / "hooks"

NOW = 1_800_000_000  # fixed epoch seconds, injected everywhere
HOUR = 3600


def _load(name: str):
    path = HOOKS_DIR / name
    spec = importlib.util.spec_from_file_location(name.removesuffix(".py"), path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module through sys.modules
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def common():
    return _load("builder_common.py")


def _snapshot(*, five=None, week=None, age=60, builder="SUBSCRIPTION", sid="s1"):
    """A usage snapshot as the status line records it (percent, epoch resets)."""
    snap = {
        "recorded_at": NOW - age,
        "session_id": sid,
        "builder": builder,
        "model_id": "claude-sonnet-5-5",
        "five_hour": None,
        "seven_day": None,
    }
    if five is not None:
        pct, resets_in = five
        snap["five_hour"] = {"used_percentage": pct, "resets_at": NOW + resets_in}
    if week is not None:
        pct, resets_in = week
        snap["seven_day"] = {"used_percentage": pct, "resets_at": NOW + resets_in}
    return snap


DEFAULT_CONFIG = {"weekly": 60, "five_hour": 85, "freshness_minutes": 30}


# ---------------------------------------------------------------------------
# detect_builder: endpoint signal first, then the model id (cto plan review)
# ---------------------------------------------------------------------------

DEEPSEEK_ENV = {
    "ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic",
    "ANTHROPIC_AUTH_TOKEN": "secret-xyz",
    "ANTHROPIC_MODEL": "deepseek-v4-pro",
}

DETECT_ROWS = [
    # (id, env, model_id, expected label)
    ("deepseek host + token + deepseek model", DEEPSEEK_ENV, "deepseek-v4-pro", "DEEPSEEK"),
    ("deepseek host + token, no model id", DEEPSEEK_ENV, None, "DEEPSEEK"),
    ("deepseek host, no token", {"ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic"}, "deepseek-v4-pro", "DEEPSEEK"),
    ("clean env + claude model", {}, "claude-sonnet-5-5", "SUBSCRIPTION"),
    ("clean env, no model id (the hook's view)", {}, None, "SUBSCRIPTION"),
    ("official endpoint only", {"ANTHROPIC_BASE_URL": "https://api.anthropic.com"}, "claude-sonnet-5-5", "SUBSCRIPTION"),
    ("no custom endpoint + API key", {"ANTHROPIC_API_KEY": "secret-abc"}, "claude-sonnet-5-5", "UNKNOWN"),
    ("no custom endpoint + auth token", {"ANTHROPIC_AUTH_TOKEN": "secret-xyz"}, "claude-sonnet-5-5", "UNKNOWN"),
    ("foreign host", {"ANTHROPIC_BASE_URL": "https://gateway.example.com"}, "claude-sonnet-5-5", "UNKNOWN"),
    ("deepseek host but claude model id", DEEPSEEK_ENV, "claude-sonnet-5-5", "UNKNOWN"),
    ("no custom endpoint but deepseek model id", {}, "deepseek-v4-pro", "UNKNOWN"),
    ("unrecognised model family", {}, "mystery-model-1", "UNKNOWN"),
    ("environment unreadable and no model id", None, None, "UNKNOWN"),
]


@pytest.mark.parametrize("env,model_id,expected", [r[1:] for r in DETECT_ROWS], ids=[r[0] for r in DETECT_ROWS])
def test_detect_builder_table(common, env, model_id, expected):
    label, reason = common.detect_builder(env, model_id)
    assert label == expected
    if expected == "UNKNOWN":
        assert reason  # always says why
    for secret in ("secret-xyz", "secret-abc"):
        assert secret not in reason


def test_detect_unknown_reason_names_the_cause(common):
    assert "API" in common.detect_builder({"ANTHROPIC_API_KEY": "k"}, None)[1]
    assert "gateway.example.com" in common.detect_builder(
        {"ANTHROPIC_BASE_URL": "https://gateway.example.com/v1"}, None)[1]


# ---------------------------------------------------------------------------
# load_config: defaults, partial, corrupt, non-numeric
# ---------------------------------------------------------------------------

def test_config_absent_gives_defaults_without_warning(common, tmp_path):
    cfg, warnings = common.load_config(tmp_path / "budget.json")
    assert cfg == DEFAULT_CONFIG and warnings == []


def test_config_partial_fills_defaults(common, tmp_path):
    p = tmp_path / "budget.json"
    p.write_text(json.dumps({"weekly": 40}))
    cfg, warnings = common.load_config(p)
    assert cfg == {"weekly": 40, "five_hour": 85, "freshness_minutes": 30}
    assert warnings == []


@pytest.mark.parametrize("content", ["{not json", "[]", '{"weekly": "sixty"}', '{"weekly": true}', '{"weekly": 0}', '{"five_hour": 250}', '{"freshness_minutes": -1}'])
def test_config_corrupt_or_invalid_falls_back_with_warning(common, tmp_path, content):
    p = tmp_path / "budget.json"
    p.write_text(content)
    cfg, warnings = common.load_config(p)
    assert cfg == DEFAULT_CONFIG
    assert warnings


def test_ensure_config_creates_0600_file_and_one_log_line(common, tmp_path):
    created = common.ensure_config(tmp_path, now=NOW)
    cfg = tmp_path / ".claude" / "budget.json"
    assert created is True
    assert json.loads(cfg.read_text()) == DEFAULT_CONFIG
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o600
    lines = (tmp_path / ".claude" / "logs" / "builder_usage.jsonl").read_text().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert rec["event"] == "config_created" and rec["path"].endswith("budget.json")
    # second call: file exists, no new log line, file untouched
    assert common.ensure_config(tmp_path, now=NOW + 5) is False
    assert len((tmp_path / ".claude" / "logs" / "builder_usage.jsonl").read_text().splitlines()) == 1


# ---------------------------------------------------------------------------
# snapshot and log files
# ---------------------------------------------------------------------------

def test_snapshot_roundtrip_is_atomic_0600(common, tmp_path):
    p = tmp_path / "logs" / "usage_snapshot.json"
    snap = _snapshot(five=(10, HOUR), week=(20, 5 * HOUR))
    common.write_snapshot(p, snap)
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    assert common.load_snapshot(p) == snap
    assert [f.name for f in p.parent.iterdir()] == ["usage_snapshot.json"]  # no temp left behind


@pytest.mark.parametrize("content", [None, "", "{broken", "[]", '"x"'])
def test_load_snapshot_missing_or_unreadable_is_none(common, tmp_path, content):
    p = tmp_path / "usage_snapshot.json"
    if content is not None:
        p.write_text(content)
    assert common.load_snapshot(p) is None


def test_append_log_keeps_only_whitelisted_fields(common, tmp_path):
    p = tmp_path / "logs" / "builder_usage.jsonl"
    common.append_log(p, "guardrail_stop", now=NOW, builder="SUBSCRIPTION", five_hour_pct=12,
                      seven_day_pct=61, session_id="s1", prompt="never log me",
                      ANTHROPIC_AUTH_TOKEN="secret-xyz")
    rec = json.loads(p.read_text())
    assert rec["event"] == "guardrail_stop" and rec["seven_day_pct"] == 61
    assert "prompt" not in rec and "ANTHROPIC_AUTH_TOKEN" not in rec
    assert "secret-xyz" not in p.read_text() and "never log me" not in p.read_text()


# ---------------------------------------------------------------------------
# decide: the pure guardrail decision (US2, SC-005)
# ---------------------------------------------------------------------------

def _decide(common, snap, cfg=None, builder="SUBSCRIPTION", warnings=()):
    return common.decide(snap, cfg or DEFAULT_CONFIG, builder, NOW, warnings)


def test_decide_weekly_at_threshold_refuses(common):
    d = _decide(common, _snapshot(week=(60, 2 * HOUR)))
    assert d.action == "refuse"
    assert "60" in d.message and "weekly" in d.message.lower()


def test_decide_weekly_just_below_allows(common):
    d = _decide(common, _snapshot(week=(59, 2 * HOUR), five=(10, HOUR)))
    assert d.action == "allow" and d.message == ""


def test_decide_five_hour_refuses_and_names_the_reset(common):
    snap = _snapshot(five=(85, HOUR), week=(10, 40 * HOUR))
    d = _decide(common, snap)
    assert d.action == "refuse"
    assert common.format_reset(snap["five_hour"]["resets_at"]) in d.message


def test_decide_reset_window_is_ignored(common):
    snap = _snapshot(week=(90, -10), five=(10, HOUR))  # weekly window already reset
    assert _decide(common, snap).action == "allow"


def test_decide_absent_window_is_ignored(common):
    assert _decide(common, _snapshot(week=(10, HOUR))).action == "allow"


def test_decide_no_usable_figure_warns(common):
    snap = _snapshot(week=(90, -10))  # the only window has reset, nothing left to judge
    d = _decide(common, snap)
    assert d.action == "warn" and "unknown" in d.message


def test_decide_missing_snapshot_warns_never_raises(common):
    d = _decide(common, None)
    assert d.action == "warn" and "/usage" in d.message


def test_decide_stale_snapshot_warns(common):
    d = _decide(common, _snapshot(week=(90, HOUR), age=31 * 60))
    assert d.action == "warn"


def test_decide_snapshot_just_inside_freshness_is_used(common):
    d = _decide(common, _snapshot(week=(90, HOUR), age=29 * 60))
    assert d.action == "refuse"


def test_decide_deepseek_is_silent(common):
    d = _decide(common, _snapshot(week=(99, HOUR)), builder="DEEPSEEK")
    assert d.action == "allow" and d.message == ""


def test_decide_unknown_builder_warns(common):
    d = _decide(common, _snapshot(week=(99, HOUR)), builder="UNKNOWN")
    assert d.action == "warn" and "builder" in d.message.lower()


def test_decide_raised_threshold_allows(common):
    snap = _snapshot(week=(70, HOUR))
    assert _decide(common, snap).action == "refuse"
    assert _decide(common, snap, {**DEFAULT_CONFIG, "weekly": 80}).action == "allow"


def test_decide_config_warnings_surface_on_allow(common):
    d = _decide(common, _snapshot(week=(10, HOUR)), warnings=["budget.json: bad value"])
    assert d.action == "warn" and "budget.json" in d.message


def test_refusal_message_has_everything_needed_to_switch(common):
    snap = _snapshot(week=(63, 2 * HOUR), five=(20, HOUR))
    msg = _decide(common, snap).message
    assert "63" in msg and "60" in msg                       # figure + threshold
    assert common.format_reset(snap["seven_day"]["resets_at"]) in msg
    assert ".claude/budget.json" in msg                      # the only override
    assert common.CONTINUATION_LINE in msg                   # the switch line
    assert "overshoot" in msg.lower()                        # one-turn caveat


def test_decide_never_raises_on_garbage(common):
    d = common.decide({"recorded_at": "x", "seven_day": {"used_percentage": "y"}}, DEFAULT_CONFIG, "SUBSCRIPTION", NOW, ())
    assert d.action == "warn"


# ---------------------------------------------------------------------------
# no secret ever leaves the helper (FR-012)
# ---------------------------------------------------------------------------

def test_no_secret_in_any_output(common, tmp_path):
    env = {"ANTHROPIC_AUTH_TOKEN": "secret-xyz", "ANTHROPIC_API_KEY": "secret-abc"}
    label, reason = common.detect_builder(env, "claude-sonnet-5-5")
    d = common.decide(_snapshot(week=(99, HOUR)), DEFAULT_CONFIG, label, NOW, ())
    common.ensure_config(tmp_path, now=NOW)
    common.write_snapshot(tmp_path / "s.json", _snapshot(week=(1, HOUR)))
    blob = "\n".join([label, reason, d.message] + [p.read_text() for p in tmp_path.rglob("*") if p.is_file()])
    assert "secret-xyz" not in blob and "secret-abc" not in blob


def test_common_makes_no_network_or_subprocess_call():
    src = (HOOKS_DIR / "builder_common.py").read_text()
    for banned in ("import socket", "import urllib.request", "import requests", "import subprocess", "import http"):
        assert banned not in src
