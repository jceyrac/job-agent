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


# ---------------------------------------------------------------------------
# status line (US1): fixtures follow the input shape recorded in research.md
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def statusline(common):
    return _load("statusline.py")


def _payload(*, sid="s1", model="claude-sonnet-5-5", five=None, week=None):
    p = {"session_id": sid, "model": {"id": model, "display_name": "x"}, "cwd": "/x"}
    rl = {}
    if five is not None:
        rl["five_hour"] = {"used_percentage": five[0], "resets_at": NOW + five[1]}
    if week is not None:
        rl["seven_day"] = {"used_percentage": week[0], "resets_at": NOW + week[1]}
    if rl:
        p["rate_limits"] = rl
    return p


def _log(base):
    p = Path(base) / ".claude" / "logs" / "builder_usage.jsonl"
    return [json.loads(line) for line in p.read_text().splitlines()] if p.exists() else []


def _snap(base):
    p = Path(base) / ".claude" / "logs" / "usage_snapshot.json"
    return json.loads(p.read_text()) if p.exists() else None


def test_us1_subscription_line_shows_usage_resets_and_thresholds(common, statusline, tmp_path):
    payload = _payload(five=(45, HOUR), week=(29, 40 * HOUR))
    line = statusline.run(payload, {}, NOW, tmp_path)
    assert "SUBSCRIPTION" in line
    assert "45%" in line and "29%" in line
    assert common.format_reset(NOW + HOUR) in line and common.format_reset(NOW + 40 * HOUR) in line
    assert "85" in line and "60" in line  # thresholds


def test_us1_deepseek_line_has_no_usage_and_writes_no_snapshot(statusline, tmp_path):
    env = {"ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic", "ANTHROPIC_AUTH_TOKEN": "secret-xyz"}
    line = statusline.run(_payload(model="deepseek-v4-pro"), env, NOW, tmp_path)
    assert "DEEPSEEK" in line and "deepseek-v4-pro" in line
    assert "%" not in line and "SUBSCRIPTION" not in line
    assert "secret-xyz" not in line
    assert _snap(tmp_path) is None


def test_us1_missing_figures_say_so_and_write_nothing(statusline, tmp_path):
    line = statusline.run(_payload(), {}, NOW, tmp_path)
    assert "usage: unknown — check /usage" in line
    assert _snap(tmp_path) is None


def test_missing_figures_keep_the_previous_snapshot(statusline, tmp_path):
    statusline.run(_payload(week=(30, HOUR)), {}, NOW, tmp_path)
    before = _snap(tmp_path)
    statusline.run(_payload(sid="s2"), {}, NOW + 5, tmp_path)  # new session, first refresh has no rate_limits
    assert _snap(tmp_path) == before


def test_one_window_absent_renders_the_other(statusline, tmp_path):
    line = statusline.run(_payload(week=(29, HOUR)), {}, NOW, tmp_path)
    assert "29%" in line and "5h" not in line


def test_unknown_builder_is_red_with_reason_and_never_a_secret(statusline, tmp_path):
    env = {"ANTHROPIC_BASE_URL": "https://gateway.example.com/v1", "ANTHROPIC_AUTH_TOKEN": "secret-xyz"}
    line = statusline.run(_payload(), env, NOW, tmp_path)
    assert "BUILDER UNKNOWN" in line and "gateway.example.com" in line
    assert "\x1b[31m" in line
    assert "secret-xyz" not in line and "/v1" not in line  # host only


def test_subscription_snapshot_is_written_0600_with_both_windows(statusline, tmp_path):
    statusline.run(_payload(five=(45, HOUR), week=(29, 40 * HOUR)), {}, NOW, tmp_path)
    snap = _snap(tmp_path)
    assert snap["recorded_at"] == NOW and snap["builder"] == "SUBSCRIPTION" and snap["session_id"] == "s1"
    assert snap["five_hour"] == {"used_percentage": 45, "resets_at": NOW + HOUR}
    assert snap["seven_day"] == {"used_percentage": 29, "resets_at": NOW + 40 * HOUR}
    mode = stat.S_IMODE((tmp_path / ".claude" / "logs" / "usage_snapshot.json").stat().st_mode)
    assert mode == 0o600


def test_session_start_logged_once_per_session_for_both_builders(statusline, tmp_path):
    statusline.run(_payload(sid="a", week=(10, HOUR)), {}, NOW, tmp_path)
    statusline.run(_payload(sid="a", week=(11, HOUR)), {}, NOW + 3, tmp_path)
    ds = {"ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic"}
    statusline.run(_payload(sid="b", model="deepseek-v4-pro"), ds, NOW + 9, tmp_path)
    starts = [r for r in _log(tmp_path) if r["event"] == "session_start"]
    assert [(r["session_id"], r["builder"]) for r in starts] == [("a", "SUBSCRIPTION"), ("b", "DEEPSEEK")]
    assert starts[0]["seven_day_pct"] == 10          # subscription start carries the figures
    assert "seven_day_pct" not in starts[1]          # DeepSeek start carries none


def test_first_run_creates_budget_json_and_logs_it(statusline, tmp_path):
    statusline.run(_payload(week=(1, HOUR)), {}, NOW, tmp_path)
    cfg = tmp_path / ".claude" / "budget.json"
    assert json.loads(cfg.read_text()) == DEFAULT_CONFIG
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o600
    assert [r["event"] for r in _log(tmp_path)].count("config_created") == 1


def test_invalid_config_is_flagged_in_the_line(statusline, tmp_path):
    cfg = tmp_path / ".claude" / "budget.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("{broken")
    line = statusline.run(_payload(week=(1, HOUR)), {}, NOW, tmp_path)
    assert "GUARDRAIL OFF" in line


@pytest.mark.parametrize("bad", [None, "not a dict", 42, {"rate_limits": "x"}])
def test_any_exception_prints_an_error_line_and_never_raises(statusline, tmp_path, bad):
    line = statusline.run(bad, {}, NOW, tmp_path)
    assert isinstance(line, str) and line  # either rendered or "statusline error: <type>"


# ---------------------------------------------------------------------------
# regression: several sessions refresh at the same moment (seen in the real
# T013 log: two config_created lines, one session_start logged twice)
# ---------------------------------------------------------------------------

def test_ensure_config_loser_of_a_creation_race_logs_nothing(common, tmp_path, monkeypatch):
    cfg = tmp_path / ".claude" / "budget.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text(json.dumps({"weekly": 40}))  # another session created it first
    orig_exists = Path.exists
    monkeypatch.setattr(Path, "exists", lambda self: False if self.name == "budget.json" else orig_exists(self))
    assert common.ensure_config(tmp_path, now=NOW) is False  # we lost the race
    assert json.loads(cfg.read_text()) == {"weekly": 40}     # their file is untouched
    assert _log(tmp_path) == []                              # and only the creator logs


def test_session_start_not_logged_when_another_session_already_marked_it(statusline, tmp_path):
    marker = statusline._seen_marker(tmp_path, "z")
    marker.parent.mkdir(parents=True)
    marker.write_text("")  # a concurrent refresh of the same session got there first
    statusline.run(_payload(sid="z", week=(1, HOUR)), {}, NOW, tmp_path)
    assert [r for r in _log(tmp_path) if r["event"] == "session_start"] == []


def test_many_sessions_each_logged_exactly_once(statusline, tmp_path):
    for sid in ("a", "b", "c", "d"):
        for i in range(3):  # three refreshes per session, interleaved
            statusline.run(_payload(sid=sid, week=(1, HOUR)), {}, NOW + i, tmp_path)
    starts = [r["session_id"] for r in _log(tmp_path) if r["event"] == "session_start"]
    assert sorted(starts) == ["a", "b", "c", "d"]


def test_old_session_markers_are_pruned(statusline, tmp_path):
    old = statusline._seen_marker(tmp_path, "old")
    old.parent.mkdir(parents=True)
    old.write_text("")
    os.utime(old, (NOW - 15 * 86400, NOW - 15 * 86400))
    statusline.run(_payload(sid="new", week=(1, HOUR)), {}, NOW, tmp_path)
    assert not old.exists() and statusline._seen_marker(tmp_path, "new").exists()


def test_session_id_is_never_used_as_a_path(statusline, tmp_path):
    m = statusline._seen_marker(tmp_path, "../../etc/passwd")
    assert m.parent == tmp_path / ".claude" / "logs" / "sessions"


# ---------------------------------------------------------------------------
# prompt hook (US2, SC-005): refusal = exit code 2 + stderr (validated in the
# spike, research.md); warnings on an allowed prompt go to a marker the status
# line shows (the hook itself stays silent on allow)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def guard():
    return _load("budget_guard.py")


def _prompt(sid="s1", text="PROMPT-TEXT-NEVER-LOGGED"):
    return {"hook_event_name": "UserPromptSubmit", "session_id": sid, "prompt": text, "cwd": "/x"}


def _seed(common, base, snap=None, cfg=None):
    if snap is not None:
        common.write_snapshot(common.snapshot_path(base), snap)
    if cfg is not None:
        p = common.config_path(base)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cfg))


def _warning(common, base):
    return common.read_warning(base)


def test_us2_weekly_refusal_exit_2_with_message_on_stderr(common, guard, tmp_path, capsys):
    _seed(common, tmp_path, _snapshot(week=(63, 2 * HOUR)))
    code = guard.run(_prompt(), {}, NOW, tmp_path)
    out = capsys.readouterr()
    assert code == 2
    assert "63" in out.err and ".claude/budget.json" in out.err and common.CONTINUATION_LINE in out.err
    assert out.out == ""


def test_us2_refusal_logs_exactly_one_guardrail_stop_without_prompt_or_secret(common, guard, tmp_path, capsys):
    _seed(common, tmp_path, _snapshot(week=(63, 2 * HOUR), five=(20, HOUR)))
    guard.run(_prompt(sid="s9"), {"ANTHROPIC_AUTH_TOKEN": ""}, NOW, tmp_path)
    stops = [r for r in _log(tmp_path) if r["event"] == "guardrail_stop"]
    assert len(stops) == 1
    assert stops[0]["builder"] == "SUBSCRIPTION" and stops[0]["session_id"] == "s9"
    assert stops[0]["seven_day_pct"] == 63 and stops[0]["five_hour_pct"] == 20
    assert "PROMPT-TEXT-NEVER-LOGGED" not in (tmp_path / ".claude" / "logs" / "builder_usage.jsonl").read_text()


def test_us2_five_hour_refusal_names_the_reset(common, guard, tmp_path, capsys):
    snap = _snapshot(five=(88, HOUR), week=(10, 40 * HOUR))
    _seed(common, tmp_path, snap)
    assert guard.run(_prompt(), {}, NOW, tmp_path) == 2
    assert common.format_reset(snap["five_hour"]["resets_at"]) in capsys.readouterr().err


def test_us2_reset_window_is_ignored(common, guard, tmp_path, capsys):
    _seed(common, tmp_path, _snapshot(week=(95, -10), five=(10, HOUR)))
    assert guard.run(_prompt(), {}, NOW, tmp_path) == 0
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("snap", [None, _snapshot(week=(90, HOUR), age=45 * 60)], ids=["missing", "stale"])
def test_us2_missing_or_stale_usage_accepts_and_raises_a_warning_marker(common, guard, tmp_path, capsys, snap):
    _seed(common, tmp_path, snap)
    assert guard.run(_prompt(), {}, NOW, tmp_path) == 0
    assert capsys.readouterr().err == ""          # the hook itself stays silent
    assert "/usage" in _warning(common, tmp_path)  # the status line shows this


def test_clean_prompt_clears_a_previous_warning(common, guard, tmp_path):
    guard.run(_prompt(), {}, NOW, tmp_path)                      # no snapshot: warning marker written
    assert _warning(common, tmp_path)
    _seed(common, tmp_path, _snapshot(week=(10, HOUR)))
    guard.run(_prompt(), {}, NOW + 10, tmp_path)
    assert _warning(common, tmp_path) is None


def test_us2_deepseek_does_nothing_at_all(common, guard, tmp_path, capsys):
    _seed(common, tmp_path, _snapshot(week=(99, HOUR)))
    env = {"ANTHROPIC_BASE_URL": "https://api.deepseek.com/anthropic", "ANTHROPIC_AUTH_TOKEN": "secret-xyz"}
    assert guard.run(_prompt(sid="ds-session"), env, NOW, tmp_path) == 0  # another session than the snapshot's
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""
    assert _log(tmp_path) == [] and _warning(common, tmp_path) is None


def test_us2_raising_the_threshold_lets_the_next_prompt_through(common, guard, tmp_path):
    _seed(common, tmp_path, _snapshot(week=(70, HOUR)), {"weekly": 60})
    assert guard.run(_prompt(), {}, NOW, tmp_path) == 2
    _seed(common, tmp_path, cfg={"weekly": 80})
    assert guard.run(_prompt(), {}, NOW + 1, tmp_path) == 0


def test_unknown_builder_accepts_with_a_warning(common, guard, tmp_path):
    _seed(common, tmp_path, _snapshot(week=(99, HOUR)))
    assert guard.run(_prompt(), {"ANTHROPIC_API_KEY": "secret-abc"}, NOW, tmp_path) == 0
    assert "builder" in _warning(common, tmp_path).lower()
    assert "secret-abc" not in _warning(common, tmp_path)


def test_unexpected_exception_fails_open_visibly(common, guard, tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("disk on fire")
    monkeypatch.setattr(guard.bc, "load_snapshot", boom)
    assert guard.run(_prompt(), {}, NOW, tmp_path) == 0
    assert "RuntimeError" in _warning(common, tmp_path)


def test_garbage_payload_never_blocks(common, guard, tmp_path):
    for bad in (None, "x", 42, {}):
        assert guard.run(bad, {}, NOW, tmp_path) == 0


def test_snapshot_model_id_is_used_only_for_the_same_session(common, guard, tmp_path, capsys):
    snap = _snapshot(week=(70, HOUR), sid="s1")
    snap["model_id"] = "deepseek-v4-pro"  # contradicts the clean environment
    _seed(common, tmp_path, snap)
    assert guard.run(_prompt(sid="s1"), {}, NOW, tmp_path) == 0      # same session: signals disagree -> UNKNOWN -> warn
    assert "builder" in _warning(common, tmp_path).lower()
    assert guard.run(_prompt(sid="other"), {}, NOW, tmp_path) == 2   # other session: model id ignored, env decides


def test_status_line_shows_the_hook_warning(common, statusline, guard, tmp_path):
    guard.run(_prompt(), {}, NOW, tmp_path)  # missing usage -> marker
    line = statusline.run(_payload(week=(1, HOUR)), {}, NOW + 1, tmp_path)
    assert "GUARDRAIL OFF" in line and "/usage" in line


def test_hook_output_has_no_secret(common, guard, tmp_path, capsys):
    _seed(common, tmp_path, _snapshot(week=(99, HOUR)))
    env = {"ANTHROPIC_AUTH_TOKEN": "secret-xyz", "ANTHROPIC_API_KEY": "secret-abc"}
    guard.run(_prompt(), env, NOW, tmp_path)
    blob = capsys.readouterr().err + "".join(p.read_text() for p in tmp_path.rglob("*") if p.is_file())
    assert "secret-xyz" not in blob and "secret-abc" not in blob


def test_exit_code_contract_only_0_or_2(common, guard, tmp_path):
    _seed(common, tmp_path, _snapshot(week=(99, HOUR)))
    assert guard.run(_prompt(), {}, NOW, tmp_path) in (0, 2)


def test_hook_modules_make_no_network_or_subprocess_call():
    for name in ("statusline.py", "budget_guard.py"):
        src = (HOOKS_DIR / name).read_text()
        for banned in ("import socket", "import urllib.request", "import requests", "import subprocess", "import http"):
            assert banned not in src, (name, banned)


# ---------------------------------------------------------------------------
# CLAUDE.md "Builder sessions" must quote the exact continuation line (T018)
# ---------------------------------------------------------------------------

def test_claude_md_quotes_the_exact_continuation_line(common):
    text = (REPO_ROOT / "CLAUDE.md").read_text()
    assert "## Builder sessions" in text
    assert f"`{common.CONTINUATION_LINE}`" in text


def test_claude_md_documents_the_override_and_the_commit_rule():
    section = (REPO_ROOT / "CLAUDE.md").read_text().split("## Builder sessions", 1)[1].split("\n## ", 1)[0]
    for needle in (".claude/budget.json", "claude-deepseek.sh", "commit locally at every green point",
                   "red by design", "Sonnet", "Opus", "overshoot"):
        assert needle in section, needle
